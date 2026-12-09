from __future__ import annotations

"""Deterministic USCC test-code factory (GB 32100-2016 check digit)."""

import random

from app.uscc import CHARSET, check_digit

SEED = 20261209


def make_valid(rng: random.Random) -> str:
    body = "".join(rng.choice(CHARSET) for _ in range(17))
    return body + check_digit(body)


def make_bad_check_digit(rng: random.Random) -> str:
    code = list(make_valid(rng))
    code[17] = CHARSET[(CHARSET.index(code[17]) + 1) % len(CHARSET)]
    return "".join(code)


def generate_cases(seed: int = SEED) -> dict[str, object]:
    rng = random.Random(seed)
    positives = [make_valid(rng) for _ in range(3)]
    negatives = [make_bad_check_digit(rng) for _ in range(3)]
    return {"seed": seed, "positive": positives, "negative": negatives}
