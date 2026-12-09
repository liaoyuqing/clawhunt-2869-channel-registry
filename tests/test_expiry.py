from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select

from app.models import Channel, ChannelAuditLog, ChannelReminder
from app.services.expiry import scan_agreement_expiry


def test_expiry_day_scan_suspends_channel(client, make_channel, session) -> None:
    today = date(2026, 12, 9)
    channel_id = make_channel(status="active", valid_to=today)
    result = scan_agreement_expiry(session, today=today)
    assert result.suspended == 1
    session.expire_all()
    channel = session.get(Channel, uuid.UUID(channel_id))
    assert channel is not None and channel.status == "suspended"
    actions = session.scalars(select(ChannelAuditLog.action)).all()
    assert "agreement_expired_suspend" in actions


def test_scan_is_idempotent_on_the_same_day(client, make_channel, session) -> None:
    today = date(2026, 12, 9)
    make_channel(status="active", valid_to=today)
    assert scan_agreement_expiry(session, today=today).suspended == 1
    second = scan_agreement_expiry(session, today=today)
    assert second.suspended == 0


def test_thirty_day_window_creates_owner_reminder(client, make_channel, session) -> None:
    today = date(2026, 12, 9)
    channel_id = make_channel(status="active", valid_to=today + timedelta(days=30))
    result = scan_agreement_expiry(session, today=today)
    assert result.reminders_created == 1
    assert result.suspended == 0
    reminder = session.scalars(select(ChannelReminder)).one()
    assert reminder.staff_id == "staff-1001"
    assert reminder.kind == "agreement_expiry_30d"
    assert reminder.due_date == today + timedelta(days=30)
    session.expire_all()
    assert session.get(Channel, __import__("uuid").UUID(channel_id)).status == "active"
    again = scan_agreement_expiry(session, today=today)
    assert again.reminders_created == 0
    assert session.scalar(select(func.count()).select_from(ChannelReminder)) == 1


def test_reminder_not_sent_outside_window(client, make_channel, session) -> None:
    today = date(2026, 12, 9)
    make_channel(status="active", valid_to=today + timedelta(days=31))
    assert scan_agreement_expiry(session, today=today).reminders_created == 0


def test_suspended_channel_is_not_counted_twice(client, make_channel, session) -> None:
    today = date(2026, 12, 9)
    make_channel(status="suspended", valid_to=today)
    assert scan_agreement_expiry(session, today=today).suspended == 0


def test_worker_entry_point_returns_counts(monkeypatch, session) -> None:
    from app.tasks import expiry_worker

    class _Ctx:
        def __enter__(self):
            return session

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(expiry_worker, "get_engine", lambda: None)
    monkeypatch.setattr(expiry_worker, "Session", lambda engine: _Ctx())
    assert expiry_worker.run_once() == {
        "scanned": 0,
        "reminders_created": 0,
        "suspended": 0,
    }