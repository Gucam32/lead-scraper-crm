import asyncio
import logging
from typing import AsyncGenerator, Dict, Any, List, Optional
from dataclasses import dataclass
import googlemaps
from googlemaps.places import places_nearby, place
import httpx

from src.scrapers.base import BaseScraper, ScrapeResult, ScrapeJob, ScrapeStatus
from src.config import settings

logger = logging.getLogger(__name__)


class GoogleMapsScraper(BaseScraper):
    """Scraper for Google Maps Places API."""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.client = None
        self.async_client = None

    def _setup(self) -> None:
        api_key = self.config.get("api_key") or settings.google_maps_api_key
        if not api_key:
            raise ValueError("Google Maps API key required")
        try:
            self.client = googlemaps.Client(key=api_key)
            self._valid_key = True
        except ValueError as e:
            logger.warning(f"Google Maps client init failed: {e}")
            self.client = None
            self._valid_key = False
        # For async, we'll use httpx directly
        self.async_client = httpx.AsyncClient(timeout=30.0)

    async def search(self, job: ScrapeJob) -> AsyncGenerator[ScrapeResult, None]:
        """Search for businesses using Google Maps Places API."""
        if not getattr(self, '_valid_key', False):
            logger.warning("Google Maps search skipped: invalid or missing API key")
            return
        query = job.query
        location = job.location
        radius = job.radius
        limit = job.limit

        logger.info(f"Google Maps search: '{query}' near '{location}' radius={radius}m limit={limit}")

        try:
            # Geocode location if it's a string
            lat, lng = await self._geocode_location(location)

            # Search nearby places
            results_yielded = 0
            next_page_token = None

            while results_yielded < limit:
                # Build request
                params = {
                    "location": f"{lat},{lng}",
                    "radius": min(radius, 50000),  # Max 50km
                    "keyword": query,
                    "language": "pt-BR",
                }

                if next_page_token:
                    params["page_token"] = next_page_token
                    # Wait for next page token to become valid
                    await asyncio.sleep(2)

                # Make request
                response = await self._places_nearby_async(params)

                if response.get("status") != "OK":
                    logger.error(f"Places API error: {response.get('status')} - {response.get('error_message')}")
                    break

                places = response.get("results", [])

                for place_data in places:
                    if results_yielded >= limit:
                        break

                    # Get detailed info
                    detail_result = await self._get_place_details(place_data["place_id"])
                    if detail_result.success:
                        yield detail_result
                        results_yielded += 1

                next_page_token = response.get("next_page_token")
                if not next_page_token:
                    break

                # Rate limiting
                await asyncio.sleep(settings.rate_limit_delay)

        except Exception as e:
            logger.exception(f"Google Maps search failed: {e}")
            yield ScrapeResult(
                success=False,
                error=str(e),
                source="google_maps"
            )

    async def enrich(self, business_data: Dict[str, Any]) -> ScrapeResult:
        """Enrich business with Google Maps data."""
        # Try to find by name + address
        name = business_data.get("name", "")
        address = business_data.get("address", "")

        if not name:
            return ScrapeResult(success=False, error="Business name required", source="google_maps")

        query = f"{name} {address}".strip()
        try:
            # Text search
            params = {
                "query": query,
                "language": "pt-BR",
                "fields": "place_id,name,formatted_address,geometry,types,rating,user_ratings_total,"
                          "formatted_phone_number,website,opening_hours,photos,price_level,reviews"
            }
            response = await self._text_search_async(params)

            if response.get("status") == "OK" and response.get("results"):
                place_id = response["results"][0]["place_id"]
                return await self._get_place_details(place_id)

            return ScrapeResult(success=False, error="Not found", source="google_maps")

        except Exception as e:
            logger.exception(f"Enrichment failed: {e}")
            return ScrapeResult(success=False, error=str(e), source="google_maps")

    async def _geocode_location(self, location: str) -> tuple:
        """Geocode location string to lat/lng."""
        if not getattr(self, '_valid_key', False):
            # Default to São Paulo if no valid key
            return -23.5505, -46.6333
        if not location:
            # Default to São Paulo
            return -23.5505, -46.6333

        # Check if already lat,lng
        try:
            parts = location.split(",")
            if len(parts) == 2:
                return float(parts[0].strip()), float(parts[1].strip())
        except:
            pass

        # Geocode
        params = {
            "address": location,
            "language": "pt-BR",
        }
        response = await self._geocode_async(params)

        if response.get("status") == "OK" and response.get("results"):
            loc = response["results"][0]["geometry"]["location"]
            return loc["lat"], loc["lng"]

        # Default fallback
        logger.warning(f"Could not geocode '{location}', using São Paulo")
        return -23.5505, -46.6333

    async def _get_place_details(self, place_id: str) -> ScrapeResult:
        """Get detailed place information."""
        params = {
            "place_id": place_id,
            "language": "pt-BR",
            "fields": "place_id,name,formatted_address,geometry,types,rating,user_ratings_total,"
                      "formatted_phone_number,international_phone_number,website,opening_hours,"
                      "photos,price_level,reviews,address_components,business_status,"
                      "url,utc_offset,vicinity,plus_code"
        }
        response = await self._place_details_async(params)

        if response.get("status") != "OK":
            return ScrapeResult(
                success=False,
                error=response.get("error_message", "Place details failed"),
                source="google_maps"
            )

        result = response.get("result", {})

        # Extract structured data
        data = self._parse_place_result(result)
        data["source_id"] = place_id

        return ScrapeResult(
            success=True,
            data=data,
            source="google_maps",
            source_id=place_id,
            raw_data=result
        )

    def _parse_place_result(self, result: Dict) -> Dict[str, Any]:
        """Parse Google Places result into our data model."""
        address_components = result.get("address_components", [])

        # Extract address parts
        address_parts = {
            "street_number": "",
            "route": "",
            "neighborhood": "",
            "city": "",
            "state": "",
            "postal_code": "",
            "country": "BR",
        }

        for component in address_components:
            types = component.get("types", [])
            long_name = component.get("long_name", "")

            if "street_number" in types:
                address_parts["street_number"] = long_name
            elif "route" in types:
                address_parts["route"] = long_name
            elif "sublocality_level_1" in types or "neighborhood" in types:
                address_parts["neighborhood"] = long_name
            elif "locality" in types:
                address_parts["city"] = long_name
            elif "administrative_area_level_1" in types:
                address_parts["state"] = long_name
            elif "postal_code" in types:
                address_parts["postal_code"] = long_name
            elif "country" in types:
                address_parts["country"] = long_name

        # Build formatted address
        street = f"{address_parts['route']} {address_parts['street_number']}".strip()

        # Phones
        phone = result.get("formatted_phone_number", "")
        intl_phone = result.get("international_phone_number", "")

        # Website
        website = result.get("website", "")

        # Geometry
        geometry = result.get("geometry", {}).get("location", {})
        lat = geometry.get("lat")
        lng = geometry.get("lng")

        # Types -> vertical mapping
        types = result.get("types", [])
        vertical = self._map_types_to_vertical(types)

        # Opening hours
        opening_hours = result.get("opening_hours", {})
        hours_text = opening_hours.get("weekday_text", [])

        # Photos
        photos = result.get("photos", [])
        photo_urls = []
        for photo in photos[:5]:
            ref = photo.get("photo_reference")
            if ref:
                photo_urls.append(f"https://maps.googleapis.com/maps/api/place/photo?maxwidth=800&photoreference={ref}&key={settings.google_maps_api_key}")

        return {
            "name": result.get("name", ""),
            "trade_name": result.get("name", ""),  # Google doesn't distinguish
            "street": street,
            "number": address_parts["street_number"],
            "neighborhood": address_parts["neighborhood"],
            "city": address_parts["city"],
            "state": address_parts["state"],
            "zipcode": address_parts["postal_code"],
            "country": address_parts["country"],
            "formatted_address": result.get("formatted_address", ""),
            "latitude": lat,
            "longitude": lng,
            "phone": self._normalize_phone(phone),
            "phone_international": self._normalize_phone(intl_phone),
            "website": website,
            "google_place_id": result.get("place_id", ""),
            "google_rating": result.get("rating"),
            "google_reviews_count": result.get("user_ratings_total"),
            "google_price_level": result.get("price_level"),
            "google_types": types,
            "google_photos": photo_urls,
            "google_opening_hours": hours_text,
            "business_status": result.get("business_status", "OPERATIONAL"),
            "vertical": vertical,
            "data_quality_score": 0,  # Will be calculated
        }

    def _map_types_to_vertical(self, types: List[str]) -> str:
        """Map Google Places types to our verticals."""
        type_to_vertical = {
            # Health
            "doctor": "saude", "dentist": "saude", "hospital": "saude",
            "pharmacy": "saude", "physiotherapist": "saude", "veterinary_care": "saude",

            # Food
            "restaurant": "alimentacao", "cafe": "alimentacao", "bakery": "alimentacao",
            "bar": "alimentacao", "meal_takeaway": "alimentacao", "meal_delivery": "alimentacao",

            # Retail
            "store": "varejo", "shopping_mall": "varejo", "supermarket": "varejo",
            "clothing_store": "varejo", "shoe_store": "varejo", "jewelry_store": "varejo",
            "electronics_store": "varejo", "furniture_store": "varejo", "home_goods_store": "varejo",

            # Automotive
            "car_dealer": "automotivo", "car_repair": "automotivo", "car_wash": "automotivo",
            "gas_station": "automotivo", "parking": "automotivo",

            # Beauty
            "beauty_salon": "beleza", "hair_care": "beleza", "spa": "beleza",

            # Professional
            "lawyer": "servicos_profissionais", "accountant": "servicos_profissionais",
            "real_estate_agency": "imoveis", "insurance_agency": "seguros",

            # Education
            "school": "educacao", "university": "educacao",

            # Tech
            "software_company": "tecnologia", "computer_store": "tecnologia",

            # Construction
            "construction_company": "construcao", "electrician": "construcao",
            "plumber": "construcao", "roofing_contractor": "construcao",
        }

        for t in types:
            if t in type_to_vertical:
                return type_to_vertical[t]

        return "outros"

    # Async HTTP methods
    async def _places_nearby_async(self, params: Dict) -> Dict:
        url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
        params["key"] = settings.google_maps_api_key
        response = await self.async_client.get(url, params=params)
        return response.json()

    async def _place_details_async(self, params: Dict) -> Dict:
        url = "https://maps.googleapis.com/maps/api/place/details/json"
        params["key"] = settings.google_maps_api_key
        response = await self.async_client.get(url, params=params)
        return response.json()

    async def _text_search_async(self, params: Dict) -> Dict:
        url = "https://maps.googleapis.com/maps/api/place/textsearch/json"
        params["key"] = settings.google_maps_api_key
        response = await self.async_client.get(url, params=params)
        return response.json()

    async def _geocode_async(self, params: Dict) -> Dict:
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params["key"] = settings.google_maps_api_key
        response = await self.async_client.get(url, params=params)
        return response.json()

    async def close(self) -> None:
        if self.async_client:
            await self.async_client.aclose()