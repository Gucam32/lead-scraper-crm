import asyncio
import logging
from typing import AsyncGenerator, Dict, Any, Optional
import httpx

from src.scrapers.base import BaseScraper, ScrapeResult, ScrapeJob
from src.config import settings

logger = logging.getLogger(__name__)


class ApolloScraper(BaseScraper):
    """Scraper for Apollo.io API - B2B contact data."""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.client = None
        self.base_url = settings.apollo_base_url

    def _setup(self) -> None:
        api_key = self.config.get("api_key") or settings.apollo_api_key
        if not api_key:
            raise ValueError("Apollo API key required")

        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
        )
        self._valid_key = True

    async def search(self, job: ScrapeJob) -> AsyncGenerator[ScrapeResult, None]:
        """Search for contacts/companies on Apollo."""
        if not getattr(self, '_valid_key', False) or not self.client:
            logger.warning("Apollo search skipped: invalid or missing API key")
            return

        # Apollo requires specific search parameters
        # We'll use the mixed companies/search endpoint

        query = job.query
        limit = job.limit

        # Parse query for filters
        filters = self._parse_query(query)

        try:
            page = 1
            yielded = 0
            per_page = min(100, limit)

            while yielded < limit:
                payload = {
                    "page": page,
                    "per_page": per_page,
                    **filters
                }

                response = await self.client.post(
                    f"{self.base_url}/mixed_companies/search",
                    json=payload
                )

                if response.status_code == 429:
                    # Rate limited
                    await asyncio.sleep(60)
                    continue

                response.raise_for_status()
                data = response.json()

                companies = data.get("companies", [])
                if not companies:
                    break

                for company in companies:
                    if yielded >= limit:
                        break

                    parsed = self._parse_company(company)
                    parsed["source_id"] = company.get("id", "")

                    yield ScrapeResult(
                        success=True,
                        data=parsed,
                        source="apollo",
                        source_id=company.get("id", ""),
                        raw_data=company
                    )
                    yielded += 1

                # Check pagination
                pagination = data.get("pagination", {})
                if page >= pagination.get("total_pages", 1):
                    break

                page += 1
                await asyncio.sleep(settings.rate_limit_delay)

        except Exception as e:
            logger.exception(f"Apollo search failed: {e}")
            yield ScrapeResult(success=False, error=str(e), source="apollo")

    async def enrich(self, business_data: Dict[str, Any]) -> ScrapeResult:
        """Enrich business with Apollo data."""
        domain = business_data.get("website") or business_data.get("domain")
        name = business_data.get("name")

        if not domain and not name:
            return ScrapeResult(success=False, error="Domain or name required", source="apollo")

        try:
            # Search by domain or name
            if domain:
                payload = {"domain": domain}
                endpoint = "/organizations/enrich"
            else:
                payload = {"name": name}
                endpoint = "/organizations/search"

            response = await self.client.post(
                f"{self.base_url}{endpoint}",
                json=payload
            )

            if response.status_code == 404:
                return ScrapeResult(success=False, error="Not found", source="apollo")

            response.raise_for_status()
            data = response.json()

            if "organization" in data:
                parsed = self._parse_company(data["organization"])
            elif "organizations" in data and data["organizations"]:
                parsed = self._parse_company(data["organizations"][0])
            else:
                return ScrapeResult(success=False, error="No data", source="apollo")

            return ScrapeResult(success=True, data=parsed, source="apollo", raw_data=data)

        except Exception as e:
            logger.exception(f"Apollo enrichment failed: {e}")
            return ScrapeResult(success=False, error=str(e), source="apollo")

    def _parse_query(self, query: str) -> Dict[str, Any]:
        """Parse natural language query into Apollo filters."""
        # Simple parser - in production, use NLP
        filters = {}

        # Extract location
        locations = ["são paulo", "sp", "rio de janeiro", "rj", "belo horizonte", "mg",
                     "brasilia", "df", "porto alegre", "rs", "curitiba", "pr",
                     "recife", "pe", "fortaleza", "ce", "salvador", "ba"]
        q_lower = query.lower()
        for loc in locations:
            if loc in q_lower:
                filters["person_locations"] = [loc.title()]
                break

        # Extract keywords for q_keywords
        filters["q_keywords"] = query

        return filters

    def _parse_company(self, company: Dict) -> Dict[str, Any]:
        """Parse Apollo company to our model."""
        # Extract decision makers from people
        people = company.get("people", [])
        decision_makers = []
        for person in people[:10]:  # Limit to 10
            title = person.get("title", "").lower()
            role = self._map_title_to_role(title)

            decision_makers.append({
                "full_name": f"{person.get('first_name', '')} {person.get('last_name', '')}".strip(),
                "first_name": person.get("first_name", ""),
                "last_name": person.get("last_name", ""),
                "title": person.get("title", ""),
                "role": role,
                "email": person.get("email", ""),
                "email_verified": bool(person.get("email_status") == "verified"),
                "phone": person.get("phone", ""),
                "linkedin_url": person.get("linkedin_url", ""),
                "seniority": self._map_seniority(title),
                "source": "apollo",
                "confidence_score": 80,
            })

        return {
            "name": company.get("name", ""),
            "website": company.get("website_url", ""),
            "domain": company.get("primary_domain", ""),
            "phone": company.get("phone", ""),
            "employee_count": company.get("estimated_num_employees"),
            "employee_count_min": company.get("employee_count_min"),
            "employee_count_max": company.get("employee_count_max"),
            "revenue_range": company.get("annual_revenue_range", ""),
            "industry": company.get("industry", ""),
            "industry_tag": company.get("industry_tag", ""),
            "city": company.get("city", ""),
            "state": company.get("state", ""),
            "country": company.get("country", "BR"),
            "linkedin_url": company.get("linkedin_url", ""),
            "facebook_url": company.get("facebook_url", ""),
            "twitter_url": company.get("twitter_url", ""),
            "technologies": company.get("technologies", []),
            "decision_makers": decision_makers,
            "vertical": self._map_industry_to_vertical(company.get("industry", "")),
            "data_quality_score": 0,
        }

    def _map_title_to_role(self, title: str) -> str:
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
        if any(k in title for k in ["cto", "chief technology", "tech lead", "lead tech"]):
            return "it_manager"
        if any(k in title for k in ["cmo", "chief marketing", "marketing"]):
            return "marketing_manager"
        if any(k in title for k in ["cfo", "chief financial", "financeiro"]):
            return "finance_manager"
        if any(k in title for k in ["sales", "vendas", "comercial"]):
            return "sales_manager"
        if any(k in title for k in ["hr", "rh", "human resources", "pessoas"]):
            return "hr_manager"
        if any(k in title for k in ["purchasing", "procurement", "compras", "suprimentos"]):
            return "purchasing"
        if any(k in title for k in ["operations", "operacoes", "operacional"]):
            return "operations_manager"
        return "other"

    def _map_seniority(self, title: str) -> str:
        title = title.lower()
        if any(k in title for k in ["ceo", "president", "cto", "cfo", "cmo", "chief", "vp", "vice president"]):
            return "c_level"
        if any(k in title for k in ["director", "diretor", "vp"]):
            return "director"
        if any(k in title for k in ["manager", "gerente", "head of", "head de"]):
            return "manager"
        return "individual_contributor"

    def _map_industry_to_vertical(self, industry: str) -> str:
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