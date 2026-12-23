# Scrapers package
from src.scrapers.base import BaseScraper, ScrapeResult, ScrapeJob
from src.scrapers.google_maps import GoogleMapsScraper
from src.scrapers.apollo import ApolloScraper
from src.scrapers.hunter import HunterScraper
from src.scrapers.cnpj_ws import CNPJWSScraper
from src.scrapers.receita_ws import ReceitaWSScraper
from src.scrapers.linkedin import LinkedInScraper

__all__ = [
    "BaseScraper",
    "ScrapeResult",
    "ScrapeJob",
    "GoogleMapsScraper",
    "ApolloScraper",
    "HunterScraper",
    "CNPJWSScraper",
    "ReceitaWSScraper",
    "LinkedInScraper",
]