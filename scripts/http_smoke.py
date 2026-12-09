from __future__ import annotations

"""Smoke-check a running instance: healthz, one accepted apply, one 422 apply.

Set APP_BASE to the service root, for example APP_BASE=$APP_BASE.
"""

import json
import os
import random
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.uscc import CHARSET, check_digit  # noqa: E402

BASE = os.getenv("APP_BASE", "").rstrip("/")
HEADERS = {
    "Content-Type": "application/json",
    "X-Actor-Id": "staff-1001",
    "X-Actor-Role": "channel_manager",
}


def call(path: str, payload: dict | None = None, headers: dict[str, str] | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(BASE + path, data=data, headers=headers or {})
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
    rng = random.Random()
    good_body = "".join(rng.choice(CHARSET) for _ in range(17))
    good = good_body + check_digit(good_body)
    bad = good[:17] + CHARSET[(CHARSET.index(good[17]) + 1) % len(CHARSET)]

    status, text = call("/healthz")
    print(f"GET /healthz -> {status} {text.strip()}")
    ok = status == 200

    status, text = call("/api/ref/channels/apply", body(good), HEADERS)
    print(f"POST /api/ref/channels/apply (valid {good}) -> {status}")
    print(text.strip()[:300])
    ok = ok and status == 201

    status, text = call("/api/ref/channels/apply", body(bad), HEADERS)
    print(f"POST /api/ref/channels/apply (bad check digit {bad}) -> {status}")
    print(text.strip())
    ok = ok and status == 422
    print(f"SMOKE={'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
