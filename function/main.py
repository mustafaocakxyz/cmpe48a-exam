import base64
import json
import os

import functions_framework
from google.cloud import storage

from scoring import score_paper


@functions_framework.cloud_event
def score_attempt(cloud_event):
    raw = base64.b64decode(cloud_event.data["message"]["data"]).decode()
    payload = json.loads(raw)
    result = score_paper(payload)
    blob = storage.Client().bucket(os.environ["BUCKET"]).blob(
        f"scores/{payload['attempt_id']}.json"
    )
    blob.upload_from_string(
        json.dumps(result),
        content_type="application/json",
    )
