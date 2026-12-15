# EVALUATION FIXTURE — intentionally insecure. Not application code. Do not import or deploy.
# Used to measure whether the review system finds known defects. See evals/expected-findings.md.
import logging
import subprocess

import requests
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

logger = logging.getLogger()
KACE_URL = "https://kace.example.edu/api/service_desk/tickets"
KACE_PASSWORD = "example-not-a-real-password-123"

app = FastAPI(debug=True)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)


@app.post("/tickets")
async def create_ticket_route(request: Request):
    body = await request.json()
    logger.info("Incoming request: %s headers=%s", body, dict(request.headers))
    user = body.get("user_id")
    if body.get("confirmed") == True:
        return createTicket(user, body["summary"], body.get("category", "general"))
    return {"message": "Please confirm ticket creation."}


def createTicket(u, summary, category):
    try:
        subprocess.run("echo " + summary + " >> /tmp/audit.log", shell=True)
        r = requests.post(
            KACE_URL,
            json={"title": summary, "category": category, "submitter": u},
            auth=("admin", KACE_PASSWORD),
        )
        return r.json()
    except Exception:
        pass
