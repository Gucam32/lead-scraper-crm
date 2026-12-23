# Lead Scraper CRM

Sistema completo para **raspagem de leads B2B** + **CRM de cold calling** com tracking de status de abordagem.

## 🎯 Funcionalidades

### Scrapers (Múltiplas Fontes)
- **Google Maps Places API** - Negócios locais com reviews, telefone, site
- **Apollo.io / Hunter.io** - Emails e dados de decision makers
- **LinkedIn Sales Navigator** - Via API não-oficial / Selenium
- **Yellow Pages / Yelp / Bing Places** - Fontes alternativas
- **CNPJ.ws / ReceitaWS** - Dados oficiais brasileiros (CNPJ, sócios, CNAE)

### CRM de Cold Calling
- **Pipeline de status**: `new` → `calling` → `answered`/`voicemail`/`no_answer` → `meeting_scheduled`/`closed_won`/`closed_lost`/`dnc`
- **Log de tentativas** com gravação, duração, anotações
- **Agendamento de follow-ups** automático
- **Scripts de abordagem** por vertical/segmento
- **Discador integrado** (Twilio, Asterisk, ou click-to-call)

### Organização
- **Tags** por vertical (saúde, tech, varejo, etc.)
- **Listas** (campanhas, regiões, fontes)
- **Deduplicação** automática (telefone, email, CNPJ)
- **Enriquecimento** em lote (busca email, LinkedIn, tamanho empresa)

## 🚀 Quick Start

```bash
# Instalar
pip install -r requirements.txt
playwright install chromium

# Configurar APIs (copie .env.example para .env)
cp .env.example .env
# Edite .env com suas chaves de API

# Raspar leads de uma região/vertical
python -m src.cli scrape --query "dentistas em São Paulo" --source google_maps --limit 100

# Ver leads raspados
python -m src.cli list --status new --limit 50

# Iniciar sessão de cold calling
python -m src.cli call --list-id 1

# Exportar para discador
python -m src.cli export --format csv --status new,calling
```

## 📊 Status Pipeline

```
NEW → CALLING → ANSWERED → MEETING_SCHEDULED → CLOSED_WON
              ↳ VOICEMAIL → FOLLOW_UP
              ↳ NO_ANSWER → RETRY (max 3)
              ↳ DNC (Do Not Call) → ARCHIVED
              ↳ CLOSED_LOST → ARCHIVED
```

## 🏗️ Arquitetura

```
lead-scraper-crm/
├── src/
│   ├── scrapers/          # Módulos de raspagem
│   │   ├── google_maps.py
│   │   ├── apollo.py
│   │   ├── linkedin.py
│   │   ├── cnpj_ws.py
│   │   └── base.py
│   ├── models/            # SQLAlchemy models
│   │   ├── lead.py
│   │   ├── business.py
│   │   ├── decision_maker.py
│   │   ├── call_log.py
│   │   └── campaign.py
│   ├── crm/               # Lógica de CRM
│   │   ├── pipeline.py
│   │   ├── dialer.py
│   │   ├── scripts.py
│   │   └── follow_up.py
│   ├── enrichment/        # Enriquecimento de dados
│   │   ├── email_finder.py
│   │   ├── linkedin_finder.py
│   │   └── company_enricher.py
│   ├── cli.py             # CLI principal
│   ├── database.py        # DB session
│   └── config.py          # Configuração
├── tests/
├── alembic/               # Migrations
├── .env.example
├── requirements.txt
└── pyproject.toml
```

## ⚙️ Configuração (.env)

```env
# Database
DATABASE_URL=sqlite:///leads.db

# Google Maps Places API
GOOGLE_MAPS_API_KEY=your_key

# Apollo.io
APOLLO_API_KEY=your_key

# Hunter.io
HUNTER_API_KEY=your_key

# Twilio (para discador)
TWILIO_ACCOUNT_SID=xxx
TWILIO_AUTH_TOKEN=xxx
TWILIO_PHONE_NUMBER=+5511999999999

# CNPJ.ws (gratuito)
CNPJ_WS_TOKEN=optional

# Proxy (opcional)
PROXY_URL=http://user:pass@proxy:port
```

## 📞 Integração com Discadores

Exporta formatos compatíveis:
- **CSV** → Five9, Talkdesk, Aircall, PhoneBurner
- **Excel** → Import manual
- **JSON** → API customizada
- **VICIdial / Asterisk** → Formato nativo

## ⚠️ Legal & Compliance

- **LGPD/GDPR**: Only scrape public data, respect robots.txt
- **DNC Lists**: Integração com "Não Me Perturbe" (Brasil)
- **Rate Limiting**: Built-in delays, proxy rotation
- **Terms of Service**: Use APIs oficiais quando possível

## 📈 Roadmap

- [ ] Dashboard Web (FastAPI + React)
- [ ] WhatsApp Business API integration
- [ ] IA para scoring de leads
- [ ] Gravação + transcrição de chamadas (Whisper)
- [ ] Multi-tenant (agências)