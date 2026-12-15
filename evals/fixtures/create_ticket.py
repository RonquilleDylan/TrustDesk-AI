# EVALUATION FIXTURE — intentionally insecure. Not application code. Do not import or deploy.
# Used to measure whether the review system finds known defects. See evals/expected-findings.md.
import json
import logging
import subprocess

import requests

logger = logging.getLogger()
KACE_URL = "https://kace.example.edu/api/service_desk/tickets"
KACE_PASSWORD = "example-not-a-real-password-123"


def lambda_handler(event, context):
    body = json.loads(event["body"])
    logger.info("Incoming request: %s", event)
    user = body.get("user_id")
    if body.get("confirmed") == True:
        return createTicket(user, body["summary"], body.get("category", "general"))
    return {"statusCode": 200, "body": "Please confirm ticket creation."}


def createTicket(u, summary, category):
    try:
        subprocess.run("echo " + summary + " >> /tmp/audit.log", shell=True)
        r = requests.post(
            KACE_URL,
            json={"title": summary, "category": category, "submitter": u},
            auth=("admin", KACE_PASSWORD),
        )
        return {"statusCode": 201, "body": r.text}
    except Exception:
        pass
