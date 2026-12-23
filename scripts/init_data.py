#!/usr/bin/env python
"""Initialize database with default data (tags, scripts, etc.)."""

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.database import init_db, get_db
from src.models import (
    Tag, TagCategory, LeadStatus, LeadSource,
    DecisionMakerRole, DecisionMakerSeniority
)

def init_tags(db):
    """Create default tags."""
    default_tags = [
        # Vertical tags
        {"name": "Saúde", "slug": "saude", "category": TagCategory.VERTICAL, "color": "#ef4444", "is_system": True},
        {"name": "Tecnologia", "slug": "tecnologia", "category": TagCategory.VERTICAL, "color": "#3b82f6", "is_system": True},
        {"name": "Varejo", "slug": "varejo", "category": TagCategory.VERTICAL, "color": "#f59e0b", "is_system": True},
        {"name": "Alimentação", "slug": "alimentacao", "category": TagCategory.VERTICAL, "color": "#f97316", "is_system": True},
        {"name": "Automotivo", "slug": "automotivo", "category": TagCategory.VERTICAL, "color": "#6b7280", "is_system": True},
        {"name": "Beleza", "slug": "beleza", "category": TagCategory.VERTICAL, "color": "#ec4899", "is_system": True},
        {"name": "Educação", "slug": "educacao", "category": TagCategory.VERTICAL, "color": "#8b5cf6", "is_system": True},
        {"name": "Serviços Profissionais", "slug": "servicos_profissionais", "category": TagCategory.VERTICAL, "color": "#06b6d4", "is_system": True},
        {"name": "Construção", "slug": "construcao", "category": TagCategory.VERTICAL, "color": "#84cc16", "is_system": True},
        {"name": "Imóveis", "slug": "imoveis", "category": TagCategory.VERTICAL, "color": "#f43f5e", "is_system": True},
        {"name": "Financeiro", "slug": "financeiro", "category": TagCategory.VERTICAL, "color": "#22c55e", "is_system": True},
        {"name": "Transporte", "slug": "transporte", "category": TagCategory.VERTICAL, "color": "#6366f1", "is_system": True},
        {"name": "Outros", "slug": "outros", "category": TagCategory.VERTICAL, "color": "#9ca3af", "is_system": True},

        # Source tags
        {"name": "Google Maps", "slug": "google_maps", "category": TagCategory.SOURCE, "color": "#4285f4", "is_system": True},
        {"name": "CNPJ.ws", "slug": "cnpj_ws", "category": TagCategory.SOURCE, "color": "#009688", "is_system": True},
        {"name": "Apollo.io", "slug": "apollo", "category": TagCategory.SOURCE, "color": "#ff6b35", "is_system": True},
        {"name": "Hunter.io", "slug": "hunter", "category": TagCategory.SOURCE, "color": "#ff5722", "is_system": True},
        {"name": "LinkedIn", "slug": "linkedin", "category": TagCategory.SOURCE, "color": "#0077b5", "is_system": True},
        {"name": "Importado", "slug": "import", "category": TagCategory.SOURCE, "color": "#9e9e9e", "is_system": True},
        {"name": "Manual", "slug": "manual", "category": TagCategory.SOURCE, "color": "#607d8b", "is_system": True},

        # Quality tags
        {"name": "Alta Qualidade", "slug": "high_quality", "category": TagCategory.QUALITY, "color": "#22c55e", "is_system": True},
        {"name": "Média Qualidade", "slug": "medium_quality", "category": TagCategory.QUALITY, "color": "#f59e0b", "is_system": True},
        {"name": "Baixa Qualidade", "slug": "low_quality", "category": TagCategory.QUALITY, "color": "#ef4444", "is_system": True},

        # Priority tags
        {"name": "Quente", "slug": "hot", "category": TagCategory.PRIORITY, "color": "#ef4444", "is_system": True},
        {"name": "Morno", "slug": "warm", "category": TagCategory.PRIORITY, "color": "#f59e0b", "is_system": True},
        {"name": "Frio", "slug": "cold", "category": TagCategory.PRIORITY, "color": "#3b82f6", "is_system": True},

        # Region tags
        {"name": "Sudeste", "slug": "sudeste", "category": TagCategory.REGION, "color": "#8b5cf6", "is_system": True},
        {"name": "Sul", "slug": "sul", "category": TagCategory.REGION, "color": "#06b6d4", "is_system": True},
        {"name": "Nordeste", "slug": "nordeste", "category": TagCategory.REGION, "color": "#f97316", "is_system": True},
        {"name": "Norte", "slug": "norte", "category": TagCategory.REGION, "color": "#22c55e", "is_system": True},
        {"name": "Centro-Oeste", "slug": "centro_oeste", "category": TagCategory.REGION, "color": "#f59e0b", "is_system": True},

        # Size tags
        {"name": "Micro (1-9)", "slug": "micro", "category": TagCategory.SIZE, "color": "#9ca3af", "is_system": True},
        {"name": "Pequeno (10-49)", "slug": "small", "category": TagCategory.SIZE, "color": "#6b7280", "is_system": True},
        {"name": "Médio (50-249)", "slug": "medium", "category": TagCategory.SIZE, "color": "#4b5563", "is_system": True},
        {"name": "Grande (250-999)", "slug": "large", "category": TagCategory.SIZE, "color": "#374151", "is_system": True},
        {"name": "Enterprise (1000+)", "slug": "enterprise", "category": TagCategory.SIZE, "color": "#1f2937", "is_system": True},
    ]

    for tag_data in default_tags:
        existing = db.query(Tag).filter(Tag.slug == tag_data["slug"]).first()
        if not existing:
            tag = Tag(**tag_data)
            db.add(tag)

    db.commit()
    print(f"Created {len(default_tags)} default tags")


def init_scripts(db):
    """Create default call scripts in database."""
    # This would create Script records in the database
    # For now, scripts are defined in src/crm/scripts.py
    print("Scripts are defined in src/crm/scripts.py (DEFAULT_SCRIPTS)")


def main():
    print("Initializing database...")
    init_db()

    db = next(get_db())

    print("Creating default tags...")
    init_tags(db)

    print("Checking scripts...")
    init_scripts(db)

    print("\n✅ Database initialized with default data!")
    print("\nNext steps:")
    print("1. Configure .env with your API keys")
    print("2. Run: python -m src.cli scrape google-maps 'dentistas em São Paulo' --limit 50")
    print("3. Run: python -m src.cli dial --campaign 1")


if __name__ == "__main__":
    main()