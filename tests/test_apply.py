from __future__ import annotations

import pytest

from tests.uscc_factory import generate_cases

CASES = generate_cases()


@pytest.mark.parametrize("uscc", CASES["positive"])
def test_apply_accepts_valid_uscc(client, manager_headers, application_payload, uscc) -> None:
    response = client.post(
        "/api/ref/channels/apply",
        json=application_payload(uscc=uscc),
        headers=manager_headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["uscc"] == uscc
    assert body["status"] == "pending_review"
    assert body["channel_no"].startswith("CH-")


@pytest.mark.parametrize("uscc", CASES["negative"])
def test_apply_rejects_bad_check_digit_with_422(client, manager_headers, application_payload, uscc) -> None:
    response = client.post(
        "/api/ref/channels/apply",
        json=application_payload(uscc=uscc),
        headers=manager_headers,
    )
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail[0]["loc"][-1] == "uscc"
    assert "check digit mismatch" in detail[0]["msg"]


def test_apply_rejects_short_and_bad_charset(client, manager_headers, application_payload) -> None:
    good = CASES["positive"][0]
    for bad in (good[:17], good[:17] + "#", good[:17] + "O"):
        response = client.post(
            "/api/ref/channels/apply",
            json=application_payload(uscc=bad),
            headers=manager_headers,
        )
        assert response.status_code == 422, (bad, response.text)


def test_duplicate_uscc_conflicts(client, manager_headers, application_payload) -> None:
    payload = application_payload()
    first = client.post("/api/ref/channels/apply", json=payload, headers=manager_headers)
    assert first.status_code == 201
    second = client.post("/api/ref/channels/apply", json=payload, headers=manager_headers)
    assert second.status_code == 409
    assert second.json()["code"] == "conflict"


def test_apply_requires_actor(client, application_payload) -> None:
    response = client.post("/api/ref/channels/apply", json=application_payload())
    assert response.status_code == 401
