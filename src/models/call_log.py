from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, Float, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum
from typing import Optional

from src.database import Base


class CallOutcome(str, PyEnum):
    ANSWERED = "answered"
    VOICEMAIL = "voicemail"
    NO_ANSWER = "no_answer"
    BUSY = "busy"
    INVALID_NUMBER = "invalid_number"
    DNC = "dnc"  # Do Not Call requested
    GATEKEEPER = "gatekeeper"  # Secretary/assistant blocked
    WRONG_NUMBER = "wrong_number"
    FAX_MODEM = "fax_modem"
    DISCONNECTED = "disconnected"
    CALLBACK_SCHEDULED = "callback_scheduled"
    MEETING_SCHEDULED = "meeting_scheduled"
    SENT_TO_EMAIL = "sent_to_email"
    SENT_TO_WHATSAPP = "sent_to_whatsapp"


class CallDirection(str, PyEnum):
    OUTBOUND = "outbound"
    INBOUND = "inbound"


class CallLog(Base):
    __tablename__ = "call_logs"

    id = Column(Integer, primary_key=True, index=True)

    # Links
    lead_id = Column(Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    lead = relationship("Lead", back_populates="call_logs", lazy="selectin")

    decision_maker_id = Column(Integer, ForeignKey("decision_makers.id"), nullable=True, index=True)
    decision_maker = relationship("DecisionMaker", lazy="selectin")

    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=True, index=True)
    campaign = relationship("Campaign", back_populates="call_logs", lazy="selectin")

    # Call Details
    direction = Column(Enum(CallDirection), default=CallDirection.OUTBOUND, nullable=False)
    outcome = Column(Enum(CallOutcome), nullable=False, index=True)

    # Phone used
    phone_dialed = Column(String(20), nullable=False)
    phone_type = Column(String(20), nullable=True)  # mobile, landline, etc.

    # Timing
    started_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    answered_at = Column(DateTime(timezone=True), nullable=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Integer, default=0, nullable=False)  # Total duration
    talk_time_seconds = Column(Integer, default=0, nullable=False)  # Actual talk time

    # Recording
    recording_url = Column(String(500), nullable=True)
    recording_duration = Column(Integer, nullable=True)
    transcription = Column(Text, nullable=True)
    transcription_language = Column(String(10), default="pt-BR", nullable=True)

    # Outcome Details
    notes = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)  # AI-generated summary
    key_points = Column(JSON, nullable=True)  # Structured key points
    objection = Column(String(255), nullable=True)  # Main objection if any
    next_action = Column(String(255), nullable=True)  # What to do next

    # Follow-up
    follow_up_required = Column(Boolean, default=False, nullable=False)
    follow_up_date = Column(DateTime(timezone=True), nullable=True, index=True)
    follow_up_type = Column(String(50), nullable=True)  # call, email, whatsapp, meeting

    # Meeting (if scheduled)
    meeting_scheduled = Column(Boolean, default=False, nullable=False)
    meeting_date = Column(DateTime(timezone=True), nullable=True)
    meeting_duration_minutes = Column(Integer, nullable=True)
    meeting_type = Column(String(50), nullable=True)  # demo, discovery, proposal, closing
    meeting_link = Column(String(500), nullable=True)  # Zoom/Teams/Meet link
    meeting_notes = Column(Text, nullable=True)

    # Agent/Rep
    agent_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    agent_name = Column(String(100), nullable=True)  # Denormalized for reports

    # Technical
    twilio_call_sid = Column(String(50), nullable=True, index=True)
    twilio_recording_sid = Column(String(50), nullable=True)
    cost = Column(Float, nullable=True)  # Cost in USD/BRL
    quality_score = Column(Integer, nullable=True)  # MOS score 1-5

    # Extra data
    extra_data = Column(JSON, nullable=True)  # Extra data (renamed from metadata to avoid SQLAlchemy conflict)

    # Agent/Rep relationship
    agent = relationship("User", back_populates="call_logs", lazy="selectin")

    # Indexes
    __table_args__ = (
        Index("ix_call_logs_lead_date", "lead_id", "started_at"),
        Index("ix_call_logs_agent_date", "agent_id", "started_at"),
        Index("ix_call_logs_outcome_date", "outcome", "started_at"),
        Index("ix_call_logs_twilio_sid", "twilio_call_sid"),
    )

    def __repr__(self):
        return f"<CallLog(id={self.id}, lead={self.lead_id}, outcome={self.outcome.value}, duration={self.duration_seconds}s)>"

    @property
    def duration_formatted(self) -> str:
        """Format duration as MM:SS or HH:MM:SS."""
        if self.duration_seconds < 3600:
            return f"{self.duration_seconds // 60}:{self.duration_seconds % 60:02d}"
        h = self.duration_seconds // 3600
        m = (self.duration_seconds % 3600) // 60
        s = self.duration_seconds % 60
        return f"{h}:{m:02d}:{s:02d}"

    @property
    def is_connected(self) -> bool:
        """Call was answered by human or voicemail."""
        return self.outcome in [
            CallOutcome.ANSWERED,
            CallOutcome.VOICEMAIL,
            CallOutcome.GATEKEEPER,
            CallOutcome.CALLBACK_SCHEDULED,
            CallOutcome.MEETING_SCHEDULED,
        ]

    @property
    def is_positive_outcome(self) -> bool:
        """Positive outcomes that advance the sale."""
        return self.outcome in [
            CallOutcome.ANSWERED,
            CallOutcome.CALLBACK_SCHEDULED,
            CallOutcome.MEETING_SCHEDULED,
            CallOutcome.SENT_TO_EMAIL,
            CallOutcome.SENT_TO_WHATSAPP,
        ]

    @property
    def is_negative_outcome(self) -> bool:
        """Negative outcomes."""
        return self.outcome in [
            CallOutcome.DNC,
            CallOutcome.INVALID_NUMBER,
            CallOutcome.WRONG_NUMBER,
            CallOutcome.DISCONNECTED,
            CallOutcome.FAX_MODEM,
        ]