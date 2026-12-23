import asyncio
import logging
from typing import AsyncGenerator, Dict, Any, Optional
import httpx

from src.scrapers.base import BaseScraper, ScrapeResult, ScrapeJob
from src.config import settings

logger = logging.getLogger(__name__)


class LinkedInScraper(BaseScraper):
    """Scraper for LinkedIn data via RapidAPI or Selenium."""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.client = None
        self.use_selenium = False
        self.driver = None

    def _setup(self) -> None:
        # Try RapidAPI first
        rapidapi_key = self.config.get("rapidapi_key") or settings.rapidapi_key

        if rapidapi_key:
            self.client = httpx.AsyncClient(
                timeout=30.0,
                headers={
                    "X-RapidAPI-Key": rapidapi_key,
                    "X-RapidAPI-Host": "linkedin-data-api.p.rapidapi.com",
                }
            )
            self._valid_key = True
        else:
            # Fallback to Selenium (requires manual setup)
            self.use_selenium = True
            self._valid_key = False
            logger.warning("No RapidAPI key, falling back to Selenium (not implemented)")

    async def search(self, job: ScrapeJob) -> AsyncGenerator[ScrapeResult, None]:
        """Search LinkedIn for people/companies."""
        if not getattr(self, '_valid_key', False) or not self.client:
            logger.warning("LinkedIn search skipped: invalid or missing API key")
            return
        if self.use_selenium:
            yield ScrapeResult(
                success=False,
                error="Selenium scraping not implemented. Use RapidAPI.",
                source="linkedin"
            )
            return

        # Use RapidAPI for LinkedIn
        query = job.query
        limit = job.limit

        # LinkedIn search is typically by:
        # - Company name -> get company info + employees
        # - Person name + company -> get profile
        # - Keywords + location -> search people

        try:
            # Test client with a quick request
            if not hasattr(self, '_client_tested'):
                try:
                    test_resp = await self.client.get(
                        "https://linkedin-data-api.p.rapidapi.com/search-companies",
                        params={"keywords": "test", "limit": 1}
                    )
                    if test_resp.status_code in (401, 403):
                        logger.warning("LinkedIn API key invalid")
                        self._valid_key = False
                        return
                except Exception:
                    logger.warning("LinkedIn client test failed")
                    self._valid_key = False
                    return
                self._client_tested = True

            # Try company search first
            async for result in self._search_companies(query, limit):
                yield result

        except Exception as e:
            logger.exception(f"LinkedIn search failed: {e}")
            yield ScrapeResult(success=False, error=str(e), source="linkedin")

    async def enrich(self, business_data: Dict[str, Any]) -> ScrapeResult:
        """Enrich with LinkedIn data."""
        if self.use_selenium:
            return ScrapeResult(success=False, error="Selenium not implemented", source="linkedin")

        domain = business_data.get("website")
        name = business_data.get("name")
        linkedin_url = business_data.get("linkedin_url")

        try:
            if linkedin_url:
                # Direct profile/company lookup
                return await self._lookup_by_url(linkedin_url)
            elif domain:
                # Find company by domain
                return await self._find_company_by_domain(domain)
            elif name:
                # Find company by name
                return await self._find_company_by_name(name)
            else:
                return ScrapeResult(success=False, error="LinkedIn URL, domain, or name required", source="linkedin")

        except Exception as e:
            logger.exception(f"LinkedIn enrichment failed: {e}")
            return ScrapeResult(success=False, error=str(e), source="linkedin")

    async def _search_companies(self, query: str, limit: int) -> AsyncGenerator[ScrapeResult, None]:
        """Search companies on LinkedIn."""
        try:
            response = await self.client.get(
                "https://linkedin-data-api.p.rapidapi.com/search-companies",
                params={"keywords": query, "limit": limit}
            )

            if response.status_code == 429:
                await asyncio.sleep(60)
                return

            response.raise_for_status()
            data = response.json()

            companies = data.get("data", [])
            for company in companies[:limit]:
                parsed = self._parse_company(company)
                yield ScrapeResult(
                    success=True,
                    data=parsed,
                    source="linkedin",
                    source_id=company.get("universalName", ""),
                    raw_data=company
                )

        except Exception as e:
            logger.error(f"LinkedIn company search failed: {e}")
            yield ScrapeResult(success=False, error=str(e), source="linkedin")

    async def _find_company_by_domain(self, domain: str) -> ScrapeResult:
        """Find company by domain."""
        try:
            response = await self.client.get(
                "https://linkedin-data-api.p.rapidapi.com/company-by-domain",
                params={"domain": domain}
            )

            if response.status_code == 404:
                return ScrapeResult(success=False, error="Company not found", source="linkedin")

            response.raise_for_status()
            data = response.json()
            parsed = self._parse_company(data.get("data", {}))
            return ScrapeResult(success=True, data=parsed, source="linkedin", raw_data=data)

        except Exception as e:
            logger.error(f"LinkedIn domain lookup failed: {e}")
            return ScrapeResult(success=False, error=str(e), source="linkedin")

    async def _find_company_by_name(self, name: str) -> ScrapeResult:
        """Find company by name."""
        try:
            response = await self.client.get(
                "https://linkedin-data-api.p.rapidapi.com/search-companies",
                params={"keywords": name, "limit": 1}
            )

            response.raise_for_status()
            data = response.json()

            companies = data.get("data", [])
            if not companies:
                return ScrapeResult(success=False, error="Company not found", source="linkedin")

            parsed = self._parse_company(companies[0])
            return ScrapeResult(success=True, data=parsed, source="linkedin", raw_data=data)

        except Exception as e:
            logger.error(f"LinkedIn name lookup failed: {e}")
            return ScrapeResult(success=False, error=str(e), source="linkedin")

    async def _lookup_by_url(self, url: str) -> ScrapeResult:
        """Lookup company/person by LinkedIn URL."""
        try:
            if "/company/" in url:
                # Company
                universal_name = url.split("/company/")[-1].split("/")[0].split("?")[0]
                response = await self.client.get(
                    "https://linkedin-data-api.p.rapidapi.com/company-details",
                    params={"universalName": universal_name}
                )
            elif "/in/" in url:
                # Person
                public_id = url.split("/in/")[-1].split("/")[0].split("?")[0]
                response = await self.client.get(
                    "https://linkedin-data-api.p.rapidapi.com/profile-details",
                    params={"publicId": public_id}
                )
            else:
                return ScrapeResult(success=False, error="Invalid LinkedIn URL", source="linkedin")

            response.raise_for_status()
            data = response.json()

            if "/company/" in url:
                parsed = self._parse_company(data.get("data", {}))
            else:
                parsed = self._parse_person(data.get("data", {}))

            return ScrapeResult(success=True, data=parsed, source="linkedin", raw_data=data)

        except Exception as e:
            logger.error(f"LinkedIn URL lookup failed: {e}")
            return ScrapeResult(success=False, error=str(e), source="linkedin")

    def _parse_company(self, company: Dict) -> Dict[str, Any]:
        """Parse LinkedIn company data."""
        # Extract decision makers from employees
        employees = company.get("employees", {}).get("data", [])
        decision_makers = []
        for emp in employees[:20]:
            title = emp.get("title", "").lower()
            role = self._map_title_to_role(title)

            decision_makers.append({
                "full_name": f"{emp.get('firstName', '')} {emp.get('lastName', '')}".strip(),
                "first_name": emp.get("firstName", ""),
                "last_name": emp.get("lastName", ""),
                "title": emp.get("title", ""),
                "role": role,
                "linkedin_url": f"https://linkedin.com/in/{emp.get('publicId', '')}",
                "seniority": self._map_seniority(title),
                "source": "linkedin",
                "confidence_score": 90,
            })

        return {
            "name": company.get("name", ""),
            "universal_name": company.get("universalName", ""),
            "website": company.get("websiteUrl", ""),
            "linkedin_url": f"https://linkedin.com/company/{company.get('universalName', '')}",
            "description": company.get("description", ""),
            "industry": company.get("industry", ""),
            "employee_count": company.get("employeeCount", 0),
            "employee_count_range": company.get("employeeCountRange", ""),
            "headquarters": company.get("headquarters", {}),
            "locations": company.get("locations", []),
            "founded_year": company.get("foundedOn", {}).get("year"),
            "specialties": company.get("specialties", []),
            "decision_makers": decision_makers,
            "vertical": self._map_industry_to_vertical(company.get("industry", "")),
            "data_quality_score": 0,
        }

    def _parse_person(self, person: Dict) -> Dict[str, Any]:
        """Parse LinkedIn person data."""
        return {
            "full_name": f"{person.get('firstName', '')} {person.get('lastName', '')}".strip(),
            "first_name": person.get("firstName", ""),
            "last_name": person.get("lastName", ""),
            "headline": person.get("headline", ""),
            "title": person.get("position", ""),
            "linkedin_url": f"https://linkedin.com/in/{person.get('publicId', '')}",
            "location": person.get("location", ""),
            "connections": person.get("connectionsCount", 0),
            "source": "linkedin",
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

    def _map_seniority(self, title: str) -> str:
        if not title:
            return "unknown"
        title = title.lower()
        if any(k in title for k in ["ceo", "president", "cto", "cfo", "cmo", "chief", "vp", "vice president"]):
            return "c_level"
        if any(k in title for k in ["director", "diretor", "vp"]):
            return "director"
        if any(k in title for k in ["manager", "gerente", "head of", "head de"]):
            return "manager"
        return "individual_contributor"

    def _map_industry_to_vertical(self, industry: str) -> str:
        if not industry:
            return "outros"
        industry = industry.lower()
        mapping = {
            "health": "saude", "medical": "saude", "hospital": "saude", "dental": "saude",
            "technology": "tecnologia", "software": "tecnologia", "it": "tecnologia",
            "retail": "varejo", "e-commerce": "varejo", "shopping": "varejo",
            "food": "alimentacao", "restaurant": "alimentacao",
            "automotive": "automotivo", "car": "automotivo",
            "beauty": "beleza", "cosmetics": "beleza", "salon": "beleza",
            "education": "educacao", "university": "educacao",
            "construction": "construcao", "real estate": "imoveis",
            "finance": "financeiro", "banking": "financeiro", "insurance": "seguros",
            "transportation": "transporte", "logistics": "transporte",
        }
        for key, val in mapping.items():
            if key in industry:
                return val
        return "outros"

    async def close(self) -> None:
        if self.client:
            await self.client.aclose()
        if self.driver:
            self.driver.quit()