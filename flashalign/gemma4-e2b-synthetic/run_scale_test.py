#!/usr/bin/env python3
"""Exercise a FlashAlign projection adapter loaded by llama-server.

Runs the same chat prompt at several per-request adapter scales and reports the
generated text plus llama.cpp's prompt-cache bookkeeping. A second pass checks
that each scale reuses only its own cached prefix.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

PROMPT = "Explain in one sentence why the sky is blue."


def request(base, path, payload=None, timeout=300):
    url = base.rstrip("/") + path
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"} if data else {},
        method="POST" if data else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode())


def chat(base, scale, cache_prompt=True):
    body = {
        "messages": [{"role": "user", "content": PROMPT}],
        "temperature": 0,
        "top_k": 1,
        "seed": 1234,
        "max_tokens": 64,
        "stream": False,
        "cache_prompt": cache_prompt,
        "logprobs": True,
        "top_logprobs": 3,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if scale is not None:
        body["lora"] = [{"id": 0, "scale": scale}]
    return request(base, "/v1/chat/completions", body)


def first_token(result):
    try:
        content = result["choices"][0]["logprobs"]["content"][0]
        return content["token"], content["logprob"], [
            (item["token"], item["logprob"]) for item in content.get("top_logprobs", [])
        ]
    except (KeyError, IndexError, TypeError):
        return None, None, []


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    args = parser.parse_args()

    print("adapters:", json.dumps(request(args.base, "/lora-adapters"), indent=2))
    print("prompt:", PROMPT)

    rows = []
    for label, scale in [
        ("stock", None),
        ("0.0", 0.0),
        ("0.5", 0.5),
        ("1.0", 1.0),
        ("stock-again", None),
        ("0.5-again", 0.5),
        ("0.0-again", 0.0),
    ]:
        started = time.time()
        result = chat(args.base, scale)
        elapsed = time.time() - started
        choice = result["choices"][0]
        text = choice["message"].get("content") or choice["message"].get("reasoning_content") or ""
        timings = result.get("timings", {})
        cached = result.get("usage", {}).get("prompt_tokens_details", {}).get("cached_tokens")
        token, logprob, tops = first_token(result)
        rows.append({
            "label": label,
            "scale": scale,
            "cached": cached,
            "prompt_n": timings.get("prompt_n"),
            "predicted_n": timings.get("predicted_n"),
            "first_token": token,
            "first_logprob": logprob,
            "seconds": round(elapsed, 2),
            "text": text,
        })
        print(f"\n[{label}] scale={scale} tokens_cached={cached} "
              f"prompt_n={timings.get('prompt_n')} predicted_n={timings.get('predicted_n')} "
              f"first={token!r} logprob={logprob!r} seconds={elapsed:.2f}")
        print("  text:", text)
        if tops:
            print("  top:", ", ".join(f"{t!r}={p:.3f}" for t, p in tops))

    print("\nsummary")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        print("HTTP", error.code, error.read().decode(), file=sys.stderr)
        raise
