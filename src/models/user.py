from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum
from typing import Optional, List

from src.database import Base


class UserRole(str, PyEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    SDR = "sdr"  # Sales Development Representative
    AGENT = "agent"  # Call center agent
    VIEWER = "viewer"


class UserStatus(str, PyEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ON_LEAVE = "on_leave"
    REVOKED = "revoked"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    # Auth
    email = Column(String(255), nullable=False, unique=True, index=True)
    hashed_password = Column(String(255), nullable=True)  # Null for SSO/OAuth
    full_name = Column(String(255), nullable=False)
    avatar_url = Column(String(500), nullable=True)

    # Role & Permissions
    role = Column(Enum(UserRole), default=UserRole.SDR, nullable=False, index=True)
    status = Column(Enum(UserStatus), default=UserStatus.ACTIVE, nullable=False, index=True)
    permissions = Column(JSON, nullable=True)  # Custom permissions

    # Contact
    phone = Column(String(20), nullable=True)
    whatsapp = Column(String(20), nullable=True)

    # Settings
    timezone = Column(String(50), default="America/Sao_Paulo", nullable=False)
    language = Column(String(10), default="pt-BR", nullable=False)
    call_window_start = Column(String(5), default="08:00", nullable=False)
    call_window_end = Column(String(5), default="18:00", nullable=False)

    # Stats (denormalized)
    total_calls = Column(Integer, default=0, nullable=False)
    total_answered = Column(Integer, default=0, nullable=False)
    total_meetings = Column(Integer, default=0, nullable=False)
    total_closed_won = Column(Integer, default=0, nullable=False)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    last_activity_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    owned_leads = relationship("Lead", back_populates="owner", foreign_keys="Lead.owner_id", lazy="selectin")
    owned_campaigns = relationship("Campaign", back_populates="owner", lazy="selectin")
    call_logs = relationship("CallLog", back_populates="agent", lazy="selectin")

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email}, role={self.role.value})>"

    @property
    def display_name(self) -> str:
        return self.full_name or self.email.split("@")[0]

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN

    @property
    def can_manage_users(self) -> bool:
        return self.role in [UserRole.ADMIN, UserRole.MANAGER]

    @property
    def can_manage_campaigns(self) -> bool:
        return self.role in [UserRole.ADMIN, UserRole.MANAGER]