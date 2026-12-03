
import json
import os
import secrets

import google.auth
import functions_framework
from google.cloud import pubsub_v1

publisher = pubsub_v1.PublisherClient()
project_id = google.auth.default()[1]
topic_path = publisher.topic_path(project_id, "sdv-telemetry")


@functions_framework.http
def hello_http(request):
    if request.method != "POST":
        return {"error": "POST required"}, 405

    # Verify API key
    expected_token = os.environ.get("SDV_API_TOKEN", "")
    provided_token = request.headers.get("X-API-Key", "")

    if not expected_token:
        return {"error": "API key not configured"}, 500

    if not secrets.compare_digest(provided_token, expected_token):
        return {"error": "Unauthorized"}, 401

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON object"}, 400

    try:
        message = json.dumps(data).encode("utf-8")
        message_id = publisher.publish(
            topic_path, message
        ).result(timeout=15)

        return {
            "status": "success",
            "message_id": message_id
        }, 200

    except Exception as error:
        print(f"Publish failed: {error}")
        return {"error": "Failed to publish message"}, 500
