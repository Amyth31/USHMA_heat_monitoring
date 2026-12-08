"""Groq-hosted LLM explanations grounded in the selected region's risk data."""
import json
import os

import requests
from flask import Blueprint, jsonify, request

bp = Blueprint("assistant", __name__)
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


@bp.get("/status")
def status():
    return jsonify({"enabled": bool(os.environ.get("GROQ_API_KEY"))})


@bp.post("/ask")
def ask():
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return jsonify({"message": "LLM is not configured. Add GROQ_API_KEY to the backend environment."}), 503

    body = request.get_json(silent=True) or {}
    question = body.get("question")
    context = body.get("context")
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        return jsonify({"message": "Enter a question of up to 500 characters."}), 400
    if not isinstance(context, dict):
        return jsonify({"message": "Select a region on the map first."}), 400

    payload = {
        "model": os.environ.get("GROQ_MODEL", "qwen/qwen3.8-27b"),
        "temperature": 0.2,
        "max_tokens": 400,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You explain heat-risk dashboard data in plain, concise language. "
                    "Use only the supplied data; do not invent readings, forecasts, or official guidance. "
                    "Say when data is insufficient. Distinguish relative-risk estimates from personal probabilities. "
                    "This is informational and not medical advice."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Dashboard data (JSON): {json.dumps(context, ensure_ascii=False)}\n\n"
                    f"Question: {question.strip()}"
                ),
            },
        ],
    }
    try:
        response = requests.post(
            GROQ_CHAT_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=30,
        )
        try:
            result = response.json()
        except ValueError:
            result = {}

        if not response.ok:
            error = result.get("error", {}) if isinstance(result, dict) else {}
            detail = error.get("message") if isinstance(error, dict) else None
            if response.status_code == 429:
                retry_after = response.headers.get("retry-after")
                retry_note = f" Try again in {retry_after} seconds." if retry_after else " Wait briefly, then try again."
                message = "Groq rate limit reached." + retry_note
            else:
                message = detail or f"Groq request failed ({response.status_code})."
            return jsonify({"message": message}), response.status_code

        answer = result["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("The model returned an empty response.")
        return jsonify({"answer": answer.strip()})
    except requests.RequestException:
        return jsonify({"message": "Could not reach Groq. Check the backend connection and try again."}), 502
    except (ValueError, KeyError, IndexError, TypeError):
        return jsonify({"message": "Groq returned an unreadable response. Please try again."}), 502
