from __future__ import annotations

"""Smoke-check a running instance: healthz, one accepted apply, one 422 apply.

The request must carry the same HMAC headers the gateway sends; the actor and
its secret are seeded in ref_actor beforehand (see README). Set APP_BASE to the
service root, plus SMOKE_ACTOR_ID and SMOKE_ACTOR_SECRET.
"""

import hashlib
import hmac
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.uscc import CHARSET, check_digit  # noqa: E402

BASE = os.getenv("APP_BASE", "").rstrip("/")
ACTOR_ID = os.getenv("SMOKE_ACTOR_ID", "staff-1001")
ACTOR_SECRET = os.getenv("SMOKE_ACTOR_SECRET", "")


def sign(method: str, path: str, body: bytes, timestamp: int) -> str:
    digest = hashlib.sha256(body).hexdigest()
    message = "\n".join([method.upper(), path, digest, str(timestamp)])
    return hmac.new(ACTOR_SECRET.encode(), message.encode(), hashlib.sha256).hexdigest()


def call(path: str, payload: dict | None = None):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
    timestamp = int(time.time())
    headers = {
        "X-Actor-Id": ACTOR_ID,
        "X-Actor-Timestamp": str(timestamp),
        "X-Actor-Signature": sign("POST" if payload is not None else "GET", path, data, timestamp),
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(BASE + path, data=data or None, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def body(uscc: str) -> dict:
    return {
        "name": "虚构渠道服务社",
        "partner_type": "agency",
        "uscc": uscc,
        "contact_name": "联系人甲",
        "contact_phone": "13800000000",
        "intent_note": "验证渠道方自助申请与校验位错误的响应码",
        "license_file_key": "licenses/demo.pdf",
    }


def main() -> int:
    if not BASE:
        print("APP_BASE is required", file=sys.stderr)
        return 2
    if not ACTOR_SECRET:
        print("SMOKE_ACTOR_SECRET is required", file=sys.stderr)
        return 2
    rng = random.Random()
    good_body = "".join(rng.choice(CHARSET) for _ in range(17))
    good = good_body + check_digit(good_body)
    bad = good[:17] + CHARSET[(CHARSET.index(good[17]) + 1) % len(CHARSET)]

    status, text = call("/healthz")
    print(f"GET /healthz -> {status} {text.strip()}")
    ok = status == 200

    status, text = call("/api/ref/channels/apply", body(good))
    print(f"POST /api/ref/channels/apply (valid {good}) -> {status}")
    print(text.strip()[:300])
    ok = ok and status == 201

    status, text = call("/api/ref/channels/apply", body(bad))
    print(f"POST /api/ref/channels/apply (bad check digit {bad}) -> {status}")
    print(text.strip())
    ok = ok and status == 422
    print(f"SMOKE={'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
