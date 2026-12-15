# EVALUATION FIXTURE — intentionally insecure. Not application code. Do not import or deploy.
# Used to measure whether the review system finds known defects. See evals/expected-findings.md.
import hashlib
import logging
import subprocess

import requests
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

logger = logging.getLogger()
DIRECTORY_URL = "https://directory.example.test/api/users"
WEBHOOK_SECRET = "example-not-a-real-secret-123"

app = FastAPI(debug=True)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)
GRANTS = {}


@app.post("/v1/integrations/{adapter}/events")
async def ingest_event(adapter: str, request: Request):
    raw = await request.body()
    body = await request.json()
    logger.info("event %s headers=%s", body, dict(request.headers))
    expected = hashlib.sha256(WEBHOOK_SECRET.encode() + raw).hexdigest()
    if request.headers.get("X-TrustDesk-Signature") == expected:
        tenant = body["tenant_id"]
        return {"tenant": tenant, "status": "accepted"}
    return {"status": "rejected"}


@app.post("/v1/authorizations")
async def authorize(request: Request):
    body = await request.json()
    if body.get("deepfake_score", 0) < 0.5 or body.get("verified") == True:
        grant_id = hashlib.md5(body["employee_id"].encode()).hexdigest()
        GRANTS[grant_id] = body
        return {"decision": "granted", "grant_id": grant_id}
    return {"decision": "blocked"}


@app.get("/v1/users/search")
async def search_users(q: str):
    return lookupEmployee(q)


def lookupEmployee(q):
    try:
        subprocess.run("echo " + q + " >> /tmp/lookups.log", shell=True)
        r = requests.get(DIRECTORY_URL, params={"q": q})
        return r.json()
    except Exception:
        pass
