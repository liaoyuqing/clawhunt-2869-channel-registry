from __future__ import annotations

"""Generate the AC1 USCC cases and a 200-sample distribution with fixed seeds."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.uscc import UsccError, validate_uscc  # noqa: E402
from tests.uscc_factory import SEED, distribution, generate_cases  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--cases-only", action="store_true")
    args = parser.parse_args(argv)

    cases = generate_cases(args.seed)
    print(f"seed={cases['seed']}")
    print(f"generated_total={cases['examined']}")
    print(f"accepted_positive={len(cases['positive'])}")
    print(f"rejected_negative={len(cases['negative'])}")
    print(f"{'kind':9} {'uscc':20} {'expected':8} {'provided':8} outcome")
    for code in cases["positive"]:
        try:
            validate_uscc(code)
            outcome = "ACCEPTED"
        except UsccError as exc:
            outcome = f"REJECTED ({exc})"
        print(f"{'positive':9} {code:20} {code[17]:8} {code[17]:8} {outcome}")
    detail = {row["uscc"]: row for row in cases["negative_detail"]}
    for code in cases["negative"]:
        row = detail[code]
        try:
            validate_uscc(code)
            outcome = "ACCEPTED"
        except UsccError as exc:
            outcome = f"REJECTED ({exc})"
        print(
            f"{'negative':9} {code:20} {row['expected']:8} {row['provided']:8} {outcome}"
        )
    dist = distribution(args.seed + 1, args.count)
    print(
        "distribution="
        f"count:{dist['count']} valid:{dist['valid']} invalid:{dist['invalid']} seed:{args.seed + 1}"
    )
    ok = (
        len(cases["positive"]) == 3
        and len(cases["negative"]) == 3
        and dist["valid"] + dist["invalid"] == args.count
    )
    print(f"CHECK={'OK' if ok else 'MISMATCH'}")
    out = ROOT / "evidence" / "uscc-cases.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"cases": cases, "distribution": dist}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
