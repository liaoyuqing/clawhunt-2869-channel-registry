from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import ActorAccount

ROLE_CHANNEL_MANAGER = "channel_manager"
ROLE_STAFF = "staff"

# Signed request headers, same scheme as the operator services: the secret is
# looked up per actor server side, the role is read from ref_actor, never from
# the header. X-Actor-Role is accepted only to detect a forged role.
MAX_SKEW_SECONDS = 300


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: str
    org_id: str
    site_id: str


def signing_message(method: str, path: str, body: bytes, timestamp: int) -> str:
    digest = hashlib.sha256(body).hexdigest()
    return "\n".join([method.upper(), path, digest, str(timestamp)])


def sign(secret: str, method: str, path: str, body: bytes, timestamp: int) -> str:
    msg = signing_message(method, path, body, timestamp).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


async def current_actor(
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    x_actor_id: Annotated[str | None, Header(alias="X-Actor-Id")] = None,
    x_actor_ts: Annotated[str | None, Header(alias="X-Actor-Timestamp")] = None,
    x_actor_sig: Annotated[str | None, Header(alias="X-Actor-Signature")] = None,
    x_actor_role: Annotated[str | None, Header(alias="X-Actor-Role")] = None,
) -> Actor:
    if not x_actor_id or not x_actor_ts or not x_actor_sig:
        raise _unauthorized("signed actor headers are required")
    account = session.scalar(
        select(ActorAccount).where(
            ActorAccount.actor_id == x_actor_id,
            ActorAccount.active.is_(True),
            ActorAccount.deleted_at.is_(None),
        )
    )
    if account is None:
        raise _unauthorized("unknown actor")
    try:
        timestamp = int(x_actor_ts)
    except ValueError as exc:
        raise _unauthorized("invalid actor timestamp") from exc
    now = int(time.time())
    if abs(now - timestamp) > MAX_SKEW_SECONDS:
        raise _unauthorized("actor timestamp outside the allowed window")
    body = await request.body()
    expected = sign(account.signing_key, request.method, request.url.path, body, timestamp)
    if not hmac.compare_digest(expected, x_actor_sig):
        raise _unauthorized("actor signature mismatch")
    if x_actor_role is not None and x_actor_role != account.role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="actor role header does not match the server-side record",
        )
    return Actor(
        user_id=account.actor_id,
        role=account.role,
        org_id=str(account.org_id),
        site_id=str(account.site_id),
    )


def require_role(role: str):
    def _dep(actor: Annotated[Actor, Depends(current_actor)]) -> Actor:
        if actor.role != role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"role {role} is required",
            )
        return actor

    return _dep


require_channel_manager = require_role(ROLE_CHANNEL_MANAGER)
