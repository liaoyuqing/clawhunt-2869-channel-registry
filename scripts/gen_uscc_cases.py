from __future__ import annotations

"""Generate 3 valid and 3 check-digit-broken USCC test codes and verify them."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.uscc import UsccError, check_digit, validate_uscc  # noqa: E402
from tests.uscc_factory import generate_cases  # noqa: E402


def main() -> int:
    cases = generate_cases()
    rows: list[dict[str, str]] = []
    for kind in ("positive", "negative"):
        for code in cases[kind]:  # type: ignore[union-attr]
            try:
                validate_uscc(code)
                outcome = "ACCEPTED"
            except UsccError as exc:
                outcome = f"REJECTED ({exc})"
            rows.append({"kind": kind, "uscc": code, "expected_check": check_digit(code[:17]), "outcome": outcome})
    print(f"seed={cases['seed']}")
    print(f"{'kind':9} {'uscc':20} {'expected':8} outcome")
    for row in rows:
        print(f"{row['kind']:9} {row['uscc']:20} {row['expected_check']:8} {row['outcome']}")
    expected = ["ACCEPTED"] * 3 + ["REJECTED"] * 3
    actual = [row["outcome"].split(" ")[0] for row in rows]
    ok = actual == expected
    print(f"CHECK={'OK' if ok else 'MISMATCH'}")
    out = ROOT / "evidence" / "uscc-cases.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"seed": cases["seed"], "rows": rows}, indent=2), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
