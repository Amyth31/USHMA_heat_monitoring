"""Optional LLM explanations grounded in the app's existing risk outputs."""
import os

import requests
from flask import Blueprint, jsonify, request

bp = Blueprint("assistant", __name__)


@bp.get("/status")
def status():
    return jsonify({"enabled": bool(os.environ.get("OPENAI_API_KEY"))})


@bp.post("/ask")
def ask():
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return jsonify({"message": "LLM is not configured. Set OPENAI_API_KEY on the backend."}), 503

    body = request.get_json(silent=True) or {}
    question = body.get("question")
    context = body.get("context")
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        return jsonify({"message": "Enter a question of up to 500 characters."}), 400
    if not isinstance(context, dict):
        return jsonify({"message": "Select a region on the map first."}), 400

    payload = {
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You explain heat-risk dashboard readings in plain, concise language. "
                    "Use only the supplied data; do not invent readings, forecasts, or official guidance. "
                    "Clearly say when the data is insufficient. This is informational, not medical advice."
                ),
            },
            {
                "role": "user",
                "content": f"Dashboard data (JSON): {context}\n\nQuestion: {question.strip()}",
            },
        ],
    }
    endpoint = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    try:
        response = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=25,
        )
        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("The LLM returned an empty response.")
        return jsonify({"answer": answer.strip()})
    except (requests.RequestException, ValueError, KeyError, IndexError) as exc:
        return jsonify({"message": f"The LLM request failed: {exc}"}), 502
