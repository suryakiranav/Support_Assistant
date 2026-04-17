import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_cors import CORS
from rank_bm25 import BM25Okapi

BASE_DIR = Path(__file__).resolve().parent
POLICIES_PATH = BASE_DIR / "policies.json"
LOG_PATH = BASE_DIR / "support_ai.log"

load_dotenv(BASE_DIR / ".env", encoding="utf-8-sig", override=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

with POLICIES_PATH.open("r", encoding="utf-8") as f:
    POLICIES = json.load(f)


def tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


CORPUS_TEXT = [f"{p['title']} {p['content']}" for p in POLICIES]
TOKENIZED_CORPUS = [tokenize(doc) for doc in CORPUS_TEXT]
BM25 = BM25Okapi(TOKENIZED_CORPUS)

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_API_KEY = (os.getenv("OPENAI_API_KEY") or os.getenv("\ufeffOPENAI_API_KEY") or "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_MODEL_FALLBACKS = [m.strip() for m in os.getenv("OPENAI_MODEL_FALLBACKS", "").split(",") if m.strip()]
OPENAI_MAX_RETRIES = int(os.getenv("OPENAI_MAX_RETRIES", "3"))
OPENAI_RETRY_BASE_SECONDS = float(os.getenv("OPENAI_RETRY_BASE_SECONDS", "1.0"))
BM25_THRESHOLD = float(os.getenv("BM25_THRESHOLD", "1.0"))


def get_mode_settings(mode: str) -> Dict[str, float]:
    settings = {
        "strict": {"temperature": 0.2, "max_tokens": 150},
        "friendly": {"temperature": 0.7, "max_tokens": 200},
    }
    return settings.get(mode, settings["strict"])


def build_prompt(mode: str, context: str, query: str) -> str:
    if mode == "friendly":
        return (
            "You are a polite, warm, and empathetic customer support agent for an Indian e-commerce company.\n"
            "Use the policy context below but respond in a friendly, reassuring tone.\n"
            "Do not invent policies.\n\n"
            f"Context:\n{context}\n\n"
            f"Customer Issue:\n{query}\n\n"
            "Respond in a friendly and policy-accurate way."
        )

    return (
        "You are a professional customer support assistant for an Indian e-commerce company.\n"
        "Use ONLY the provided policy context to answer the issue.\n"
        "Do not add assumptions or information outside the policies.\n\n"
        f"Context:\n{context}\n\n"
        f"Customer Issue:\n{query}\n\n"
        "Give a clear and concise policy-based response."
    )


FALLBACK_PROMPT = (
    "No relevant policy found.\n"
    "Respond with exactly this intent: Please escalate this issue to a human support agent."
)


def retrieve_documents(query: str, top_n: int = 3) -> List[Dict[str, object]]:
    q_tokens = tokenize(query)
    scores = BM25.get_scores(q_tokens)
    ranked_indices = sorted(range(len(scores)), key=lambda idx: scores[idx], reverse=True)[:top_n]

    docs = []
    for idx in ranked_indices:
        docs.append(
            {
                "title": POLICIES[idx]["title"],
                "content": POLICIES[idx]["content"],
                "score": round(float(scores[idx]), 4),
            }
        )
    return docs


def call_openai(prompt: str, temperature: float, max_tokens: int) -> Dict[str, object]:
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not set")

    url = f"{OPENAI_BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    models_to_try = [OPENAI_MODEL] + [m for m in OPENAI_MODEL_FALLBACKS if m != OPENAI_MODEL]
    last_error = "Unknown OpenAI error"

    for model_name in models_to_try:
        for attempt in range(OPENAI_MAX_RETRIES + 1):
            payload = {
                "model": model_name,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }

            try:
                response = requests.post(url, headers=headers, json=payload, timeout=60)
            except requests.RequestException as exc:
                last_error = f"Network error: {exc}"
                if attempt < OPENAI_MAX_RETRIES:
                    time.sleep(OPENAI_RETRY_BASE_SECONDS * (2 ** attempt))
                    continue
                break

            if response.status_code == 429:
                last_error = f"OpenAI rate limit on model '{model_name}': {response.text}"
                if attempt < OPENAI_MAX_RETRIES:
                    delay = OPENAI_RETRY_BASE_SECONDS * (2 ** attempt)
                    logger.warning(
                        "Rate limited on model '%s' (attempt %s/%s). Retrying in %.1fs.",
                        model_name,
                        attempt + 1,
                        OPENAI_MAX_RETRIES + 1,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                logger.warning("Switching model after rate-limit retries exhausted: %s", model_name)
                break

            if response.status_code >= 400:
                last_error = f"OpenAI error {response.status_code} on model '{model_name}': {response.text}"
                break

            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                last_error = f"OpenAI returned no choices for model '{model_name}'"
                break

            content = (choices[0].get("message") or {}).get("content", "")
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "") for part in content if isinstance(part, dict)
                )

            content = str(content).strip()
            if not content:
                last_error = f"OpenAI returned an empty response for model '{model_name}'"
                break

            usage = data.get("usage") or {}
            details = usage.get("completion_tokens_details") or {}
            reasoning_tokens = details.get("reasoning_tokens")
            if reasoning_tokens is None:
                reasoning_tokens = usage.get("reasoning_tokens")

            return {
                "text": content,
                "reasoning_tokens": reasoning_tokens,
                "model_used": model_name,
            }

    raise RuntimeError(
        f"{last_error}. Try again shortly, add fallback models, or verify your OpenAI API project/rate limits."
    )


def generate_response(query: str, mode: str) -> Dict[str, object]:
    docs = retrieve_documents(query, top_n=3)
    top_score = docs[0]["score"] if docs else 0.0

    settings = get_mode_settings(mode)
    mode_used = mode

    if top_score < BM25_THRESHOLD:
        prompt = FALLBACK_PROMPT
        mode_used = "fallback"
        settings = {"temperature": 0.1, "max_tokens": 80}
    else:
        context = "\n\n".join(f"[{d['title']}]\n{d['content']}" for d in docs)
        prompt = build_prompt(mode, context, query)

    generation = call_openai(
        prompt=prompt,
        temperature=settings["temperature"],
        max_tokens=settings["max_tokens"],
    )
    ai_response = generation["text"]

    logger.info(
        "\n--- SUPPORT REQUEST ---\n"
        f"Query: {query}\n"
        f"Mode: {mode_used}\n"
        f"BM25 Top Score: {top_score:.4f}\n"
        f"Temperature: {settings['temperature']}\n"
        f"Max Tokens: {settings['max_tokens']}\n"
        f"Retrieved Docs: {[d['title'] for d in docs]}\n"
        f"Prompt Used:\n{prompt}\n"
        f"Response:\n{ai_response}\n"
        "---"
    )

    return {
        "response": ai_response,
        "mode": mode_used,
        "retrieved_docs": docs,
        "parameters": {
            "temperature": settings["temperature"],
            "max_tokens": settings["max_tokens"],
            "bm25_top_score": round(float(top_score), 4),
            "reasoning_tokens": generation.get("reasoning_tokens"),
            "model_used": generation.get("model_used"),
        },
    }


@app.route("/health", methods=["GET"])
def health():
    return jsonify(
        {
            "status": "ok",
            "timestamp": datetime.now().isoformat(),
            "model": OPENAI_MODEL,
        }
    )


@app.route("/api/generate", methods=["POST"])
def generate():
    data = request.get_json(silent=True) or {}
    query = str(data.get("query", "")).strip()
    mode = str(data.get("mode", "strict")).strip().lower()

    if not query:
        return jsonify({"error": "Query is required"}), 400
    if mode not in {"strict", "friendly"}:
        return jsonify({"error": "Mode must be 'strict' or 'friendly'"}), 400

    try:
        return jsonify(generate_response(query=query, mode=mode))
    except Exception as exc:
        logger.exception("Error generating response")
        return jsonify({"error": str(exc)}), 500


@app.route("/api/policies", methods=["GET"])
def list_policies():
    return jsonify([{"title": p["title"]} for p in POLICIES])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
