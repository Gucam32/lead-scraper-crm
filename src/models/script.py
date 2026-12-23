from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum
from typing import Optional, List

from src.database import Base


class ScriptType(str, PyEnum):
    COLD_CALL = "cold_call"
    VOICEMAIL = "voicemail"
    GATEKEEPER = "gatekeeper"
    FOLLOW_UP = "follow_up"
    OBJECTION_HANDLING = "objection_handling"
    CLOSING = "closing"
    EMAIL = "email"
    WHATSAPP = "whatsapp"


class ScriptVariable(str, PyEnum):
    CONTACT_NAME = "contact_name"
    CONTACT_ROLE = "contact_role"
    COMPANY_NAME = "company_name"
    COMPANY_VERTICAL = "company_vertical"
    COMPANY_CITY = "company_city"
    AGENT_NAME = "agent_name"
    PRODUCT_NAME = "product_name"
    VALUE_PROP = "value_prop"
    CALLBACK_TIME = "callback_time"
    MEETING_LINK = "meeting_link"


class Script(Base):
    __tablename__ = "scripts"

    id = Column(Integer, primary_key=True, index=True)

    # Basic Info
    name = Column(String(255), nullable=False, index=True)
    type = Column(Enum(ScriptType), default=ScriptType.COLD_CALL, nullable=False, index=True)
    version = Column(String(20), default="1.0", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    # Targeting (None = universal)
    vertical = Column(String(100), nullable=True, index=True)  # e.g., "saude", "tech"
    role = Column(String(50), nullable=True, index=True)  # e.g., "owner", "ceo", "it_manager"

    # Content
    content = Column(Text, nullable=False)  # Template with {variables}
    variables = Column(JSON, nullable=True)  # List of ScriptVariable values

    # Stats
    usage_count = Column(Integer, default=0, nullable=False)
    success_rate = Column(Integer, default=0, nullable=False)  # Percentage

    # Owner
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    owner = relationship("User", lazy="selectin")

    def __repr__(self):
        return f"<Script(id={self.id}, name={self.name}, type={self.type.value})>"