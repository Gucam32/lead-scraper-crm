import asyncio
import logging
import re
from typing import AsyncGenerator, Dict, Any, Optional
import httpx

from src.scrapers.base import BaseScraper, ScrapeResult, ScrapeJob
from src.config import settings

logger = logging.getLogger(__name__)


class ReceitaWSScraper(BaseScraper):
    """Scraper for ReceitaWS - Free Brazilian CNPJ lookup."""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.client = None
        self.base_url = settings.receita_ws_base_url

    def _setup(self) -> None:
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={"User-Agent": "LeadScraperCRM/1.0"}
        )
        token = self.config.get("token") or settings.receita_ws_token
        if token:
            self.client.headers["Authorization"] = f"Bearer {token}"

    async def search(self, job: ScrapeJob) -> AsyncGenerator[ScrapeResult, None]:
        """Search by CNPJ only (ReceitaWS only supports exact CNPJ lookup)."""
        query = job.query

        if self._is_cnpj(query):
            result = await self._lookup_cnpj(query)
            if result.success:
                yield result
        else:
            # ReceitaWS doesn't support name/CNAE search
            # We could integrate with other free APIs for that
            logger.warning("ReceitaWS only supports CNPJ lookup. Use CNPJ.ws for name search.")
            yield ScrapeResult(
                success=False,
                error="ReceitaWS only supports CNPJ lookup. Use CNPJ.ws for name/CNAE search.",
                source="receita_ws"
            )

    async def enrich(self, business_data: Dict[str, Any]) -> ScrapeResult:
        """Enrich business with ReceitaWS data."""
        cnpj = business_data.get("cnpj") or business_data.get("cnpj_raw")
        if not cnpj:
            return ScrapeResult(success=False, error="CNPJ required", source="receita_ws")

        return await self._lookup_cnpj(cnpj)

    def _is_cnpj(self, value: str) -> bool:
        digits = re.sub(r"\D", "", value or "")
        return len(digits) == 14

    async def _lookup_cnpj(self, cnpj: str) -> ScrapeResult:
        """Lookup single CNPJ from ReceitaWS."""
        clean_cnpj = re.sub(r"\D", "", cnpj)
        if len(clean_cnpj) != 14:
            return ScrapeResult(success=False, error="Invalid CNPJ", source="receita_ws")

        try:
            url = f"{self.base_url}/cnpj/{clean_cnpj}"
            response = await self.client.get(url)

            if response.status_code == 404:
                return ScrapeResult(success=False, error="CNPJ not found", source="receita_ws")
            if response.status_code == 429:
                return ScrapeResult(success=False, error="Rate limited", source="receita_ws")

            response.raise_for_status()
            data = response.json()

            if data.get("status") == "ERROR":
                return ScrapeResult(success=False, error=data.get("message"), source="receita_ws")

            parsed = self._parse_receita_data(data)
            parsed["source_id"] = clean_cnpj

            return ScrapeResult(
                success=True,
                data=parsed,
                source="receita_ws",
                source_id=clean_cnpj,
                raw_data=data
            )

        except httpx.HTTPError as e:
            logger.error(f"ReceitaWS HTTP error: {e}")
            return ScrapeResult(success=False, error=str(e), source="receita_ws")
        except Exception as e:
            logger.exception(f"ReceitaWS lookup failed: {e}")
            return ScrapeResult(success=False, error=str(e), source="receita_ws")

    def _parse_receita_data(self, data: Dict) -> Dict[str, Any]:
        """Parse ReceitaWS response to our model."""
        # Extract address
        endereco = data.get("endereco", "")

        # Parse address parts (ReceitaWS returns full address string)
        address_parts = self._parse_address(endereco)

        # Phones
        phones = data.get("telefone", "")
        phone_primary = self._normalize_phone(phones) if phones else ""

        # Email
        email = data.get("email", "")

        # Sócios
        socios = data.get("qsa", [])  # Quadro de Sócios e Administradores
        decision_makers = []
        for socio in socios:
            nome = socio.get("nome", "")
            qual = socio.get("qual", "").lower()

            role = self._map_qualificacao(qual)

            decision_makers.append({
                "full_name": nome,
                "role": role,
                "qualificacao": socio.get("qual", ""),
                "cpf": socio.get("cpf", "").replace(".", "").replace("-", ""),
                "is_primary": role in ["owner", "ceo", "founder", "partner"],
            })

        # CNAEs
        cnae_principal = data.get("atividade_principal", [{}])[0]
        cnae_secundarias = data.get("atividades_secundarias", [])

        # Capital social
        capital = data.get("capital_social")
        if isinstance(capital, str):
            capital = float(capital.replace(".", "").replace(",", "."))

        # Situacao
        situacao = data.get("situacao", "")
        situacao_map = {
            "ATIVA": "active",
            "BAIXADA": "inactive",
            "NULA": "null",
            "SUSPENSA": "suspended",
        }

        return {
            "cnpj": self._format_cnpj(data.get("cnpj", "")),
            "cnpj_raw": clean_cnpj,
            "name": data.get("nome", ""),
            "trade_name": data.get("fantasia", ""),
            "legal_name": data.get("nome", ""),
            "cnae_primary": cnae_principal.get("code", "") if cnae_principal else "",
            "cnae_description": cnae_principal.get("text", "") if cnae_principal else "",
            "cnae_secondary": [c.get("code", "") for c in cnae_secundarias if c.get("code")],
            "street": address_parts.get("street", ""),
            "number": address_parts.get("number", ""),
            "complement": address_parts.get("complement", ""),
            "neighborhood": address_parts.get("neighborhood", ""),
            "city": address_parts.get("city", ""),
            "state": address_parts.get("state", ""),
            "zipcode": address_parts.get("zipcode", ""),
            "phone": phone_primary,
            "email": email,
            "legal_nature": data.get("natureza_juridica", ""),
            "opening_date": data.get("abertura"),
            "situation": situacao_map.get(situacao, "unknown"),
            "situation_date": data.get("data_situacao"),
            "capital_social": capital,
            "decision_makers": decision_makers,
            "vertical": self._map_cnae_to_vertical(cnae_principal.get("code", "") if cnae_principal else ""),
            "data_quality_score": 0,
        }

    def _parse_address(self, address: str) -> Dict[str, str]:
        """Parse Brazilian address string."""
        parts = {
            "street": "",
            "number": "",
            "complement": "",
            "neighborhood": "",
            "city": "",
            "state": "",
            "zipcode": "",
        }

        if not address:
            return parts

        # Typical format: "RUA EXEMPLO, 123 - SALA 45 - BAIRRO - CIDADE - UF - CEP"
        # Split by " - "
        segments = [s.strip() for s in address.split(" - ")]

        if len(segments) >= 1:
            # First segment: street + number
            first = segments[0]
            # Split by comma
            if "," in first:
                street_part, number_part = first.split(",", 1)
                parts["street"] = street_part.strip()
                parts["number"] = number_part.strip()
            else:
                parts["street"] = first

        if len(segments) >= 2:
            # Could be complement or neighborhood
            second = segments[1]
            if any(k in second.upper() for k in ["SALA", "APTO", "ANDAR", "BLOCO", "CASA"]):
                parts["complement"] = second
            else:
                parts["neighborhood"] = second

        if len(segments) >= 3:
            parts["neighborhood"] = segments[1] if not parts["neighborhood"] else parts["neighborhood"]
            parts["city"] = segments[2]

        if len(segments) >= 4:
            parts["city"] = segments[2]
            parts["state"] = segments[3]

        if len(segments) >= 5:
            parts["zipcode"] = segments[4].replace(".", "").replace("-", "")

        return parts

    def _map_qualificacao(self, qualificacao: str) -> str:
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
        if not cnae:
            return "outros"
        div = cnae[:2]
        cnae_map = {
            "86": "saude", "87": "saude", "88": "saude",
            "85": "educacao",
            "56": "alimentacao",
            "47": "varejo", "45": "automotivo",
            "69": "servicos_profissionais", "70": "servicos_profissionais",
            "71": "tecnologia", "72": "tecnologia", "62": "tecnologia", "63": "tecnologia",
            "41": "construcao", "42": "construcao", "43": "construcao",
            "96": "beleza",
            "49": "transporte", "50": "transporte", "51": "transporte", "52": "transporte", "53": "transporte",
            "64": "financeiro", "65": "financeiro", "66": "financeiro",
            "68": "imoveis",
        }
        return cnae_map.get(div, "outros")

    def _format_cnpj(self, cnpj: str) -> str:
        clean = re.sub(r"\D", "", cnpj)
        if len(clean) != 14:
            return cnpj
        return f"{clean[:2]}.{clean[2:5]}.{clean[5:8]}/{clean[8:12]}-{clean[12:]}"

    async def close(self) -> None:
        if self.client:
            await self.client.aclose()