from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, Float, JSON, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
from enum import Enum as PyEnum
from typing import Optional, List

from src.database import Base


class LeadSource(str, PyEnum):
    GOOGLE_MAPS = "google_maps"
    APOLLO = "apollo"
    HUNTER = "hunter"
    LINKEDIN = "linkedin"
    CNPJ_WS = "cnpj_ws"
    RECEITA_WS = "receita_ws"
    YELLOW_PAGES = "yellow_pages"
    YELP = "yelp"
    BING_PLACES = "bing_places"
    MANUAL = "manual"
    IMPORT = "import"
    REFERRAL = "referral"


class LeadStatus(str, PyEnum):
    # Top of funnel
    NEW = "new"
    ENRICHING = "enriching"
    ENRICHED = "enriched"

    # Calling pipeline
    CALLING = "calling"
    GATEKEEPER = "gatekeeper"
    ANSWERED = "answered"
    VOICEMAIL = "voicemail"
    NO_ANSWER = "no_answer"
    BUSY = "busy"
    INVALID_NUMBER = "invalid_number"
    DNC = "dnc"  # Do Not Call

    # Qualified
    INTERESTED = "interested"
    NOT_INTERESTED = "not_interested"
    MEETING_SCHEDULED = "meeting_scheduled"
    MEETING_COMPLETED = "meeting_completed"

    # Follow-up / Multi-channel
    CALLBACK_SCHEDULED = "callback_scheduled"
    SENT_TO_EMAIL = "sent_to_email"
    SENT_TO_WHATSAPP = "sent_to_whatsapp"

    # Closed
    CLOSED_WON = "closed_won"
    CLOSED_LOST = "closed_lost"

    # Archived
    ARCHIVED = "archived"


class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)

    # Source tracking
    source = Column(Enum(LeadSource), default=LeadSource.MANUAL, nullable=False, index=True)
    source_id = Column(String(255), nullable=True, index=True)  # External ID from source
    source_data = Column(JSON, nullable=True)  # Raw data from scraper

    # Status pipeline
    status = Column(Enum(LeadStatus), default=LeadStatus.NEW, nullable=False, index=True)
    previous_status = Column(Enum(LeadStatus), nullable=True)
    status_changed_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    # Ownership
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    assigned_at = Column(DateTime(timezone=True), nullable=True)

    # Scoring
    score = Column(Integer, default=0, nullable=False)  # 0-100
    score_factors = Column(JSON, nullable=True)  # Why this score

    # Campaign/List association
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=True, index=True)
    list_id = Column(Integer, ForeignKey("lists.id"), nullable=True, index=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_contacted_at = Column(DateTime(timezone=True), nullable=True)
    next_follow_up_at = Column(DateTime(timezone=True), nullable=True, index=True)

    # Call tracking
    call_attempts = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=3, nullable=False)
    last_call_outcome = Column(String(50), nullable=True)

    # Notes
    notes = Column(Text, nullable=True)
    tags = Column(JSON, nullable=True)  # List of tag strings

    # Relationships
    business_id = Column(Integer, ForeignKey("businesses.id"), nullable=True, index=True)
    business = relationship("Business", back_populates="leads", lazy="selectin")

    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=True, index=True)
    campaign = relationship("Campaign", back_populates="leads", lazy="selectin")

    list_id = Column(Integer, ForeignKey("lists.id"), nullable=True, index=True)
    list = relationship("List", back_populates="leads", lazy="selectin")

    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    owner = relationship("User", back_populates="owned_leads", foreign_keys=[owner_id], lazy="selectin")

    decision_makers = relationship("DecisionMaker", back_populates="lead", lazy="selectin", cascade="all, delete-orphan")
    call_logs = relationship("CallLog", back_populates="lead", lazy="selectin", cascade="all, delete-orphan", order_by="CallLog.started_at.desc()")

    tag_objects = relationship("Tag", secondary="lead_tags", back_populates="leads", lazy="selectin")

    # Indexes
    __table_args__ = (
        Index("ix_leads_status_campaign", "status", "campaign_id"),
        Index("ix_leads_status_next_followup", "status", "next_follow_up_at"),
        Index("ix_leads_source_sourceid", "source", "source_id", unique=True),
        UniqueConstraint("source", "source_id", name="uq_lead_source"),
    )

    def __repr__(self):
        return f"<Lead(id={self.id}, status={self.status.value}, business={self.business_id})>"

    @property
    def is_active(self) -> bool:
        return self.status not in [LeadStatus.CLOSED_WON, LeadStatus.CLOSED_LOST, LeadStatus.DNC, LeadStatus.ARCHIVED, LeadStatus.INVALID_NUMBER]

    @property
    def can_call(self) -> bool:
        return (
            self.is_active and
            self.call_attempts < self.max_attempts and
            self.status not in [LeadStatus.DNC, LeadStatus.INVALID_NUMBER]
        )

    @property
    def primary_decision_maker(self) -> Optional["DecisionMaker"]:
        """Get the primary decision maker (owner/CEO/Founder first)."""
        if not self.decision_makers:
            return None
        # Sort by role priority
        role_priority = {
            "owner": 0, "ceo": 1, "founder": 2, "president": 3,
            "director": 4, "manager": 5, "partner": 6, "other": 7
        }
        return min(self.decision_makers, key=lambda dm: role_priority.get(dm.role.value, 7))

    def update_status(self, new_status: LeadStatus, db=None):
        """Update status with timestamp tracking."""
        self.previous_status = self.status
        self.status = new_status
        self.status_changed_at = datetime.utcnow()
        if db:
            db.add(self)