import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.scrapers.google_maps import GoogleMapsScraper
from src.scrapers.cnpj_ws import CNPJWSScraper
from src.scrapers.receita_ws import ReceitaWSScraper
from src.scrapers.base import ScrapeJob


class TestGoogleMapsScraper:
    """Tests for Google Maps scraper."""

    @pytest.fixture
    def scraper(self):
        with patch('googlemaps.Client'):
            scraper = GoogleMapsScraper({"api_key": "test_key"})
            scraper.async_client = AsyncMock()
            return scraper

    @pytest.mark.asyncio
    async def test_parse_place_result(self, scraper):
        """Test parsing Google Places result."""
        mock_result = {
            "place_id": "ChIJ123",
            "name": "Clínica Teste",
            "formatted_address": "Rua Teste, 123 - Centro, São Paulo - SP, 01000-000, Brasil",
            "geometry": {"location": {"lat": -23.5505, "lng": -46.6333}},
            "formatted_phone_number": "(11) 99999-9999",
            "international_phone_number": "+55 11 99999-9999",
            "website": "https://clinicateste.com",
            "rating": 4.5,
            "user_ratings_total": 100,
            "price_level": 2,
            "types": ["doctor", "health", "point_of_interest", "establishment"],
            "business_status": "OPERATIONAL",
            "opening_hours": {"weekday_text": ["Monday: 9:00 AM – 6:00 PM"]},
            "photos": [{"photo_reference": "photo_ref_1"}],
            "address_components": [
                {"long_name": "123", "types": ["street_number"]},
                {"long_name": "Rua Teste", "types": ["route"]},
                {"long_name": "Centro", "types": ["sublocality_level_1"]},
                {"long_name": "São Paulo", "types": ["locality"]},
                {"long_name": "SP", "types": ["administrative_area_level_1"]},
                {"long_name": "01000-000", "types": ["postal_code"]},
                {"long_name": "Brasil", "types": ["country"]},
            ],
        }

        parsed = scraper._parse_place_result(mock_result)

        assert parsed["name"] == "Clínica Teste"
        assert parsed["google_place_id"] == "ChIJ123"
        assert parsed["street"] == "Rua Teste"
        assert parsed["number"] == "123"
        assert parsed["neighborhood"] == "Centro"
        assert parsed["city"] == "São Paulo"
        assert parsed["state"] == "SP"
        assert parsed["zipcode"] == "01000-000"
        assert parsed["phone"] == "+5511999999999"
        assert parsed["website"] == "https://clinicateste.com"
        assert parsed["google_rating"] == 4.5
        assert parsed["google_reviews_count"] == 100
        assert parsed["vertical"] == "saude"  # doctor -> saude

    def test_map_types_to_vertical(self, scraper):
        """Test type to vertical mapping."""
        assert scraper._map_types_to_vertical(["doctor", "health"]) == "saude"
        assert scraper._map_types_to_vertical(["restaurant", "food"]) == "alimentacao"
        assert scraper._map_types_to_vertical(["store", "shopping_mall"]) == "varejo"
        assert scraper._map_types_to_vertical(["car_dealer", "car_repair"]) == "automotivo"
        assert scraper._map_types_to_vertical(["beauty_salon", "hair_care"]) == "beleza"
        assert scraper._map_types_to_vertical(["software_company"]) == "tecnologia"
        assert scraper._map_types_to_vertical(["unknown_type"]) == "outros"


class TestCNPJWSScraper:
    """Tests for CNPJ.ws scraper."""

    @pytest.fixture
    def scraper(self):
        scraper = CNPJWSScraper()
        scraper.client = AsyncMock()
        return scraper

    def test_is_cnpj(self, scraper):
        """Test CNPJ detection."""
        assert scraper._is_cnpj("12.345.678/0001-90") is True
        assert scraper._is_cnpj("12345678000190") is True
        assert scraper._is_cnpj("Empresa Teste") is False
        assert scraper._is_cnpj("") is False

    def test_format_cnpj(self, scraper):
        """Test CNPJ formatting."""
        assert scraper._format_cnpj("12345678000190") == "12.345.678/0001-90"
        assert scraper._format_cnpj("12.345.678/0001-90") == "12.345.678/0001-90"

    def test_map_qualificacao(self, scraper):
        """Test qualificacao to role mapping."""
        assert scraper._map_qualificacao("socio") == "owner"
        assert scraper._map_qualificacao("proprietario") == "owner"
        assert scraper._map_qualificacao("diretor") == "director"
        assert scraper._map_qualificacao("gerente") == "manager"
        assert scraper._map_qualificacao("presidente") == "president"
        assert scraper._map_qualificacao("vice-presidente") == "vp"
        assert scraper._map_qualificacao("outro") == "partner"

    def test_map_cnae_to_vertical(self, scraper):
        """Test CNAE to vertical mapping."""
        assert scraper._map_cnae_to_vertical("8610") == "saude"  # Health
        assert scraper._map_cnae_to_vertical("4711") == "varejo"  # Retail
        assert scraper._map_cnae_to_vertical("6201") == "tecnologia"  # Tech
        assert scraper._map_cnae_to_vertical("5611") == "alimentacao"  # Food
        assert scraper._map_cnae_to_vertical("9999") == "outros"  # Unknown


class TestReceitaWSScraper:
    """Tests for ReceitaWS scraper."""

    @pytest.fixture
    def scraper(self):
        scraper = ReceitaWSScraper()
        scraper.client = AsyncMock()
        return scraper

    def test_is_cnpj(self, scraper):
        assert scraper._is_cnpj("12.345.678/0001-90") is True
        assert scraper._is_cnpj("12345678000190") is True

    def test_format_cnpj(self, scraper):
        assert scraper._format_cnpj("12345678000190") == "12.345.678/0001-90"

    def test_parse_address(self, scraper):
        """Test Brazilian address parsing."""
        # Full address
        addr = "RUA EXEMPLO, 123 - SALA 45 - CENTRO - SAO PAULO - SP - 01000-000"
        parts = scraper._parse_address(addr)
        assert parts["street"] == "RUA EXEMPLO"
        assert parts["number"] == "123"
        assert parts["complement"] == "SALA 45"
        assert parts["neighborhood"] == "CENTRO"
        assert parts["city"] == "SAO PAULO"
        assert parts["state"] == "SP"
        assert parts["zipcode"] == "01000000"

        # Simple address
        addr2 = "AV PAULISTA, 1000 - BELA VISTA - SAO PAULO - SP"
        parts2 = scraper._parse_address(addr2)
        assert parts2["street"] == "AV PAULISTA"
        assert parts2["number"] == "1000"
        assert parts2["neighborhood"] == "BELA VISTA"
        assert parts2["city"] == "SAO PAULO"
        assert parts2["state"] == "SP"

    def test_map_qualificacao(self, scraper):
        assert scraper._map_qualificacao("socio") == "owner"
        assert scraper._map_qualificacao("diretor") == "director"
        assert scraper._map_qualificacao("gerente") == "manager"


class TestScrapersBase:
    """Tests for base scraper utilities."""

    @pytest.fixture
    def scraper(self):
        from src.scrapers.base import BaseScraper
        # Create minimal concrete implementation
        class TestScraper(BaseScraper):
            def _setup(self): pass
            async def search(self, job): yield None
            async def enrich(self, data): return None
            async def close(self): pass
        return TestScraper()

    def test_normalize_phone(self, scraper):
        """Test phone normalization."""
        # Brazilian mobile
        assert "+5511999999999" in scraper._normalize_phone("(11) 99999-9999")
        assert "+5511999999999" in scraper._normalize_phone("+55 11 99999-9999")
        assert "+5511999999999" in scraper._normalize_phone("5511999999999")

        # Landline
        assert "+551133334444" in scraper._normalize_phone("(11) 3333-4444")

        # Invalid
        assert scraper._normalize_phone("invalid") == "invalid"

    def test_normalize_email(self, scraper):
        """Test email normalization."""
        assert scraper._normalize_email("  TEST@EXAMPLE.COM  ") == "test@example.com"
        assert scraper._normalize_email("user@domain.com") == "user@domain.com"

    def test_extract_domain(self, scraper):
        """Test domain extraction."""
        assert scraper._extract_domain("https://www.example.com/path") == "example.com"
        assert scraper._extract_domain("http://subdomain.example.com") == "subdomain.example.com"
        assert scraper._extract_domain("example.com") == "example.com"

    def test_calculate_data_quality(self, scraper):
        """Test data quality scoring."""
        # Complete data
        complete = {
            "name": "Test",
            "phone": "+5511999999999",
            "email": "test@example.com",
            "website": "https://test.com",
            "address": "Rua Teste, 123",
            "cnpj": "12.345.678/0001-90",
            "decision_makers": [{"name": "John"}],
        }
        assert scraper._calculate_data_quality(complete) == 100

        # Minimal data
        minimal = {"name": "Test"}
        assert scraper._calculate_data_quality(minimal) == 10  # Only name

        # Empty
        assert scraper._calculate_data_quality({}) == 0