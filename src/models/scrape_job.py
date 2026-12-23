from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, JSON, Float
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum
from typing import Optional, List

from src.database import Base


class ScrapeJobStatus(str, PyEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class ScrapeSource(str, PyEnum):
    GOOGLE_MAPS = "google_maps"
    APOLLO = "apollo"
    HUNTER = "hunter"
    LINKEDIN = "linkedin"
    CNPJ_WS = "cnpj_ws"
    RECEITA_WS = "receita_ws"
    YELLOW_PAGES = "yellow_pages"
    YELP = "yelp"
    BING_PLACES = "bing_places"


class ScrapeJob(Base):
    __tablename__ = "scrape_jobs"

    id = Column(Integer, primary_key=True, index=True)

    # Basic Info
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    status = Column(Enum(ScrapeJobStatus), default=ScrapeJobStatus.PENDING, nullable=False, index=True)

    # Source
    source = Column(Enum(ScrapeSource), nullable=False, index=True)
    source_config = Column(JSON, nullable=True)  # API params, filters, etc.

    # Search Parameters
    query = Column(String(500), nullable=True)  # Search query
    location = Column(String(255), nullable=True)  # City, State, Country
    radius_meters = Column(Integer, nullable=True)  # For Google Maps
    verticals = Column(JSON, nullable=True)  # List of verticals/categories
    cnaes = Column(JSON, nullable=True)  # List of CNAE codes
    company_sizes = Column(JSON, nullable=True)  # List of company sizes

    # Filters
    min_rating = Column(Float, nullable=True)
    min_reviews = Column(Integer, nullable=True)
    has_website = Column(Boolean, nullable=True)
    has_phone = Column(Boolean, default=True, nullable=False)

    # Limits
    max_results = Column(Integer, default=100, nullable=False)
    max_pages = Column(Integer, default=10, nullable=False)

    # Enrichment
    enrich_emails = Column(Boolean, default=True, nullable=False)
    enrich_phones = Column(Boolean, default=True, nullable=False)
    enrich_linkedin = Column(Boolean, default=False, nullable=False)
    enrich_decision_makers = Column(Boolean, default=True, nullable=False)

    # Progress
    total_found = Column(Integer, default=0, nullable=False)
    total_processed = Column(Integer, default=0, nullable=False)
    total_enriched = Column(Integer, default=0, nullable=False)
    total_saved = Column(Integer, default=0, nullable=False)
    total_errors = Column(Integer, default=0, nullable=False)

    # Error tracking
    last_error = Column(Text, nullable=True)
    error_details = Column(JSON, nullable=True)

    # Owner
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    owner = relationship("User", lazy="selectin")
    lists = relationship("List", backref="scrape_job", lazy="selectin")

    def __repr__(self):
        return f"<ScrapeJob(id={self.id}, name={self.name}, source={self.source.value}, status={self.status.value})>"

    @property
    def progress_percentage(self) -> float:
        if self.total_found == 0:
            return 0.0
        return round((self.total_processed / self.total_found) * 100, 2)

    @property
    def success_rate(self) -> float:
        if self.total_processed == 0:
            return 0.0
        return round((self.total_saved / self.total_processed) * 100, 2)