from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

# S2-IAM integration stub: the real deployment resolves the actor from the IAM
# session. Here the gateway passes X-Actor-* headers, so tests can pin a role.
ROLE_CHANNEL_MANAGER = "channel_manager"
ROLE_STAFF = "staff"


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: str
    org_id: str
    site_id: str


def current_actor(
    x_actor_id: Annotated[str | None, Header(alias="X-Actor-Id")] = None,
    x_actor_role: Annotated[str | None, Header(alias="X-Actor-Role")] = None,
    x_actor_org: Annotated[str | None, Header(alias="X-Actor-Org")] = None,
    x_actor_site: Annotated[str | None, Header(alias="X-Actor-Site")] = None,
) -> Actor:
    if not x_actor_id or not x_actor_role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="actor identity is required (S2-IAM stub headers)",
        )
    return Actor(
        user_id=x_actor_id,
        role=x_actor_role,
        org_id=x_actor_org or "",
        site_id=x_actor_site or "",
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
