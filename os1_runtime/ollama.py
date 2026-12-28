"""Opt-in Ollama adapter for installed local models. No downloads or retries."""

import http.client
import json
import re

from .runtime import Reply


def ollama(model, *, timeout=120):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:-]*", model) or "cloud" in model.lower():
        raise ValueError("choose a local Ollama model tag")

    def generate(messages):
        # Loopback only; no redirects, proxies, credentials or provider fallback.
        conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=timeout)
        try:
            payload = dict(
                model=model,
                messages=messages,
                stream=False,
                think=False,
                options={"temperature": 0},
            )
            conn.request(
                "POST", "/api/chat", json.dumps(payload), {"Content-Type": "application/json"}
            )
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"Ollama HTTP {response.status}; check your installed model")
            body = json.loads(response.read())
        finally:
            conn.close()
        if body.get("done") is not True or body.get("done_reason") not in (None, "stop"):
            raise ValueError("incomplete model response")
        return Reply(
            body["message"]["content"],
            body.get("model"),
            body.get("prompt_eval_count"),
            body.get("eval_count"),
        )

    return generate
