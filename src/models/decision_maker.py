from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum
from typing import Optional

from src.database import Base


class DecisionMakerRole(str, PyEnum):
    OWNER = "owner"
    CEO = "ceo"
    CTO = "cto"
    CFO = "cfo"
    COO = "coo"
    FOUNDER = "founder"
    PRESIDENT = "president"
    VP = "vp"
    DIRECTOR = "director"
    MANAGER = "manager"
    PARTNER = "partner"
    PURCHASING = "purchasing"
    IT_MANAGER = "it_manager"
    MARKETING_MANAGER = "marketing_manager"
    SALES_MANAGER = "sales_manager"
    HR_MANAGER = "hr_manager"
    FINANCE_MANAGER = "finance_manager"
    OPERATIONS_MANAGER = "operations_manager"
    OTHER = "other"


class DecisionMakerSeniority(str, PyEnum):
    C_LEVEL = "c_level"
    VP_LEVEL = "vp_level"
    DIRECTOR = "director"
    MANAGER = "manager"
    INDIVIDUAL_CONTRIBUTOR = "individual_contributor"
    UNKNOWN = "unknown"


class DecisionMaker(Base):
    __tablename__ = "decision_makers"

    id = Column(Integer, primary_key=True, index=True)

    # Link to lead
    lead_id = Column(Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    lead = relationship("Lead", back_populates="decision_makers", lazy="selectin")

    # Link to business (optional direct link)
    business_id = Column(Integer, ForeignKey("businesses.id"), nullable=True, index=True)

    # Personal Info
    first_name = Column(String(100), nullable=False, index=True)
    last_name = Column(String(100), nullable=False, index=True)
    full_name = Column(String(255), nullable=False, index=True)  # Computed/denormalized
    title = Column(String(150), nullable=True)  # Cargo original
    role = Column(Enum(DecisionMakerRole), default=DecisionMakerRole.OTHER, nullable=False, index=True)
    seniority = Column(Enum(DecisionMakerSeniority), default=DecisionMakerSeniority.UNKNOWN, nullable=False, index=True)
    department = Column(String(100), nullable=True)

    # Contact Info
    email = Column(String(255), nullable=True, index=True)
    email_verified = Column(Boolean, default=False, nullable=False)
    email_verification_date = Column(DateTime(timezone=True), nullable=True)
    email_source = Column(String(50), nullable=True)  # apollo, hunter, guessed, linkedin

    phone = Column(String(20), nullable=True, index=True)
    phone_verified = Column(Boolean, default=False, nullable=False)
    phone_type = Column(String(20), nullable=True)  # mobile, landline, voip
    phone_source = Column(String(50), nullable=True)

    mobile = Column(String(20), nullable=True, index=True)
    mobile_verified = Column(Boolean, default=False, nullable=False)

    linkedin_url = Column(String(255), nullable=True, unique=True, index=True)
    linkedin_id = Column(String(100), nullable=True, index=True)
    linkedin_verified = Column(Boolean, default=False, nullable=False)

    # Professional Info
    years_at_company = Column(Integer, nullable=True)
    years_experience = Column(Integer, nullable=True)
    previous_companies = Column(JSON, nullable=True)  # Lista de empresas anteriores
    education = Column(JSON, nullable=True)  # Formação
    skills = Column(JSON, nullable=True)  # Skills do LinkedIn

    # Decision Making Power
    is_decision_maker = Column(Boolean, default=True, nullable=False)  # Pode decidir?
    is_influencer = Column(Boolean, default=False, nullable=False)  # Influencia decisão?
    decision_areas = Column(JSON, nullable=True)  # Áreas que decide: ["ti", "marketing", "compras"]
    budget_authority = Column(Boolean, default=False, nullable=False)  # Tem verba?

    # Source Tracking
    source = Column(String(50), nullable=True, index=True)  # apollo, hunter, linkedin, guessed, cnpj
    source_data = Column(JSON, nullable=True)  # Dados brutos da fonte
    confidence_score = Column(Integer, default=50, nullable=False)  # 0-100 quão confiante estamos

    # Status
    is_primary = Column(Boolean, default=False, nullable=False, index=True)  # Contato principal
    is_active = Column(Boolean, default=True, nullable=False)
    opted_out = Column(Boolean, default=False, nullable=False)  # Pediu para não ligar
    opt_out_date = Column(DateTime(timezone=True), nullable=True)
    opt_out_reason = Column(String(255), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_contacted_at = Column(DateTime(timezone=True), nullable=True)
    last_enriched_at = Column(DateTime(timezone=True), nullable=True)

    # Indexes
    __table_args__ = (
        Index("ix_dm_lead_primary", "lead_id", "is_primary"),
        Index("ix_dm_email", "email"),
        Index("ix_dm_phone", "phone"),
        Index("ix_dm_linkedin", "linkedin_url"),
        Index("ix_dm_role_seniority", "role", "seniority"),
    )

    def __repr__(self):
        return f"<DecisionMaker(id={self.id}, name={self.full_name}, role={self.role.value}, lead={self.lead_id})>"

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def best_phone(self) -> Optional[str]:
        """Return best phone for calling."""
        if self.mobile and self.mobile_verified:
            return self.mobile
        if self.phone and self.phone_verified:
            return self.phone
        if self.mobile:
            return self.mobile
        return self.phone

    @property
    def best_email(self) -> Optional[str]:
        """Return best email."""
        if self.email and self.email_verified:
            return self.email
        return self.email

    @property
    def role_display(self) -> str:
        """Human readable role."""
        role_map = {
            DecisionMakerRole.OWNER: "Sócio/Proprietário",
            DecisionMakerRole.CEO: "CEO",
            DecisionMakerRole.CTO: "CTO",
            DecisionMakerRole.CFO: "CFO",
            DecisionMakerRole.COO: "COO",
            DecisionMakerRole.FOUNDER: "Fundador",
            DecisionMakerRole.PRESIDENT: "Presidente",
            DecisionMakerRole.VP: "Vice-Presidente",
            DecisionMakerRole.DIRECTOR: "Diretor",
            DecisionMakerRole.MANAGER: "Gerente",
            DecisionMakerRole.PARTNER: "Sócio",
            DecisionMakerRole.PURCHASING: "Compras",
            DecisionMakerRole.IT_MANAGER: "Gerente de TI",
            DecisionMakerRole.MARKETING_MANAGER: "Gerente de Marketing",
            DecisionMakerRole.SALES_MANAGER: "Gerente de Vendas",
            DecisionMakerRole.HR_MANAGER: "Gerente de RH",
            DecisionMakerRole.FINANCE_MANAGER: "Gerente Financeiro",
            DecisionMakerRole.OPERATIONS_MANAGER: "Gerente de Operações",
            DecisionMakerRole.OTHER: "Outro",
        }
        return role_map.get(self.role, self.role.value)

    @property
    def priority_score(self) -> int:
        """Calculate priority for calling (higher = call first)."""
        score = 0
        # Role priority
        role_scores = {
            DecisionMakerRole.OWNER: 100,
            DecisionMakerRole.CEO: 95,
            DecisionMakerRole.CTO: 95,
            DecisionMakerRole.CFO: 90,
            DecisionMakerRole.COO: 90,
            DecisionMakerRole.FOUNDER: 95,
            DecisionMakerRole.PRESIDENT: 90,
            DecisionMakerRole.VP: 85,
            DecisionMakerRole.DIRECTOR: 80,
            DecisionMakerRole.PARTNER: 75,
            DecisionMakerRole.MANAGER: 60,
            DecisionMakerRole.IT_MANAGER: 65,
            DecisionMakerRole.MARKETING_MANAGER: 65,
            DecisionMakerRole.SALES_MANAGER: 65,
            DecisionMakerRole.PURCHASING: 70,
            DecisionMakerRole.FINANCE_MANAGER: 55,
            DecisionMakerRole.HR_MANAGER: 40,
            DecisionMakerRole.OPERATIONS_MANAGER: 50,
            DecisionMakerRole.OTHER: 30,
        }
        score += role_scores.get(self.role, 30)

        # Seniority bonus
        seniority_scores = {
            DecisionMakerSeniority.C_LEVEL: 20,
            DecisionMakerSeniority.VP_LEVEL: 15,
            DecisionMakerSeniority.DIRECTOR: 10,
            DecisionMakerSeniority.MANAGER: 5,
        }
        score += seniority_scores.get(self.seniority, 0)

        # Contact quality
        if self.mobile_verified:
            score += 15
        elif self.phone_verified:
            score += 10
        if self.email_verified:
            score += 5
        if self.linkedin_verified:
            score += 5

        # Decision power
        if self.budget_authority:
            score += 15
        if self.is_decision_maker:
            score += 10

        # Penalties
        if self.opted_out:
            score -= 1000
        if not self.is_active:
            score -= 100

        return max(0, score)