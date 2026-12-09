from __future__ import annotations

import uuid

import pytest

from app.services.reports import can_submit_report


@pytest.mark.parametrize("status", ["suspended", "terminated"])
def test_blocked_statuses_cannot_submit(client, make_channel, session, status) -> None:
    channel_id = make_channel(status=status)
    assert can_submit_report(session, uuid.UUID(channel_id)) is False
    assert can_submit_report(session, channel_id) is False


def test_active_channel_can_submit(client, make_channel, session) -> None:
    channel_id = make_channel(status="active")
    assert can_submit_report(session, uuid.UUID(channel_id)) is True


def test_unapproved_and_unknown_channels_cannot_submit(client, make_channel, session) -> None:
    pending = make_channel()
    assert can_submit_report(session, uuid.UUID(pending)) is False
    assert can_submit_report(session, uuid.uuid4()) is False
    with pytest.raises(ValueError):
        can_submit_report(session, "not-a-uuid")


def test_eligibility_endpoint_mirrors_function(client, make_channel, manager_headers) -> None:
    channel_id = make_channel(status="suspended")
    response = client.get(
        f"/api/ref/channels/{channel_id}/report-eligibility", headers=manager_headers
    )
    assert response.status_code == 200
    assert response.json()["can_submit_report"] is False
    assert response.json()["status"] == "suspended"
