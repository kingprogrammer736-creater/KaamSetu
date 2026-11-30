"""KaamSetu prototype API: FastAPI + SQLite. Rule-based matching (skill + distance + availability)."""
import math
import os
import sqlite3

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

DB = os.environ.get("DB_PATH", "kaamsetu.db")
AREAS = {"Tadepalligudem": (16.81, 81.53), "Tanuku": (16.75, 81.68), "Bhimavaram": (16.54, 81.52),
         "Eluru": (16.71, 81.10), "Rajahmundry": (17.00, 81.80)}
TRADES = ["Electrician", "Plumber", "Mason", "Tailor", "Appliance repair"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c

def init():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS workers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, area TEXT, days TEXT, bio TEXT);
    CREATE TABLE IF NOT EXISTS skills(worker_id INT, trade TEXT, status TEXT DEFAULT 'claimed', PRIMARY KEY(worker_id,trade));
    CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY, worker_id INT, trade TEXT, note TEXT, link TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, employer TEXT, title TEXT, trade TEXT, area TEXT, days TEXT, pay TEXT, description TEXT, status TEXT DEFAULT 'open');
    CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY, job_id INT, worker_id INT, status TEXT DEFAULT 'applied', rating INT, feedback TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(job_id,worker_id));
    """)
    if not c.execute("SELECT 1 FROM workers").fetchone():
        for n, a, d, t in [("Ramesh Babu", "Tadepalligudem", "Mon,Tue,Wed,Thu,Fri,Sat", ["Electrician"]),
                           ("Lakshmi Devi", "Tanuku", "Mon,Wed,Fri,Sat", ["Tailor"]),
                           ("Suresh Kumar", "Bhimavaram", "Tue,Thu,Sat,Sun", ["Plumber", "Mason"])]:
            cur = c.execute("INSERT INTO workers(name,phone,area,days,bio) VALUES(?,?,?,?,?)", (n, "", a, d, "Sample profile"))
            for x in t: c.execute("INSERT INTO skills(worker_id,trade) VALUES(?,?)", (cur.lastrowid, x))
        for e, t, tr, a, d, p in [("Sai Traders", "Rewire shop lighting", "Electrician", "Tadepalligudem", "Mon,Tue,Wed", "Rs 900/day"),
                                  ("Anand Boutique", "Stitch 20 uniforms", "Tailor", "Tanuku", "Wed,Fri", "Rs 5000 fixed"),
                                  ("Green Homes", "Fix bathroom pipeline", "Plumber", "Bhimavaram", "Thu,Sat", "Rs 800/day")]:
            c.execute("INSERT INTO jobs(employer,title,trade,area,days,pay,description) VALUES(?,?,?,?,?,?,?)", (e, t, tr, a, d, p, ""))
    c.commit(); c.close()

def km(a, b):
    (la1, lo1), (la2, lo2) = AREAS[a], AREAS[b]
    p = math.pi / 180
    h = math.sin((la2 - la1) * p / 2) ** 2 + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))

def score(skills, w_area, w_days, job):
    """Skill fit 50 + distance 30 (0 at 50 km) + availability 20 (share of job days covered). Skill is a hard filter."""
    if job["trade"] not in skills: return None
    sk = 50
    d = km(w_area, job["area"]); dist = round(max(0, 30 * (1 - d / 50)))
    jd, wd = set(job["days"].split(",")), set(w_days.split(","))
    av = round(20 * len(jd & wd) / max(1, len(jd)))
    return {"score": sk + dist + av, "distance_km": round(d, 1), "days_covered": f"{len(jd & wd)}/{len(jd)}",
            "verified_skill": skills[job["trade"]] != "claimed"}

def worker_full(c, wid):
    w = c.execute("SELECT * FROM workers WHERE id=?", (wid,)).fetchone()
    if not w: raise HTTPException(404, "Worker not found")
    w = dict(w)
    w["skills"] = {r["trade"]: r["status"] for r in c.execute("SELECT * FROM skills WHERE worker_id=?", (wid,))}
    w["evidence"] = [dict(r) for r in c.execute("SELECT * FROM evidence WHERE worker_id=? ORDER BY id DESC", (wid,))]
    w["history"] = [dict(r) for r in c.execute(
        "SELECT j.title,j.trade,j.employer,a.rating,a.feedback FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.worker_id=? AND a.status='completed'", (wid,))]
    return w

class WorkerIn(BaseModel): name: str; phone: str = ""; area: str; days: list[str]; skills: list[str]; bio: str = ""
class EvidenceIn(BaseModel): trade: str; note: str; link: str = ""
class JobIn(BaseModel): employer: str; title: str; trade: str; area: str; days: list[str]; pay: str; description: str = ""
class ApplyIn(BaseModel): worker_id: int
class CompleteIn(BaseModel): rating: int; feedback: str = ""

app = FastAPI(title="KaamSetu"); init()

@app.get("/api/meta")
def meta(): return {"trades": TRADES, "areas": list(AREAS), "days": DAYS}

@app.get("/api/workers")
def workers():
    c = db(); r = [worker_full(c, x["id"]) for x in c.execute("SELECT id FROM workers")]; c.close(); return r

@app.post("/api/workers")
def add_worker(b: WorkerIn):
    if b.area not in AREAS or not b.skills or not b.name.strip(): raise HTTPException(400, "Name, area and at least one skill are required")
    c = db(); cur = c.execute("INSERT INTO workers(name,phone,area,days,bio) VALUES(?,?,?,?,?)", (b.name, b.phone, b.area, ",".join(b.days), b.bio))
    for t in b.skills: c.execute("INSERT INTO skills(worker_id,trade) VALUES(?,?)", (cur.lastrowid, t))
    c.commit(); r = worker_full(c, cur.lastrowid); c.close(); return r

@app.get("/api/workers/{wid}")
def get_worker(wid: int):
    c = db(); r = worker_full(c, wid); c.close(); return r

@app.post("/api/workers/{wid}/evidence")
def add_evidence(wid: int, b: EvidenceIn):
    c = db(); w = worker_full(c, wid)
    if b.trade not in w["skills"]: raise HTTPException(400, "Add this skill to the profile first")
    c.execute("INSERT INTO evidence(worker_id,trade,note,link) VALUES(?,?,?,?)", (wid, b.trade, b.note, b.link)); c.commit(); c.close(); return {"ok": True}

@app.post("/api/workers/{wid}/skills/{trade}/assess")
def assess(wid: int, trade: str):
    c = db(); n = c.execute("SELECT COUNT(*) FROM evidence WHERE worker_id=? AND trade=?", (wid, trade)).fetchone()[0]
    if not n: raise HTTPException(400, "No evidence submitted for this skill")
    c.execute("UPDATE skills SET status='assessed' WHERE worker_id=? AND trade=? AND status='claimed'", (wid, trade)); c.commit(); c.close(); return {"ok": True}

@app.get("/api/jobs")
def jobs(employer: str = ""):
    c = db(); q = "SELECT * FROM jobs" + (" WHERE employer=?" if employer else "") + " ORDER BY id DESC"
    out = []
    for j in c.execute(q, (employer,) if employer else ()):
        j = dict(j); j["applicants"] = [dict(a) | {"name": worker_full(c, a["worker_id"])["name"]} for a in
                                       c.execute("SELECT * FROM applications WHERE job_id=?", (j["id"],))]
        out.append(j)
    c.close(); return out

@app.post("/api/jobs")
def add_job(b: JobIn):
    if b.trade not in TRADES or b.area not in AREAS or not b.title.strip(): raise HTTPException(400, "Title, trade and area are required")
    c = db(); cur = c.execute("INSERT INTO jobs(employer,title,trade,area,days,pay,description) VALUES(?,?,?,?,?,?,?)",
                              (b.employer, b.title, b.trade, b.area, ",".join(b.days), b.pay, b.description))
    c.commit(); c.close(); return {"id": cur.lastrowid}

@app.get("/api/workers/{wid}/matches")
def matches(wid: int):
    c = db(); w = worker_full(c, wid); out = []
    for j in c.execute("SELECT * FROM jobs WHERE status='open'"):
        s = score(w["skills"], w["area"], w["days"], dict(j))
        if s:
            ap = c.execute("SELECT status FROM applications WHERE job_id=? AND worker_id=?", (j["id"], wid)).fetchone()
            out.append(dict(j) | s | {"application": ap["status"] if ap else None})
    c.close(); return sorted(out, key=lambda x: -x["score"])

@app.get("/api/jobs/{jid}/talent")
def talent(jid: int):
    c = db(); j = c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    if not j: raise HTTPException(404, "Job not found")
    out = []
    for x in c.execute("SELECT id FROM workers"):
        w = worker_full(c, x["id"]); s = score(w["skills"], w["area"], w["days"], dict(j))
        if s: out.append({"worker_id": w["id"], "name": w["name"], "area": w["area"], "jobs_done": len(w["history"]), "evidence_items": len(w["evidence"])} | s)
    c.close(); return sorted(out, key=lambda x: -x["score"])

@app.post("/api/jobs/{jid}/apply")
def apply(jid: int, b: ApplyIn):
    c = db()
    try: c.execute("INSERT INTO applications(job_id,worker_id) VALUES(?,?)", (jid, b.worker_id)); c.commit()
    except sqlite3.IntegrityError: raise HTTPException(400, "Already applied")
    finally: c.close()
    return {"ok": True}

@app.post("/api/applications/{aid}/complete")
def complete(aid: int, b: CompleteIn):
    if not 1 <= b.rating <= 5: raise HTTPException(400, "Rating must be 1-5")
    c = db(); a = c.execute("SELECT * FROM applications WHERE id=?", (aid,)).fetchone()
    if not a: raise HTTPException(404, "Application not found")
    j = c.execute("SELECT * FROM jobs WHERE id=?", (a["job_id"],)).fetchone()
    c.execute("UPDATE applications SET status='completed',rating=?,feedback=? WHERE id=?", (b.rating, b.feedback, aid))
    c.execute("UPDATE skills SET status='job_verified' WHERE worker_id=? AND trade=?", (a["worker_id"], j["trade"]))
    c.execute("UPDATE jobs SET status='completed' WHERE id=?", (j["id"],)); c.commit(); c.close(); return {"ok": True}

app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "frontend"), html=True), name="ui")
