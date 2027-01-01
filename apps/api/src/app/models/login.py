"""The app's own login: passwords, one-time links to set them, and sessions."""

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models._columns import utcnow


class Credential(Base):
    """A profile's password. No row: the person hasn't set one yet."""

    __tablename__ = "credentials"

    profile_id: Mapped[str] = mapped_column(
        "profileId", String, ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    password_hash: Mapped[str] = mapped_column("passwordHash", String)
    updated_at: Mapped[datetime] = mapped_column(
        "updatedAt", server_default=func.now(), default=utcnow, onupdate=utcnow
    )


class PasswordLink(Base):
    """The one-time link with which someone sets their password (one per profile)."""

    __tablename__ = "password_links"

    profile_id: Mapped[str] = mapped_column(
        "profileId", String, ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    token_hash: Mapped[str] = mapped_column("tokenHash", String, unique=True)
    expires_at: Mapped[datetime] = mapped_column("expiresAt")


class LoginSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (Index("sessions_profileId_idx", "profileId"),)

    token_hash: Mapped[str] = mapped_column("tokenHash", String, primary_key=True)
    profile_id: Mapped[str] = mapped_column(
        "profileId", String, ForeignKey("profiles.id", ondelete="CASCADE")
    )
    expires_at: Mapped[datetime] = mapped_column("expiresAt")
    created_at: Mapped[datetime] = mapped_column(
        "createdAt", server_default=func.now(), default=utcnow
    )
