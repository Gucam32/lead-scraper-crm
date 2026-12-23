import asyncio
import logging
from typing import AsyncGenerator, Dict, Any, Optional
import httpx

from src.scrapers.base import BaseScraper, ScrapeResult, ScrapeJob
from src.config import settings

logger = logging.getLogger(__name__)


class HunterScraper(BaseScraper):
    """Scraper for Hunter.io API - Email finding and verification."""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.client = None
        self.base_url = settings.hunter_base_url

    def _setup(self) -> None:
        api_key = self.config.get("api_key") or settings.hunter_api_key
        if not api_key:
            raise ValueError("Hunter.io API key required")

        self.client = httpx.AsyncClient(
            timeout=30.0,
            params={"api_key": api_key}
        )
        self._valid_key = True

    async def search(self, job: ScrapeJob) -> AsyncGenerator[ScrapeResult, None]:
        """Search for emails by domain or company name."""
        if not getattr(self, '_valid_key', False) or not self.client:
            logger.warning("Hunter search skipped: invalid or missing API key")
            return

        # Hunter is primarily for email finding, not company search
        # We'll use domain search if query looks like a domain
        query = job.query

        if self._is_domain(query):
            async for result in self._domain_search(query, job.limit):
                yield result
        else:
            # Try company search
            async for result in self._company_search(query, job.limit):
                yield result

    async def enrich(self, business_data: Dict[str, Any]) -> ScrapeResult:
        """Find emails for a business domain."""
        domain = business_data.get("website") or business_data.get("domain")
        if not domain:
            name = business_data.get("name")
            if name:
                # Search company first
                async for result in self._company_search(name, 1):
                    if result.success and result.data.get("domain"):
                        return await self._domain_search(result.data["domain"], 1).__anext__()
            return ScrapeResult(success=False, error="Domain required", source="hunter")

        return await self._domain_search(domain, 1).__anext__()

    def _is_domain(self, value: str) -> bool:
        """Check if value is a domain."""
        import re
        domain_pattern = r'^[a-zA-Z0-9][a-zA-Z0-9-]{1,61}[a-zA-Z0-9]\.[a-zA-Z]{2,}$'
        return bool(re.match(domain_pattern, value))

    async def _domain_search(self, domain: str, limit: int) -> AsyncGenerator[ScrapeResult, None]:
        """Search emails for a domain."""
        try:
            # Domain search endpoint
            response = await self.client.get(
                f"{self.base_url}/domain-search",
                params={
                    "domain": domain,
                    "limit": min(limit, 100),
                    "type": "personal",
                }
            )

            if response.status_code == 429:
                await asyncio.sleep(60)
                return

            response.raise_for_status()
            data = response.json()

            emails = data.get("data", {}).get("emails", [])
            company_info = data.get("data", {})

            for i, email_data in enumerate(emails):
                if i >= limit:
                    break

                parsed = self._parse_email_result(email_data, company_info)
                yield ScrapeResult(
                    success=True,
                    data=parsed,
                    source="hunter",
                    source_id=f"{domain}_{email_data.get('value', '')}",
                    raw_data=email_data
                )

        except Exception as e:
            logger.exception(f"Hunter domain search failed: {e}")
            yield ScrapeResult(success=False, error=str(e), source="hunter")

    async def _company_search(self, query: str, limit: int) -> AsyncGenerator[ScrapeResult, None]:
        """Search companies by name."""
        try:
            response = await self.client.get(
                f"{self.base_url}/companies/find",
                params={"name": query, "limit": limit}
            )

            if response.status_code == 404:
                return

            response.raise_for_status()
            data = response.json()

            companies = data.get("data", [])
            for company in companies:
                domain = company.get("domain")
                if domain:
                    async for result in self._domain_search(domain, limit):
                        yield result

        except Exception as e:
            logger.exception(f"Hunter company search failed: {e}")
            yield ScrapeResult(success=False, error=str(e), source="hunter")

    def _parse_email_result(self, email_data: Dict, company_info: Dict) -> Dict[str, Any]:
        """Parse Hunter email result."""
        return {
            "email": email_data.get("value", ""),
            "email_verified": email_data.get("confidence", 0) > 80,
            "confidence_score": email_data.get("confidence", 0),
            "first_name": email_data.get("first_name", ""),
            "last_name": email_data.get("last_name", ""),
            "position": email_data.get("position", ""),
            "department": email_data.get("department", ""),
            "linkedin_url": email_data.get("linkedin", ""),
            "twitter_url": email_data.get("twitter", ""),
            "phone_number": email_data.get("phone_number", ""),
            "company_name": company_info.get("name", ""),
            "company_domain": company_info.get("domain", ""),
            "company_industry": company_info.get("industry", ""),
            "company_size": company_info.get("company_size", ""),
            "company_location": company_info.get("location", ""),
            "source": "hunter",
            "decision_makers": [{
                "full_name": f"{email_data.get('first_name', '')} {email_data.get('last_name', '')}".strip(),
                "first_name": email_data.get("first_name", ""),
                "last_name": email_data.get("last_name", ""),
                "email": email_data.get("value", ""),
                "email_verified": email_data.get("confidence", 0) > 80,
                "title": email_data.get("position", ""),
                "department": email_data.get("department", ""),
                "linkedin_url": email_data.get("linkedin", ""),
                "role": self._map_title_to_role(email_data.get("position", "")),
                "source": "hunter",
                "confidence_score": email_data.get("confidence", 50),
            }],
            "data_quality_score": 0,
        }

    def _map_title_to_role(self, title: str) -> str:
        if not title:
            return "other"
        title = title.lower()
        if any(k in title for k in ["owner", "proprietário", "sócio", "partner", "founder", "fundador"]):
            return "owner"
        if any(k in title for k in ["ceo", "chief executive"]):
            return "ceo"
        if any(k in title for k in ["president", "presidente"]):
            return "president"
        if any(k in title for k in ["vice president", "vp", "vice-presidente"]):
            return "vp"
        if any(k in title for k in ["director", "diretor", "diretora"]):
            return "director"
        if any(k in title for k in ["manager", "gerente", "head of", "head de"]):
            return "manager"
        if any(k in title for k in ["cto", "chief technology", "tech lead"]):
            return "it_manager"
        if any(k in title for k in ["cmo", "chief marketing", "marketing"]):
            return "marketing_manager"
        if any(k in title for k in ["cfo", "chief financial", "financeiro"]):
            return "finance_manager"
        if any(k in title for k in ["sales", "vendas", "comercial"]):
            return "sales_manager"
        if any(k in title for k in ["hr", "rh", "human resources", "pessoas"]):
            return "hr_manager"
        if any(k in title for k in ["purchasing", "procurement", "compras"]):
            return "purchasing"
        return "other"

    async def close(self) -> None:
        if self.client:
            await self.client.aclose()