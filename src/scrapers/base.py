from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, AsyncGenerator
from datetime import datetime
from enum import Enum
import asyncio
import logging

logger = logging.getLogger(__name__)


class ScrapeStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


@dataclass
class ScrapeResult:
    """Result of a single scrape operation."""
    success: bool
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    source: str = ""
    source_id: str = ""
    raw_data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ScrapeJob:
    """Job configuration for scraping."""
    id: Optional[int] = None
    query: str = ""
    source: str = ""
    location: Optional[str] = None
    radius: int = 50000  # meters
    limit: int = 100
    filters: Dict[str, Any] = field(default_factory=dict)
    status: ScrapeStatus = ScrapeStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    results_count: int = 0
    errors_count: int = 0
    error_message: Optional[str] = None


class BaseScraper(ABC):
    """Base class for all scrapers."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.session = None
        self.rate_limiter = None
        self._setup()

    @abstractmethod
    def _setup(self) -> None:
        """Initialize scraper (API clients, browser, etc.)."""
        pass

    @abstractmethod
    async def search(self, job: ScrapeJob) -> AsyncGenerator[ScrapeResult, None]:
        """Search and yield results."""
        pass

    @abstractmethod
    async def enrich(self, business_data: Dict[str, Any]) -> ScrapeResult:
        """Enrich a single business with additional data."""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Cleanup resources."""
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    def _normalize_phone(self, phone: str) -> str:
        """Normalize phone to E.164 format."""
        import re
        import phonenumbers

        if not phone:
            return ""

        # Remove non-digits
        digits = re.sub(r"\D", "", phone)

        # Try to parse with phonenumbers
        try:
            parsed = phonenumbers.parse(phone, "BR")
            if phonenumbers.is_valid_number(parsed):
                return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        except:
            pass

        return digits

    def _normalize_email(self, email: str) -> str:
        """Normalize email."""
        if not email:
            return ""
        return email.lower().strip()

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        from urllib.parse import urlparse
        try:
            return urlparse(url).netloc.lower().replace("www.", "")
        except:
            return ""

    def _calculate_data_quality(self, data: Dict[str, Any]) -> int:
        """Calculate data quality score 0-100."""
        score = 0
        fields = {
            "name": 10,
            "phone": 20,
            "email": 20,
            "website": 10,
            "address": 10,
            "cnpj": 15,
            "decision_makers": 15,
        }

        for field, weight in fields.items():
            if data.get(field):
                score += weight

        return min(100, score)