from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Enum, ForeignKey,
    Index, Boolean, JSON, Table
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum
from typing import List

from src.database import Base


# Association table for lead tags
lead_tags = Table(
    "lead_tags",
    Base.metadata,
    Column("lead_id", Integer, ForeignKey("leads.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class TagCategory(str, PyEnum):
    VERTICAL = "vertical"          # saude, tech, varejo, etc.
    SOURCE = "source"              # google_maps, apollo, etc.
    QUALITY = "quality"            # high, medium, low
    PRIORITY = "priority"          # hot, warm, cold
    PRODUCT = "product"            # Nosso produto de interesse
    REGION = "region"              # sul, sudeste, nordeste, etc.
    SIZE = "size"                  # micro, small, medium, large
    CUSTOM = "custom"              # Tags customizadas do usuário


class Tag(Base):
    __tablename__ = "tags"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(100), nullable=False, unique=True, index=True)
    slug = Column(String(100), nullable=False, unique=True, index=True)  # URL-friendly
    category = Column(Enum(TagCategory), default=TagCategory.CUSTOM, nullable=False, index=True)
    description = Column(Text, nullable=True)
    color = Column(String(7), default="#6366f1", nullable=False)  # Hex color

    # System tags (não podem ser deletados)
    is_system = Column(Boolean, default=False, nullable=False)

    # Usage count (denormalized)
    usage_count = Column(Integer, default=0, nullable=False)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    leads = relationship("Lead", secondary=lead_tags, back_populates="tag_objects", lazy="selectin")

    def __repr__(self):
        return f"<Tag(id={self.id}, name={self.name}, category={self.category.value})>"


# Add to Lead model (in lead.py):
# tag_objects = relationship("Tag", secondary=lead_tags, back_populates="leads", lazy="selectin")