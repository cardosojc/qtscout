"""Auth dependencies.

Use `CurrentUser` on any authenticated route and `AdminUser` on ADMIN-only ones.
"""

from typing import Annotated

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import SESSION_COOKIE, session_profile
from app.db import get_session
from app.models.enums import UserRole
from app.schemas.session import SessionUser


async def current_user(
    session: Annotated[Session, Depends(get_session)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE, include_in_schema=False)] = None,
) -> SessionUser:
    profile = session_profile(session, token)
    if profile is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return SessionUser.model_validate(profile, from_attributes=True)


CurrentUser = Annotated[SessionUser, Depends(current_user)]


async def require_admin(user: CurrentUser) -> SessionUser:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Forbidden")
    return user


AdminUser = Annotated[SessionUser, Depends(require_admin)]
