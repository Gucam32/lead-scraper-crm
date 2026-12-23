from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, UniqueConstraint, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum

from src.database import Base


class DNCSource(str, PyEnum):
    MANUAL = "manual"           # Adicionado manualmente
    CALL_OUTCOME = "call_outcome"  # Lead pediu para não ligar
    IMPORT = "import"           # Importado de lista externa
    NAO_ME_PERTURBE = "nao_me_perturbe"  # Lista oficial Brasil
    TCPA = "tcpa"               # Lista TCPA (EUA)
    GDPR = "gdpr"               # Opt-out GDPR


class DNCList(Base):
    __tablename__ = "dnc_list"

    id = Column(Integer, primary_key=True, index=True)

    # Contact identifier (phone, email, or both)
    phone = Column(String(20), nullable=True, index=True)
    phone_raw = Column(String(20), nullable=True, index=True)  # Only digits
    email = Column(String(255), nullable=True, index=True)

    # Business association (if known)
    business_name = Column(String(255), nullable=True, index=True)
    cnpj = Column(String(14), nullable=True, index=True)

    # Source
    source = Column(Enum(DNCSource), default=DNCSource.MANUAL, nullable=False, index=True)
    source_reference = Column(String(255), nullable=True)  # CallLog ID, file name, etc.

    # Details
    reason = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)

    # Scope
    applies_to_all_campaigns = Column(Boolean, default=True, nullable=False)
    campaign_ids = Column(JSON, nullable=True)  # If not global, list of campaign IDs

    # Validity
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)  # Null = permanent

    # Audit
    added_by = Column(String(100), nullable=True)
    added_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Indexes
    __table_args__ = (
        Index("ix_dnc_phone_active", "phone_raw", "is_active"),
        Index("ix_dnc_email_active", "email", "is_active"),
        Index("ix_dnc_cnpj_active", "cnpj", "is_active"),
        UniqueConstraint("phone_raw", "email", "cnpj", name="uq_dnc_contact"),
    )

    def __repr__(self):
        identifier = self.phone or self.email or self.cnpj or "unknown"
        return f"<DNCList(id={self.id}, {identifier}, active={self.is_active})>"

    @classmethod
    def normalize_phone(cls, phone: str) -> str:
        """Normalize phone to digits only."""
        import re
        return re.sub(r"\D", "", phone) if phone else ""

    @classmethod
    def check_dnc(cls, db, phone: str = None, email: str = None, cnpj: str = None) -> bool:
        """Check if contact is in DNC list."""
        from sqlalchemy import or_
        from datetime import datetime

        query = db.query(cls).filter(cls.is_active == True)

        # Filter expired
        query = query.filter(
            or_(cls.expires_at.is_(None), cls.expires_at > datetime.utcnow())
        )

        conditions = []
        if phone:
            phone_raw = cls.normalize_phone(phone)
            conditions.append(cls.phone_raw == phone_raw)
        if email:
            conditions.append(cls.email == email.lower())
        if cnpj:
            conditions.append(cls.cnpj == cnpj)

        if not conditions:
            return False

        query = query.filter(or_(*conditions))
        return db.query(query.exists()).scalar()