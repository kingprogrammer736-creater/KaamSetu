# KaamSetu: India's Skill-to-Work Network (Build 2036 prototype)

Evidence-first Digital Skill Passport, local rule-based job matching and post-job employer verification.

**Stack (implemented):** React 18 (browser build, no bundler) · Python FastAPI · SQLite · rule-based matching.
**Planned, not built:** React Native, PostgreSQL/S3, Indic voice onboarding, NLP skill extraction, OpenStreetMap.

## Run
```
pip install -r requirements.txt
uvicorn main:app --reload
```
Open http://localhost:8000 (API docs at /docs).

## Demo flow
1. Worker: create a profile, add skill evidence.
2. Assessor: review evidence, skill becomes "assessed".
3. Worker: open Matched jobs (score = skill 50 + distance 30 + availability 20), apply.
4. Employer: post a job, see ranked talent, confirm completion with a rating.
5. Worker passport: skill is now "job verified" and the job appears in work history.

## Limitations
Prototype only: no authentication, evidence is a note plus optional link (no file upload), distance uses fixed area centroids, no measured accuracy results.

## Deploy (Render)
Build: `pip install -r requirements.txt` · Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
