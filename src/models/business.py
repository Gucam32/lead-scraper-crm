from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, Float, JSON, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum
from typing import Optional, List

from src.database import Base


class BusinessSize(str, PyEnum):
    MICRO = "micro"          # 1-9 employees
    SMALL = "small"          # 10-49
    MEDIUM = "medium"        # 50-249
    LARGE = "large"          # 250-999
    ENTERPRISE = "enterprise" # 1000+


class Business(Base):
    __tablename__ = "businesses"

    id = Column(Integer, primary_key=True, index=True)

    # Basic Info
    name = Column(String(255), nullable=False, index=True)
    trade_name = Column(String(255), nullable=True, index=True)  # Nome fantasia
    legal_name = Column(String(255), nullable=True)  # Razão social

    # Classification
    cnae_primary = Column(String(10), nullable=True, index=True)  # CNAE principal
    cnae_secondary = Column(JSON, nullable=True)  # CNAEs secundários
    cnae_description = Column(String(255), nullable=True)
    vertical = Column(String(100), nullable=True, index=True)  # Nossa classificação: saude, tech, varejo, etc.
    sub_vertical = Column(String(100), nullable=True)

    # Size & Revenue
    size = Column(Enum(BusinessSize), nullable=True, index=True)
    employee_count = Column(Integer, nullable=True)
    employee_count_min = Column(Integer, nullable=True)
    employee_count_max = Column(Integer, nullable=True)
    estimated_revenue = Column(Float, nullable=True)  # Em BRL
    revenue_range = Column(String(50), nullable=True)  # Ex: "1M-5M"

    # Location
    address_street = Column(String(255), nullable=True)
    address_number = Column(String(20), nullable=True)
    address_complement = Column(String(100), nullable=True)
    address_neighborhood = Column(String(100), nullable=True, index=True)
    address_city = Column(String(100), nullable=True, index=True)
    address_state = Column(String(2), nullable=True, index=True)  # UF
    address_zipcode = Column(String(10), nullable=True, index=True)  # CEP
    address_country = Column(String(2), default="BR", nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    formatted_address = Column(Text, nullable=True)

    # Contact
    phone_primary = Column(String(20), nullable=True, index=True)
    phone_secondary = Column(String(20), nullable=True)
    phone_whatsapp = Column(String(20), nullable=True, index=True)
    email_primary = Column(String(255), nullable=True, index=True)
    email_secondary = Column(String(255), nullable=True)
    website = Column(String(255), nullable=True)
    social_media = Column(JSON, nullable=True)  # {linkedin, instagram, facebook, twitter}

    # Legal (Brasil)
    cnpj = Column(String(18), nullable=True, unique=True, index=True)  # Formatado: 00.000.000/0000-00
    cnpj_raw = Column(String(14), nullable=True, unique=True, index=True)  # Só números
    ie = Column(String(20), nullable=True)  # Inscrição Estadual
    im = Column(String(20), nullable=True)  # Inscrição Municipal
    legal_nature = Column(String(100), nullable=True)  # Natureza jurídica
    opening_date = Column(DateTime(timezone=True), nullable=True)  # Data abertura
    situation = Column(String(50), nullable=True)  # Ativa, Baixada, Nula, etc.
    situation_date = Column(DateTime(timezone=True), nullable=True)
    special_situation = Column(String(100), nullable=True)
    special_situation_date = Column(DateTime(timezone=True), nullable=True)
    capital_social = Column(Float, nullable=True)

    # Google Maps / Places data
    google_place_id = Column(String(255), nullable=True, unique=True, index=True)
    google_rating = Column(Float, nullable=True)
    google_reviews_count = Column(Integer, nullable=True)
    google_price_level = Column(Integer, nullable=True)  # 0-4
    google_types = Column(JSON, nullable=True)  # Tipos do Google Places
    google_photos = Column(JSON, nullable=True)
    google_opening_hours = Column(JSON, nullable=True)

    # Metadata
    data_quality_score = Column(Integer, default=0, nullable=False)  # 0-100
    last_enriched_at = Column(DateTime(timezone=True), nullable=True)
    enrichment_sources = Column(JSON, nullable=True)  # Quais fontes enriqueceram

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    leads = relationship("Lead", back_populates="business", lazy="selectin")

    # Indexes
    __table_args__ = (
        Index("ix_businesses_city_state", "address_city", "address_state"),
        Index("ix_businesses_cnae_city", "cnae_primary", "address_city"),
        Index("ix_businesses_vertical_city", "vertical", "address_city"),
        Index("ix_businesses_name_city", "name", "address_city"),
    )

    def __repr__(self):
        return f"<Business(id={self.id}, name={self.name}, cnpj={self.cnpj}, city={self.address_city})>"

    @property
    def full_address(self) -> str:
        parts = [
            self.address_street,
            self.address_number,
            self.address_complement,
            self.address_neighborhood,
            self.address_city,
            self.address_state,
            self.address_zipcode,
        ]
        return ", ".join(filter(None, parts))

    @property
    def primary_phone_formatted(self) -> Optional[str]:
        """Return formatted phone for display."""
        if not self.phone_primary:
            return None
        # Implementation would use phonenumbers library
        return self.phone_primary

    @property
    def has_valid_contact(self) -> bool:
        return bool(self.phone_primary or self.email_primary or self.phone_whatsapp)

    @property
    def display_name(self) -> str:
        return self.trade_name or self.name