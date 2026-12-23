from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, Float, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum
from typing import Optional, List

from src.database import Base


class CampaignStatus(str, PyEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class Campaign(Base):
    __tablename__ = "campaigns"

    id = Column(Integer, primary_key=True, index=True)

    # Basic Info
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    status = Column(Enum(CampaignStatus), default=CampaignStatus.DRAFT, nullable=False, index=True)

    # Targeting
    target_verticals = Column(JSON, nullable=True)  # List of verticals
    target_cities = Column(JSON, nullable=True)  # List of cities
    target_states = Column(JSON, nullable=True)  # List of states (UF)
    target_cnaes = Column(JSON, nullable=True)  # List of CNAEs
    target_company_sizes = Column(JSON, nullable=True)  # List of BusinessSize
    target_roles = Column(JSON, nullable=True)  # List of DecisionMakerRole

    # Exclusions
    exclude_dnc = Column(Boolean, default=True, nullable=False)
    exclude_invalid_numbers = Column(Boolean, default=True, nullable=False)
    exclude_competitors = Column(Boolean, default=True, nullable=False)
    competitor_domains = Column(JSON, nullable=True)  # Domains to exclude

    # Settings
    max_attempts_per_lead = Column(Integer, default=3, nullable=False)
    call_window_start = Column(String(5), default="08:00", nullable=False)  # HH:MM
    call_window_end = Column(String(5), default="18:00", nullable=False)
    call_window_timezone = Column(String(50), default="America/Sao_Paulo", nullable=False)
    days_between_attempts = Column(Integer, default=3, nullable=False)
    voicemail_follow_up_days = Column(Integer, default=1, nullable=False)

    # Script
    script_id = Column(Integer, ForeignKey("scripts.id"), nullable=True)
    script_version = Column(String(20), nullable=True)

    # Dialer Settings
    dialer_type = Column(String(50), default="manual", nullable=False)  # manual, preview, progressive, predictive
    dialer_settings = Column(JSON, nullable=True)  # Config específico do discador

    # Owner
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)

    # Stats (denormalized for dashboard)
    total_leads = Column(Integer, default=0, nullable=False)
    leads_called = Column(Integer, default=0, nullable=False)
    leads_answered = Column(Integer, default=0, nullable=False)
    meetings_scheduled = Column(Integer, default=0, nullable=False)
    closed_won = Column(Integer, default=0, nullable=False)
    closed_lost = Column(Integer, default=0, nullable=False)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    leads = relationship("Lead", back_populates="campaign", lazy="selectin")
    lists = relationship("List", back_populates="campaign", lazy="selectin")
    call_logs = relationship("CallLog", back_populates="campaign", lazy="selectin")

    owner = relationship("User", back_populates="owned_campaigns", lazy="selectin")

    # Indexes
    __table_args__ = (
        Index("ix_campaigns_status_owner", "status", "owner_id"),
    )

    def __repr__(self):
        return f"<Campaign(id={self.id}, name={self.name}, status={self.status.value})>"

    @property
    def answer_rate(self) -> float:
        if self.leads_called == 0:
            return 0.0
        return round((self.leads_answered / self.leads_called) * 100, 2)

    @property
    def conversion_rate(self) -> float:
        if self.leads_answered == 0:
            return 0.0
        return round((self.meetings_scheduled / self.leads_answered) * 100, 2)

    @property
    def close_rate(self) -> float:
        total_closed = self.closed_won + self.closed_lost
        if total_closed == 0:
            return 0.0
        return round((self.closed_won / total_closed) * 100, 2)


class ListType(str, PyEnum):
    STATIC = "static"  # Lista fixa importada
    DYNAMIC = "dynamic"  # Baseada em query/filtros
    SCRAPED = "scraped"  # Resultado de scraping


class List(Base):
    __tablename__ = "lists"

    id = Column(Integer, primary_key=True, index=True)

    # Basic Info
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    type = Column(Enum(ListType), default=ListType.STATIC, nullable=False)

    # Campaign association
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=True, index=True)
    campaign = relationship("Campaign", back_populates="lists", lazy="selectin")

    # For dynamic lists - query definition
    query_filters = Column(JSON, nullable=True)  # Filtros para lista dinâmica

    # For scraped lists
    scrape_job_id = Column(Integer, ForeignKey("scrape_jobs.id"), nullable=True)

    # Stats
    lead_count = Column(Integer, default=0, nullable=False)
    leads_called = Column(Integer, default=0, nullable=False)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_refreshed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    leads = relationship("Lead", back_populates="list", lazy="selectin")

    def __repr__(self):
        return f"<List(id={self.id}, name={self.name}, type={self.type.value}, leads={self.lead_count})>"