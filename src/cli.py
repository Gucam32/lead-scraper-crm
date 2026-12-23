#!/usr/bin/env python
"""Lead Scraper CRM - Command Line Interface."""

import asyncio
import sys
from typing import Optional, List
from datetime import datetime, timedelta

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.prompt import Prompt, Confirm
from sqlalchemy import func, or_

from src.config import settings
from src.database import init_db, get_db, get_db_direct
from src.models import (
    Lead, LeadStatus, LeadSource, Business, DecisionMaker,
    CallLog, CallOutcome, Campaign, CampaignStatus, List, ListType,
    Tag, DNCList, DNCSource
)
from src.scrapers import (
    GoogleMapsScraper, CNPJWSScraper, ApolloScraper, HunterScraper
)
from src.crm.pipeline import PipelineManager
from src.crm.dialer import ManualDialer
from src.crm.scripts import ScriptManager

app = typer.Typer(name="lead-scraper", help="Lead Scraper CRM for Cold Calling")
console = Console()


# ============================================================
# Database Commands
# ============================================================

@app.command()
def initdb():
    """Initialize database tables."""
    console.print("[yellow]Initializing database...[/yellow]")
    init_db()
    console.print("[green]✓ Database initialized![/green]")


@app.command()
def resetdb(confirm: bool = typer.Option(False, "--yes", "-y", help="Confirm reset")):
    """Reset database (DANGEROUS - deletes all data)."""
    if not confirm:
        confirm = Confirm.ask("[red]This will DELETE ALL DATA. Continue?[/red]")
    if confirm:
        from src.database import drop_db, init_db
        drop_db()
        init_db()
        console.print("[green]✓ Database reset![/green]")
    else:
        console.print("[yellow]Cancelled.[/yellow]")


# ============================================================
# Scraping Commands
# ============================================================

scrape_app = typer.Typer(name="scrape", help="Scrape leads from various sources")
app.add_typer(scrape_app)


@scrape_app.command("google-maps")
def scrape_google_maps(
    query: str = typer.Argument(..., help="Search query (e.g., 'dentistas em São Paulo')"),
    location: str = typer.Option("São Paulo, SP", "--location", "-l", help="Location for search"),
    radius: int = typer.Option(50000, "--radius", "-r", help="Search radius in meters (max 50000)"),
    limit: int = typer.Option(100, "--limit", help="Maximum results to fetch"),
    campaign_id: Optional[int] = typer.Option(None, "--campaign", "-c", help="Associate with campaign"),
    list_name: Optional[str] = typer.Option(None, "--list", help="Create list with this name"),
):
    """Scrape leads from Google Maps Places API."""
    if not settings.google_maps_api_key:
        console.print("[red]Error: GOOGLE_MAPS_API_KEY not configured in .env[/red]")
        raise typer.Exit(1)

    async def _scrape():
        from src.database import get_db
        db = get_db_direct()

        scraper = GoogleMapsScraper({"api_key": settings.google_maps_api_key})

        job = ScrapeJob(
            query=query,
            location=location,
            radius=radius,
            limit=limit,
        )

        # Create campaign/list if specified
        campaign = None
        lead_list = None
        if campaign_id:
            campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
            if not campaign:
                console.print(f"[red]Campaign {campaign_id} not found[/red]")
                return

        if list_name:
            lead_list = List(name=list_name, type=ListType.SCRAPED, campaign_id=campaign_id)
            db.add(lead_list)
            db.flush()

        console.print(f"[cyan]Searching Google Maps: '{query}' near '{location}'...[/cyan]")

        created = 0
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Scraping...", total=limit)

            async for result in scraper.search(job):
                if not result.success:
                    console.print(f"[red]Error: {result.error}[/red]")
                    continue

                # Create lead from result
                lead = _create_lead_from_scrape(db, result, campaign, lead_list)
                if lead:
                    created += 1
                    progress.update(task, advance=1, description=f"Created {created} leads")

                if created >= limit:
                    break

        await scraper.close()

        if lead_list:
            lead_list.lead_count = created
            db.add(lead_list)

        db.commit()
        console.print(f"[green]✓ Created {created} leads![/green]")

    asyncio.run(_scrape())


@scrape_app.command("cnpj")
def scrape_cnpj(
    query: str = typer.Argument(..., help="CNPJ, company name, or CNAE + city"),
    limit: int = typer.Option(50, "--limit", help="Maximum results"),
    campaign_id: Optional[int] = typer.Option(None, "--campaign", "-c"),
    list_name: Optional[str] = typer.Option(None, "--list"),
):
    """Scrape leads from CNPJ.ws (Brazilian company registry)."""

    async def _scrape():
        from src.database import get_db
        db = get_db_direct()

        scraper = CNPJWSScraper()

        job = ScrapeJob(query=query, limit=limit)

        campaign = None
        lead_list = None
        if campaign_id:
            campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
        if list_name:
            lead_list = List(name=list_name, type=ListType.SCRAPED, campaign_id=campaign_id)
            db.add(lead_list)
            db.flush()

        console.print(f"[cyan]Searching CNPJ.ws: '{query}'...[/cyan]")

        created = 0
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Scraping...", total=limit)

            async for result in scraper.search(job):
                if not result.success:
                    console.print(f"[red]Error: {result.error}[/red]")
                    continue

                lead = _create_lead_from_scrape(db, result, campaign, lead_list)
                if lead:
                    created += 1
                    progress.update(task, advance=1, description=f"Created {created} leads")

                if created >= limit:
                    break

        await scraper.close()

        if lead_list:
            lead_list.lead_count = created
            db.add(lead_list)

        db.commit()
        console.print(f"[green]✓ Created {created} leads![/green]")

    asyncio.run(_scrape())


def _create_lead_from_scrape(db, result, campaign, lead_list) -> Optional[Lead]:
    """Create lead from scrape result."""
    data = result.data

    # Check if already exists (by source + source_id)
    existing = db.query(Lead).filter(
        Lead.source == LeadSource(result.source),
        Lead.source_id == result.source_id
    ).first()
    if existing:
        return None

    # Create or find business
    business = None
    if data.get("cnpj"):
        business = db.query(Business).filter(Business.cnpj_raw == data["cnpj"].replace(".", "").replace("/", "").replace("-", "")).first()
    if not business and data.get("google_place_id"):
        business = db.query(Business).filter(Business.google_place_id == data["google_place_id"]).first()
    if not business and data.get("name") and data.get("city"):
        business = db.query(Business).filter(
            Business.name == data["name"],
            Business.address_city == data["city"]
        ).first()

    if not business:
        business = Business(
            name=data.get("name", ""),
            trade_name=data.get("trade_name") or data.get("name", ""),
            legal_name=data.get("legal_name"),
            cnpj=data.get("cnpj"),
            cnpj_raw=data.get("cnpj_raw"),
            cnae_primary=data.get("cnae_primary"),
            cnae_description=data.get("cnae_description"),
            cnae_secondary=data.get("cnae_secondary"),
            vertical=data.get("vertical"),
            street=data.get("street"),
            number=data.get("number"),
            complement=data.get("complement"),
            neighborhood=data.get("neighborhood"),
            city=data.get("city"),
            state=data.get("state"),
            zipcode=data.get("zipcode"),
            phone_primary=data.get("phone"),
            phone_whatsapp=data.get("phone_whatsapp"),
            email_primary=data.get("email"),
            website=data.get("website"),
            google_place_id=data.get("google_place_id"),
            google_rating=data.get("google_rating"),
            google_reviews_count=data.get("google_reviews_count"),
            google_price_level=data.get("google_price_level"),
            google_types=data.get("google_types"),
            google_photos=data.get("google_photos"),
            google_opening_hours=data.get("google_opening_hours"),
            data_quality_score=data.get("data_quality_score", 0),
        )
        db.add(business)
        db.flush()

    # Create decision makers
    decision_makers = []
    for dm_data in data.get("decision_makers", []):
        from src.models.decision_maker import DecisionMakerRole
        role_str = dm_data.get("role", "other")
        try:
            role = DecisionMakerRole(role_str)
        except ValueError:
            role = DecisionMakerRole.OTHER

        dm = DecisionMaker(
            lead=None,  # Will set after lead creation
            business_id=business.id,
            first_name=dm_data.get("full_name", "").split()[0] if dm_data.get("full_name") else "",
            last_name=" ".join(dm_data.get("full_name", "").split()[1:]) if dm_data.get("full_name") and len(dm_data["full_name"].split()) > 1 else "",
            full_name=dm_data.get("full_name", ""),
            role=role,
            source=result.source,
            source_data=dm_data,
            confidence_score=70,
            is_primary=dm_data.get("is_primary", False),
        )
        decision_makers.append(dm)

    # Create lead
    lead = Lead(
        source=LeadSource(result.source),
        source_id=result.source_id,
        source_data=result.raw_data,
        status=LeadStatus.NEW,
        campaign_id=campaign.id if campaign else None,
        list_id=lead_list.id if lead_list else None,
        business_id=business.id,
        score=data.get("data_quality_score", 0),
    )
    db.add(lead)
    db.flush()

    # Link decision makers
    for dm in decision_makers:
        dm.lead_id = lead.id
        db.add(dm)

    return lead


# ============================================================
# Lead Management Commands
# ============================================================

lead_app = typer.Typer(name="lead", help="Manage leads")
app.add_typer(lead_app)


@lead_app.command("list")
def list_leads(
    status: Optional[str] = typer.Option(None, "--status", "-s", help="Filter by status"),
    campaign_id: Optional[int] = typer.Option(None, "--campaign", "-c"),
    list_id: Optional[int] = typer.Option(None, "--list", "-l"),
    limit: int = typer.Option(50, "--limit"),
    offset: int = typer.Option(0, "--offset"),
):
    """List leads with filters."""
    db = get_db_direct()

    query = db.query(Lead)

    if status:
        try:
            query = query.filter(Lead.status == LeadStatus(status))
        except ValueError:
            console.print(f"[red]Invalid status. Valid: {[s.value for s in LeadStatus]}[/red]")
            return

    if campaign_id:
        query = query.filter(Lead.campaign_id == campaign_id)
    if list_id:
        query = query.filter(Lead.list_id == list_id)

    leads = query.order_by(Lead.created_at.desc()).offset(offset).limit(limit).all()

    if not leads:
        console.print("[yellow]No leads found[/yellow]")
        return

    table = Table(title=f"Leads ({len(leads)} shown)")
    table.add_column("ID", style="cyan")
    table.add_column("Status", style="magenta")
    table.add_column("Company", style="green")
    table.add_column("Contact", style="yellow")
    table.add_column("Role", style="blue")
    table.add_column("Phone", style="white")
    table.add_column("Attempts", style="red")
    table.add_column("Next Follow-up", style="dim")

    for lead in leads:
        dm = lead.primary_decision_maker
        table.add_row(
            str(lead.id),
            lead.status.value,
            lead.business.display_name if lead.business else "N/A",
            dm.display_name if dm else "N/A",
            dm.role_display if dm else "N/A",
            dm.best_phone if dm else (lead.business.phone_primary if lead.business else "N/A"),
            f"{lead.call_attempts}/{lead.max_attempts}",
            lead.next_follow_up_at.strftime("%d/%m %H:%M") if lead.next_follow_up_at else "—",
        )

    console.print(table)


@lead_app.command("show")
def show_lead(lead_id: int):
    """Show detailed lead information."""
    db = get_db_direct()
    lead = db.query(Lead).filter(Lead.id == lead_id).first()

    if not lead:
        console.print(f"[red]Lead {lead_id} not found[/red]")
        return

    # Lead info
    console.print(Panel.fit(
        f"[bold]Lead #{lead.id}[/bold]\n"
        f"Status: [magenta]{lead.status.value}[/magenta]\n"
        f"Source: [cyan]{lead.source.value}[/cyan] (ID: {lead.source_id})\n"
        f"Campaign: {lead.campaign.name if lead.campaign else 'N/A'}\n"
        f"List: {lead.list.name if lead.list else 'N/A'}\n"
        f"Score: {lead.score}/100\n"
        f"Attempts: {lead.call_attempts}/{lead.max_attempts}\n"
        f"Created: {lead.created_at.strftime('%d/%m/%Y %H:%M')}\n"
        f"Last Contact: {lead.last_contacted_at.strftime('%d/%m/%Y %H:%M') if lead.last_contacted_at else 'Never'}\n"
        f"Next Follow-up: {lead.next_follow_up_at.strftime('%d/%m/%Y %H:%M') if lead.next_follow_up_at else 'Not scheduled'}\n"
        f"Notes: {lead.notes or '—'}",
        title="Lead Details"
    ))

    # Business info
    if lead.business:
        b = lead.business
        console.print(Panel.fit(
            f"[bold]{b.display_name}[/bold]\n"
            f"Legal: {b.legal_name or '—'}\n"
            f"CNPJ: {b.cnpj or '—'}\n"
            f"CNAE: {b.cnae_primary} - {b.cnae_description or '—'}\n"
            f"Vertical: {b.vertical or '—'}\n"
            f"Address: {b.full_address}\n"
            f"Phone: {b.phone_primary or '—'}\n"
            f"WhatsApp: {b.phone_whatsapp or '—'}\n"
            f"Email: {b.email_primary or '—'}\n"
            f"Website: {b.website or '—'}\n"
            f"Google Rating: {b.google_rating or '—'} ({b.google_reviews_count or 0} reviews)\n"
            f"Quality Score: {b.data_quality_score}/100",
            title="Business"
        ))

    # Decision makers
    if lead.decision_makers:
        table = Table(title="Decision Makers")
        table.add_column("Name", style="green")
        table.add_column("Role", style="blue")
        table.add_column("Seniority", style="yellow")
        table.add_column("Email", style="cyan")
        table.add_column("Phone", style="white")
        table.add_column("LinkedIn", style="blue")
        table.add_column("Priority", style="magenta")
        table.add_column("Primary", style="red")

        for dm in lead.decision_makers:
            table.add_row(
                dm.display_name,
                dm.role_display,
                dm.seniority.value,
                dm.best_email or "—",
                dm.best_phone or "—",
                "✓" if dm.linkedin_verified else "✗",
                str(dm.priority_score),
                "★" if dm.is_primary else "",
            )
        console.print(table)

    # Call logs
    if lead.call_logs:
        table = Table(title="Call History")
        table.add_column("Date", style="dim")
        table.add_column("Outcome", style="magenta")
        table.add_column("Duration", style="yellow")
        table.add_column("Contact", style="green")
        table.add_column("Notes", style="white")

        for cl in lead.call_logs[:10]:
            table.add_row(
                cl.started_at.strftime("%d/%m %H:%M"),
                cl.outcome.value,
                cl.duration_formatted,
                cl.decision_maker.display_name if cl.decision_maker else "Business",
                (cl.notes[:50] + "...") if cl.notes and len(cl.notes) > 50 else (cl.notes or "—"),
            )
        console.print(table)


@lead_app.command("call")
def call_lead(
    lead_id: int,
    outcome: Optional[str] = typer.Option(None, "--outcome", "-o", help="Call outcome"),
    notes: Optional[str] = typer.Option(None, "--notes", "-n", help="Call notes"),
    duration: int = typer.Option(0, "--duration", "-d", help="Call duration in seconds"),
    follow_up: Optional[str] = typer.Option(None, "--follow-up", help="Follow-up date (YYYY-MM-DD HH:MM)"),
    meeting: bool = typer.Option(False, "--meeting", help="Mark as meeting scheduled"),
):
    """Log a call for a lead."""
    db = get_db_direct()
    lead = db.query(Lead).filter(Lead.id == lead_id).first()

    if not lead:
        console.print(f"[red]Lead {lead_id} not found[/red]")
        return

    dm = lead.primary_decision_maker
    phone = dm.best_phone if dm else lead.business.phone_primary if lead.business else None

    if not phone:
        console.print("[red]No phone number available[/red]")
        return

    dialer = ManualDialer(db)
    session = dialer.prepare_call(lead, dm)

    # Show script
    script = dialer.get_call_script(lead, dm)
    console.print(Panel(script, title="[bold]Call Script[/bold]", border_style="cyan"))

    # If outcome provided, complete call
    if outcome:
        try:
            call_outcome = CallOutcome(outcome)
        except ValueError:
            console.print(f"[red]Invalid outcome. Valid: {[o.value for o in CallOutcome]}[/red]")
            return

        follow_up_dt = None
        if follow_up:
            try:
                follow_up_dt = datetime.strptime(follow_up, "%Y-%m-%d %H:%M")
            except ValueError:
                console.print("[red]Invalid date format. Use YYYY-MM-DD HH:MM[/red]")
                return

        dialer.complete_call(
            session.call_log.id,
            call_outcome,
            duration_seconds=duration,
            talk_time_seconds=duration,
            notes=notes,
            follow_up_required=bool(follow_up_dt or meeting),
            follow_up_date=follow_up_dt,
            follow_up_type="meeting" if meeting else "call",
            meeting_scheduled=meeting,
        )
        db.commit()
        console.print(f"[green]✓ Call logged: {call_outcome.value}[/green]")
    else:
        # Interactive mode
        console.print("\n[bold]Call in progress...[/bold]")
        console.print(f"Dialing: [cyan]{phone}[/cyan]")
        console.print(f"Contact: [green]{dm.display_name if dm else 'Business'}[/green]")

        outcome_input = Prompt.ask(
            "Outcome",
            choices=[o.value for o in CallOutcome],
            default="answered"
        )
        notes_input = Prompt.ask("Notes (optional)", default="")
        duration_input = typer.prompt("Duration (seconds)", type=int, default=0)

        call_outcome = CallOutcome(outcome_input)
        dialer.complete_call(
            session.call_log.id,
            call_outcome,
            duration_seconds=duration_input,
            talk_time_seconds=duration_input,
            notes=notes_input,
        )
        db.commit()
        console.print(f"[green]✓ Call logged: {call_outcome.value}[/green]")


@lead_app.command("status")
def change_status(
    lead_id: int,
    new_status: str = typer.Argument(..., help="New status"),
):
    """Change lead status."""
    db = get_db_direct()
    lead = db.query(Lead).filter(Lead.id == lead_id).first()

    if not lead:
        console.print(f"[red]Lead {lead_id} not found[/red]")
        return

    try:
        status = LeadStatus(new_status)
    except ValueError:
        console.print(f"[red]Invalid status. Valid: {[s.value for s in LeadStatus]}[/red]")
        return

    pipeline = PipelineManager(db)
    try:
        pipeline.transition(lead, status)
        db.commit()
        console.print(f"[green]✓ Status changed: {lead.previous_status.value} → {status.value}[/green]")
    except ValueError as e:
        console.print(f"[red]{e}[/red]")


@lead_app.command("export")
def export_leads(
    format: str = typer.Option("csv", "--format", "-f", help="Export format: csv, xlsx, json"),
    status: Optional[str] = typer.Option(None, "--status", "-s", help="Filter by status"),
    campaign_id: Optional[int] = typer.Option(None, "--campaign", "-c"),
    output: str = typer.Option("leads_export", "--output", "-o", help="Output filename (without extension)"),
):
    """Export leads for dialer import."""
    import pandas as pd

    db = get_db_direct()
    query = db.query(Lead)

    if status:
        query = query.filter(Lead.status == LeadStatus(status))
    if campaign_id:
        query = query.filter(Lead.campaign_id == campaign_id)

    leads = query.all()

    if not leads:
        console.print("[yellow]No leads to export[/yellow]")
        return

    # Build export data
    rows = []
    for lead in leads:
        dm = lead.primary_decision_maker
        row = {
            "lead_id": lead.id,
            "status": lead.status.value,
            "source": lead.source.value,
            "company_name": lead.business.display_name if lead.business else "",
            "company_cnpj": lead.business.cnpj if lead.business else "",
            "company_vertical": lead.business.vertical if lead.business else "",
            "company_city": lead.business.address_city if lead.business else "",
            "company_state": lead.business.address_state if lead.business else "",
            "contact_name": dm.display_name if dm else "",
            "contact_role": dm.role_display if dm else "",
            "contact_email": dm.best_email if dm else "",
            "contact_phone": dm.best_phone if dm else (lead.business.phone_primary if lead.business else ""),
            "contact_whatsapp": lead.business.phone_whatsapp if lead.business else "",
            "contact_linkedin": dm.linkedin_url if dm else "",
            "call_attempts": lead.call_attempts,
            "last_call_outcome": lead.last_call_outcome,
            "score": lead.score,
        }
        rows.append(row)

    df = pd.DataFrame(rows)

    if format == "csv":
        filepath = f"{output}.csv"
        df.to_csv(filepath, index=False, sep=";", encoding="utf-8-sig")
    elif format == "xlsx":
        filepath = f"{output}.xlsx"
        df.to_excel(filepath, index=False)
    elif format == "json":
        filepath = f"{output}.json"
        df.to_json(filepath, orient="records", force_ascii=False, indent=2)
    else:
        console.print(f"[red]Invalid format: {format}[/red]")
        return

    console.print(f"[green]✓ Exported {len(rows)} leads to {filepath}[/green]")


# ============================================================
# Campaign Commands
# ============================================================

campaign_app = typer.Typer(name="campaign", help="Manage campaigns")
app.add_typer(campaign_app)


@campaign_app.command("create")
def create_campaign(
    name: str = typer.Argument(..., help="Campaign name"),
    description: Optional[str] = typer.Option(None, "--desc", "-d"),
    verticals: Optional[str] = typer.Option(None, "--verticals", help="Comma-separated verticals"),
    cities: Optional[str] = typer.Option(None, "--cities", help="Comma-separated cities"),
    states: Optional[str] = typer.Option(None, "--states", help="Comma-separated states (UF)"),
):
    """Create a new campaign."""
    db = get_db_direct()

    campaign = Campaign(
        name=name,
        description=description,
        status=CampaignStatus.DRAFT,
        target_verticals=verticals.split(",") if verticals else None,
        target_cities=cities.split(",") if cities else None,
        target_states=states.split(",") if states else None,
    )
    db.add(campaign)
    db.commit()

    console.print(f"[green]✓ Campaign created: #{campaign.id} - {campaign.name}[/green]")


@campaign_app.command("list")
def list_campaigns():
    """List all campaigns."""
    db = get_db_direct()
    campaigns = db.query(Campaign).order_by(Campaign.created_at.desc()).all()

    table = Table(title="Campaigns")
    table.add_column("ID", style="cyan")
    table.add_column("Name", style="green")
    table.add_column("Status", style="magenta")
    table.add_column("Leads", style="yellow")
    table.add_column("Called", style="blue")
    table.add_column("Answered", style="green")
    table.add_column("Meetings", style="magenta")
    table.add_column("Won", style="green")
    table.add_column("Created", style="dim")

    for c in campaigns:
        table.add_row(
            str(c.id),
            c.name,
            c.status.value,
            str(c.total_leads),
            str(c.leads_called),
            str(c.leads_answered),
            str(c.meetings_scheduled),
            str(c.closed_won),
            c.created_at.strftime("%d/%m/%Y"),
        )

    console.print(table)


@campaign_app.command("start")
def start_campaign(campaign_id: int):
    """Start a campaign."""
    db = get_db_direct()
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()

    if not campaign:
        console.print(f"[red]Campaign {campaign_id} not found[/red]")
        return

    campaign.status = CampaignStatus.ACTIVE
    campaign.started_at = datetime.utcnow()
    db.commit()
    console.print(f"[green]✓ Campaign started: {campaign.name}[/green]")


@campaign_app.command("stats")
def campaign_stats(campaign_id: int):
    """Show campaign statistics."""
    db = get_db_direct()
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()

    if not campaign:
        console.print(f"[red]Campaign {campaign_id} not found[/red]")
        return

    pipeline = PipelineManager(db)
    stats = pipeline.get_pipeline_stats(campaign_id)

    console.print(Panel.fit(
        f"[bold]{campaign.name}[/bold] (ID: {campaign.id})\n"
        f"Status: [magenta]{campaign.status.value}[/magenta]\n\n"
        f"[bold]Pipeline:[/bold]\n"
        f"  Total Leads: {stats['total']}\n"
        f"  Called: {stats['called']}\n"
        f"  Answered: {stats['by_status'].get('answered', 0)}\n"
        f"  Voicemail: {stats['by_status'].get('voicemail', 0)}\n"
        f"  No Answer: {stats['by_status'].get('no_answer', 0)}\n"
        f"  Invalid: {stats['by_status'].get('invalid_number', 0)}\n"
        f"  DNC: {stats['by_status'].get('dnc', 0)}\n\n"
        f"[bold]Rates:[/bold]\n"
        f"  Answer Rate: {stats['answer_rate']}%\n"
        f"  Meeting Rate: {stats['meeting_rate']}%\n"
        f"  Close Rate: {stats['close_rate']}%\n\n"
        f"[bold]Results:[/bold]\n"
        f"  Meetings: {stats['meetings']}\n"
        f"  Won: {stats['won']}\n"
        f"  Lost: {stats['lost']}",
        title="Campaign Statistics"
    ))


# ============================================================
# Calling Session Command
# ============================================================

@app.command()
def dial(
    campaign_id: Optional[int] = typer.Option(None, "--campaign", "-c", help="Campaign to dial"),
    list_id: Optional[int] = typer.Option(None, "--list", "-l", help="List to dial"),
    auto: bool = typer.Option(False, "--auto", "-a", help="Auto-dial next after each call"),
):
    """Start an interactive cold calling session."""
    db = get_db_direct()

    # Get leads to call
    pipeline = PipelineManager(db)
    if campaign_id:
        leads = pipeline.get_leads_to_call(campaign_id, limit=100)
    elif list_id:
        leads = db.query(Lead).filter(Lead.list_id == list_id, Lead.is_active == True).all()
    else:
        leads = pipeline.get_leads_to_call(limit=100)

    if not leads:
        console.print("[yellow]No leads ready to call[/yellow]")
        return

    dialer = ManualDialer(db)

    console.print(Panel.fit(
        f"[bold]Cold Calling Session[/bold]\n"
        f"Leads loaded: {len(leads)}\n"
        f"Mode: {'Auto-dial' if auto else 'Manual'}\n\n"
        f"Commands: [cyan]n[/cyan]=next, [cyan]s[/cyan]=skip, [cyan]q[/cyan]=quit",
        title="📞 Dialer"
    ))

    for i, lead in enumerate(leads):
        console.print(f"\n[bold]Lead {i+1}/{len(leads)}[/bold] (ID: {lead.id})")

        # Show lead info
        dm = lead.primary_decision_maker
        console.print(f"Company: [green]{lead.business.display_name if lead.business else 'N/A'}[/green]")
        console.print(f"Contact: [yellow]{dm.display_name if dm else 'N/A'}[/yellow] ({dm.role_display if dm else 'N/A'})")
        console.print(f"Phone: [cyan]{dm.best_phone if dm else lead.business.phone_primary if lead.business else 'N/A'}[/cyan]")
        console.print(f"Attempts: [red]{lead.call_attempts}/{lead.max_attempts}[/red]")

        # Show script
        script = dialer.get_call_script(lead, dm)
        console.print(Panel(script, title="Script", border_style="dim"))

        if auto:
            # Auto-dial with Twilio
            console.print("[yellow]Auto-dial not fully implemented. Use manual mode.[/yellow]")
            action = Prompt.ask("Action", choices=["call", "skip", "quit"], default="call")
        else:
            action = Prompt.ask("Action", choices=["call", "skip", "quit"], default="call")

        if action == "quit":
            break
        elif action == "skip":
            continue
        elif action == "call":
            session = dialer.prepare_call(lead, dm)
            console.print(f"\n[bold green]📞 Calling {session.phone_number}...[/bold green]")
            console.print("Press Enter when call ends...")

            input()  # Wait for call to end

            outcome = Prompt.ask(
                "Outcome",
                choices=[o.value for o in CallOutcome],
                default="answered"
            )
            notes = Prompt.ask("Notes", default="")
            duration = typer.prompt("Duration (seconds)", type=int, default=0)

            call_outcome = CallOutcome(outcome)
            dialer.complete_call(
                session.call_log.id,
                call_outcome,
                duration_seconds=duration,
                talk_time_seconds=duration,
                notes=notes,
            )
            db.commit()
            console.print(f"[green]✓ Logged: {call_outcome.value}[/green]")

    console.print("\n[bold]Session complete![/bold]")


# ============================================================
# Enrichment Commands
# ============================================================

enrich_app = typer.Typer(name="enrich", help="Enrich leads with additional data")
app.add_typer(enrich_app)


@enrich_app.command("email")
def enrich_emails(
    lead_id: Optional[int] = typer.Option(None, "--lead", help="Specific lead ID"),
    campaign_id: Optional[int] = typer.Option(None, "--campaign", "-c"),
    provider: str = typer.Option("apollo", "--provider", "-p", help="apollo, hunter"),
):
    """Find email addresses for decision makers."""
    console.print("[yellow]Email enrichment - requires Apollo/Hunter API keys[/yellow]")
    # TODO: Implement email enrichment


@enrich_app.command("linkedin")
def enrich_linkedin(
    lead_id: Optional[int] = typer.Option(None, "--lead"),
    campaign_id: Optional[int] = typer.Option(None, "--campaign", "-c"),
):
    """Find LinkedIn profiles for decision makers."""
    console.print("[yellow]LinkedIn enrichment - requires RapidAPI or Selenium[/yellow]")
    # TODO: Implement LinkedIn enrichment


# ============================================================
# DNC Management
# ============================================================

dnc_app = typer.Typer(name="dnc", help="Manage Do Not Call list")
app.add_typer(dnc_app)


@dnc_app.command("add")
def dnc_add(
    phone: Optional[str] = typer.Option(None, "--phone"),
    email: Optional[str] = typer.Option(None, "--email"),
    cnpj: Optional[str] = typer.Option(None, "--cnpj"),
    reason: str = typer.Option("Manual add", "--reason"),
    campaign_id: Optional[int] = typer.Option(None, "--campaign"),
):
    """Add contact to DNC list."""
    if not phone and not email and not cnpj:
        console.print("[red]Provide at least one: --phone, --email, or --cnpj[/red]")
        return

    db = get_db_direct()

    dnc = DNCList(
        phone=phone,
        phone_raw=DNCList.normalize_phone(phone) if phone else None,
        email=email.lower() if email else None,
        cnpj=cnpj,
        reason=reason,
        source=DNCSource.MANUAL,
        applies_to_all_campaigns=campaign_id is None,
        campaign_ids=[campaign_id] if campaign_id else None,
        added_by="cli",
    )
    db.add(dnc)
    db.commit()

    console.print(f"[green]✓ Added to DNC list[/green]")


@dnc_app.command("check")
def dnc_check(
    phone: Optional[str] = typer.Option(None, "--phone"),
    email: Optional[str] = typer.Option(None, "--email"),
    cnpj: Optional[str] = typer.Option(None, "--cnpj"),
):
    """Check if contact is in DNC list."""
    db = get_db_direct()

    is_dnc = DNCList.check_dnc(db, phone=phone, email=email, cnpj=cnpj)

    if is_dnc:
        console.print("[red]🚫 CONTACT IS IN DNC LIST[/red]")
    else:
        console.print("[green]✅ Contact not in DNC list[/green]")


# ============================================================
# Main
# ============================================================

if __name__ == "__main__":
    # Initialize DB on startup
    init_db()
    app()