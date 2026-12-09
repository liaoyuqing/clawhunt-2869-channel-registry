from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import ChannelAuditLog


def test_suspend_resume_roundtrip(client, make_channel, manager_headers, session) -> None:
    channel_id = make_channel(status="active")
    suspended = client.post(
        f"/api/admin/ref/channels/{channel_id}/suspend",
        json={"reason": "会员投诉待核实"},
        headers=manager_headers,
    )
    assert suspended.status_code == 200
    assert suspended.json()["status"] == "suspended"
    resumed = client.post(
        f"/api/admin/ref/channels/{channel_id}/resume",
        json={"reason": "核实完毕，恢复合作"},
        headers=manager_headers,
    )
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "active"
    actions = session.scalars(select(ChannelAuditLog.action)).all()
    assert actions == ["apply", "approve", "suspend", "resume"]


def test_pending_channel_cannot_be_suspended(client, make_channel, manager_headers) -> None:
    channel_id = make_channel()
    response = client.post(
        f"/api/admin/ref/channels/{channel_id}/suspend",
        json={"reason": "材料未通过"},
        headers=manager_headers,
    )
    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"


def test_terminate_requires_reason_and_stores_settle_flag(
    client, make_channel, manager_headers
) -> None:
    channel_id = make_channel(status="active")
    missing = client.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        json={"settle_after_termination": True},
        headers=manager_headers,
    )
    assert missing.status_code == 422
    done = client.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        json={"reason": "渠道方主动退出合作", "settle_after_termination": True},
        headers=manager_headers,
    )
    assert done.status_code == 200
    body = done.json()
    assert body["status"] == "terminated"
    assert body["settle_after_termination"] is True


def test_terminated_is_final(client, make_channel, manager_headers) -> None:
    channel_id = make_channel(status="terminated")
    for action in ("resume", "suspend"):
        response = client.post(
            f"/api/admin/ref/channels/{channel_id}/{action}",
            json={"reason": "尝试恢复合作"},
            headers=manager_headers,
        )
        assert response.status_code == 409


@pytest.mark.parametrize("path", ["/suspend", "/resume", "/terminate"])
def test_reason_is_mandatory(client, make_channel, manager_headers, path) -> None:
    channel_id = make_channel(status="active")
    response = client.post(
        f"/api/admin/ref/channels/{channel_id}{path}", json={}, headers=manager_headers
    )
    assert response.status_code == 422
