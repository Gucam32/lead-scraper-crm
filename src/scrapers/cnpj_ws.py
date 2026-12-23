import asyncio
import logging
import re
from typing import AsyncGenerator, Dict, Any, Optional
import httpx

from src.scrapers.base import BaseScraper, ScrapeResult, ScrapeJob, ScrapeStatus
from src.config import settings

logger = logging.getLogger(__name__)


class CNPJWSScraper(BaseScraper):
    """Scraper for CNPJ.ws - Brazilian company data."""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.client = None
        self.base_url = settings.cnpj_ws_base_url

    def _setup(self) -> None:
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={"User-Agent": "LeadScraperCRM/1.0"}
        )
        token = self.config.get("token") or settings.cnpj_ws_token
        if token:
            self.client.headers["Authorization"] = f"Bearer {token}"

    async def search(self, job: ScrapeJob) -> AsyncGenerator[ScrapeResult, None]:
        """Search by CNPJ, name, or CNAE."""
        # CNPJ.ws supports searching by:
        # - CNPJ (exato)
        # - Razão social (parcial)
        # - CNAE + cidade/UF
        # - Sócio (nome ou CPF)

        query = job.query
        limit = job.limit

        # Try to detect query type
        if self._is_cnpj(query):
            # Direct CNPJ lookup
            result = await self._lookup_cnpj(query)
            if result.success:
                yield result
        else:
            # Search by name/CNAE
            async for result in self._search_companies(query, limit):
                yield result

    async def enrich(self, business_data: Dict[str, Any]) -> ScrapeResult:
        """Enrich business with CNPJ.ws data."""
        cnpj = business_data.get("cnpj") or business_data.get("cnpj_raw")
        if not cnpj:
            # Try to find by name
            name = business_data.get("name") or business_data.get("trade_name")
            if name:
                async for result in self._search_companies(name, 1):
                    if result.success:
                        return result
            return ScrapeResult(success=False, error="CNPJ or name required", source="cnpj_ws")

        return await self._lookup_cnpj(cnpj)

    def _is_cnpj(self, value: str) -> bool:
        """Check if string is a CNPJ."""
        digits = re.sub(r"\D", "", value or "")
        return len(digits) == 14

    async def _lookup_cnpj(self, cnpj: str) -> ScrapeResult:
        """Lookup single CNPJ."""
        clean_cnpj = re.sub(r"\D", "", cnpj)
        if len(clean_cnpj) != 14:
            return ScrapeResult(success=False, error="Invalid CNPJ", source="cnpj_ws")

        try:
            url = f"{self.base_url}/cnpj/{clean_cnpj}"
            response = await self.client.get(url)

            if response.status_code == 404:
                return ScrapeResult(success=False, error="CNPJ not found", source="cnpj_ws")

            response.raise_for_status()
            data = response.json()

            if data.get("status") == "ERROR":
                return ScrapeResult(success=False, error=data.get("message"), source="cnpj_ws")

            parsed = self._parse_cnpj_data(data)
            parsed["source_id"] = clean_cnpj

            return ScrapeResult(
                success=True,
                data=parsed,
                source="cnpj_ws",
                source_id=clean_cnpj,
                raw_data=data
            )

        except httpx.HTTPError as e:
            logger.error(f"CNPJ.ws HTTP error: {e}")
            return ScrapeResult(success=False, error=str(e), source="cnpj_ws")
        except Exception as e:
            logger.exception(f"CNPJ.ws lookup failed: {e}")
            return ScrapeResult(success=False, error=str(e), source="cnpj_ws")

    async def _search_companies(self, query: str, limit: int) -> AsyncGenerator[ScrapeResult, None]:
        """Search companies by name, CNAE, or location."""
        # CNPJ.ws search endpoint
        # /cnpj/consulta?q=query&pagina=1&por_pagina=50

        try:
            page = 1
            yielded = 0

            while yielded < limit:
                url = f"{self.base_url}/cnpj/consulta"
                params = {
                    "q": query,
                    "pagina": page,
                    "por_pagina": min(50, limit - yielded)
                }

                response = await self.client.get(url, params=params)
                response.raise_for_status()
                data = response.json()

                if data.get("status") == "ERROR":
                    logger.error(f"Search error: {data.get('message')}")
                    break

                items = data.get("dados", [])
                if not items:
                    break

                for item in items:
                    if yielded >= limit:
                        break

                    parsed = self._parse_cnpj_data(item)
                    parsed["source_id"] = item.get("cnpj", "")

                    yield ScrapeResult(
                        success=True,
                        data=parsed,
                        source="cnpj_ws",
                        source_id=item.get("cnpj", ""),
                        raw_data=item
                    )
                    yielded += 1

                # Check if more pages
                paginacao = data.get("paginacao", {})
                if page >= paginacao.get("total_paginas", 1):
                    break

                page += 1
                await asyncio.sleep(settings.rate_limit_delay)

        except Exception as e:
            logger.exception(f"Search failed: {e}")
            yield ScrapeResult(success=False, error=str(e), source="cnpj_ws")

    def _parse_cnpj_data(self, data: Dict) -> Dict[str, Any]:
        """Parse CNPJ.ws response to our model."""
        # Extract address
        endereco = data.get("endereco", {})

        # Phones
        phones = data.get("telefones", [])
        phone_primary = ""
        phone_whatsapp = ""
        for p in phones:
            numero = p.get("numero", "")
            if p.get("tipo") == "whatsapp" or "whatsapp" in numero.lower():
                phone_whatsapp = self._normalize_phone(numero)
            elif not phone_primary:
                phone_primary = self._normalize_phone(numero)

        # Emails
        emails = data.get("emails", [])
        email_primary = emails[0] if emails else ""

        # Sócios (partners)
        socios = data.get("socios", [])
        decision_makers = []
        for socio in socios:
            nome = socio.get("nome", "")
            qualificacao = socio.get("qualificacao", "").lower()
            cpf = socio.get("cpf", "")

            # Map qualificacao to role
            role = self._map_qualificacao(qualificacao)

            decision_makers.append({
                "full_name": nome,
                "role": role,
                "cpf": cpf,
                "qualificacao": socio.get("qualificacao", ""),
                "data_entrada": socio.get("data_entrada"),
                "is_primary": role in ["owner", "ceo", "founder", "partner"],
            })

        # CNAEs
        cnae_principal = data.get("cnae_principal", {})
        cnae_secundarias = data.get("cnae_secundarias", [])

        # Capital social
        capital = data.get("capital_social")
        if isinstance(capital, str):
            capital = float(capital.replace(".", "").replace(",", "."))

        # Map situacao
        situacao_map = {
            "ATIVA": "active",
            "BAIXADA": "inactive",
            "NULA": "null",
            "SUSPENSA": "suspended",
        }

        return {
            "cnpj": self._format_cnpj(data.get("cnpj", "")),
            "cnpj_raw": re.sub(r"\D", "", data.get("cnpj", "")),
            "name": data.get("razao_social", ""),
            "trade_name": data.get("nome_fantasia", ""),
            "legal_name": data.get("razao_social", ""),
            "cnae_primary": cnae_principal.get("codigo", "") if cnae_principal else "",
            "cnae_description": cnae_principal.get("descricao", "") if cnae_principal else "",
            "cnae_secondary": [c.get("codigo") for c in cnae_secundarias if c.get("codigo")],
            "street": endereco.get("logradouro", ""),
            "number": endereco.get("numero", ""),
            "complement": endereco.get("complemento", ""),
            "neighborhood": endereco.get("bairro", ""),
            "city": endereco.get("municipio", ""),
            "state": endereco.get("uf", ""),
            "zipcode": endereco.get("cep", ""),
            "phone": phone_primary,
            "phone_whatsapp": phone_whatsapp,
            "email": email_primary,
            "legal_nature": data.get("natureza_juridica", ""),
            "opening_date": data.get("data_inicio_atividade"),
            "situation": situacao_map.get(data.get("situacao_cadastral", ""), "unknown"),
            "situation_date": data.get("data_situacao_cadastral"),
            "capital_social": capital,
            "decision_makers": decision_makers,
            "vertical": self._map_cnae_to_vertical(cnae_principal.get("codigo", "") if cnae_principal else ""),
            "data_quality_score": 0,
        }

    def _map_qualificacao(self, qualificacao: str) -> str:
        """Map Receita Federal qualificacao to our roles."""
        q = qualificacao.lower()
        if any(k in q for k in ["socio", "proprietario", "titular", "empresario"]):
            return "owner"
        if any(k in q for k in ["diretor", "diretora"]):
            return "director"
        if any(k in q for k in ["gerente", "administrador", "administradora"]):
            return "manager"
        if any(k in q for k in ["presidente"]):
            return "president"
        if any(k in q for k in ["vice-presidente", "vice presidente"]):
            return "vp"
        return "partner"

    def _map_cnae_to_vertical(self, cnae: str) -> str:
        """Map CNAE to vertical."""
        if not cnae:
            return "outros"

        # First 2 digits = division
        div = cnae[:2]
        # First 4 digits = group

        cnae_map = {
            # Health
            "86": "saude", "87": "saude", "88": "saude",
            # Education
            "85": "educacao",
            # Food
            "56": "alimentacao",
            # Retail
            "47": "varejo", "45": "automotivo",
            # Professional services
            "69": "servicos_profissionais", "70": "servicos_profissionais",
            "71": "tecnologia", "72": "tecnologia", "62": "tecnologia", "63": "tecnologia",
            # Construction
            "41": "construcao", "42": "construcao", "43": "construcao",
            # Beauty
            "96": "beleza",
            # Transport
            "49": "transporte", "50": "transporte", "51": "transporte", "52": "transporte", "53": "transporte",
            # Finance
            "64": "financeiro", "65": "financeiro", "66": "financeiro",
            # Real estate
            "68": "imoveis",
        }

        return cnae_map.get(div, "outros")

    def _format_cnpj(self, cnpj: str) -> str:
        """Format CNPJ as 00.000.000/0000-00."""
        clean = re.sub(r"\D", "", cnpj)
        if len(clean) != 14:
            return cnpj
        return f"{clean[:2]}.{clean[2:5]}.{clean[5:8]}/{clean[8:12]}-{clean[12:]}"

    async def close(self) -> None:
        if self.client:
            await self.client.aclose()