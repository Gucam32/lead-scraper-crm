import pytest
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.database import Base
from src.models import (
    Lead, LeadStatus, LeadSource, Business, DecisionMaker,
    DecisionMakerRole, DecisionMakerSeniority, CallLog, CallOutcome,
    Campaign, CampaignStatus, List, ListType, Tag, TagCategory, DNCList, DNCSource
)


@pytest.fixture
def db_session():
    """Create in-memory database for testing."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_lead_creation(db_session):
    """Test creating a lead with business and decision maker."""
    # Create business
    business = Business(
        name="Clínica Exemplo Ltda",
        trade_name="Clínica Exemplo",
        cnpj="12.345.678/0001-90",
        cnpj_raw="12345678000190",
        vertical="saude",
        city="São Paulo",
        state="SP",
        phone_primary="+5511999999999",
        email_primary="contato@clinicaexemplo.com",
    )
    db_session.add(business)
    db_session.flush()

    # Create decision maker
    dm = DecisionMaker(
        lead_id=None,  # Will set after lead
        business_id=business.id,
        first_name="João",
        last_name="Silva",
        full_name="João Silva",
        role=DecisionMakerRole.OWNER,
        seniority=DecisionMakerSeniority.C_LEVEL,
        email="joao@clinicaexemplo.com",
        email_verified=True,
        phone="+5511988888888",
        phone_verified=True,
        is_primary=True,
        source="manual",
        confidence_score=95,
    )
    db_session.add(dm)
    db_session.flush()

    # Create lead
    lead = Lead(
        source=LeadSource.MANUAL,
        source_id="test-001",
        status=LeadStatus.NEW,
        business_id=business.id,
        score=85,
    )
    db_session.add(lead)
    db_session.flush()

    # Link decision maker to lead
    dm.lead_id = lead.id
    db_session.add(dm)
    db_session.commit()

    # Verify
    assert lead.id is not None
    assert lead.business_id == business.id
    assert len(lead.decision_makers) == 1
    assert lead.primary_decision_maker.full_name == "João Silva"
    assert lead.primary_decision_maker.priority_score > 0


def test_lead_status_transitions(db_session):
    """Test valid and invalid status transitions."""
    from src.crm.pipeline import PipelineManager, VALID_TRANSITIONS

    lead = Lead(
        source=LeadSource.MANUAL,
        source_id="test-002",
        status=LeadStatus.NEW,
    )
    db_session.add(lead)
    db_session.commit()

    pipeline = PipelineManager(db_session)

    # Valid transition: NEW -> CALLING
    assert pipeline.can_transition(LeadStatus.NEW, LeadStatus.CALLING)
    pipeline.transition(lead, LeadStatus.CALLING)
    assert lead.status == LeadStatus.CALLING

    # Valid transition: CALLING -> ANSWERED
    assert pipeline.can_transition(LeadStatus.CALLING, LeadStatus.ANSWERED)
    pipeline.transition(lead, LeadStatus.ANSWERED)
    assert lead.status == LeadStatus.ANSWERED

    # Invalid transition: ANSWERED -> NEW (not allowed)
    assert not pipeline.can_transition(LeadStatus.ANSWERED, LeadStatus.NEW)

    # Valid transition: ANSWERED -> MEETING_SCHEDULED
    assert pipeline.can_transition(LeadStatus.ANSWERED, LeadStatus.MEETING_SCHEDULED)
    pipeline.transition(lead, LeadStatus.MEETING_SCHEDULED)
    assert lead.status == LeadStatus.MEETING_SCHEDULED


def test_decision_maker_priority_scoring(db_session):
    """Test decision maker priority scoring."""
    business = Business(name="Test Corp", vertical="tecnologia")
    db_session.add(business)
    db_session.flush()

    # CEO with verified contacts
    ceo = DecisionMaker(
        business_id=business.id,
        first_name="Maria",
        last_name="CEO",
        full_name="Maria CEO",
        role=DecisionMakerRole.CEO,
        seniority=DecisionMakerSeniority.C_LEVEL,
        email="ceo@test.com",
        email_verified=True,
        mobile="+5511999999999",
        mobile_verified=True,
        linkedin_verified=True,
        budget_authority=True,
        is_decision_maker=True,
    )
    db_session.add(ceo)
    db_session.flush()

    # Manager with only email
    manager = DecisionMaker(
        business_id=business.id,
        first_name="João",
        last_name="Manager",
        full_name="João Manager",
        role=DecisionMakerRole.MANAGER,
        seniority=DecisionMakerSeniority.MANAGER,
        email="manager@test.com",
        email_verified=True,
    )
    db_session.add(manager)
    db_session.commit()

    assert ceo.priority_score > manager.priority_score
    assert ceo.priority_score > 100  # High priority
    assert manager.priority_score < 80  # Lower priority


def test_call_log_outcomes(db_session):
    """Test call log creation and outcome processing."""
    from src.crm.pipeline import PipelineManager

    lead = Lead(
        source=LeadSource.MANUAL,
        source_id="test-003",
        status=LeadStatus.NEW,
    )
    db_session.add(lead)
    db_session.commit()

    # Create call log
    call_log = CallLog(
        lead_id=lead.id,
        direction="outbound",
        outcome=CallOutcome.ANSWERED,
        phone_dialed="+5511999999999",
        duration_seconds=120,
        talk_time_seconds=90,
        notes="Lead interested, scheduled meeting",
        follow_up_required=True,
        meeting_scheduled=True,
        meeting_date=datetime(2024, 1, 15, 14, 0),
    )
    db_session.add(call_log)
    db_session.commit()

    # Process outcome
    pipeline = PipelineManager(db_session)
    new_status = pipeline.process_call_outcome(lead, call_log)

    assert new_status == LeadStatus.ANSWERED
    assert lead.status == LeadStatus.ANSWERED
    assert lead.call_attempts == 1


def test_dnc_check(db_session):
    """Test DNC list checking."""
    # Add to DNC
    dnc = DNCList(
        phone="+5511999999999",
        phone_raw="5511999999999",
        source=DNCSource.MANUAL,
        reason="Requested removal",
    )
    db_session.add(dnc)
    db_session.commit()

    # Check
    is_dnc = DNCList.check_dnc(db_session, phone="+55 11 99999-9999")
    assert is_dnc is True

    # Different number
    is_dnc = DNCList.check_dnc(db_session, phone="+5511888888888")
    assert is_dnc is False


def test_business_data_quality(db_session):
    """Test business data quality scoring."""
    # Complete business
    complete = Business(
        name="Complete Corp",
        trade_name="Complete",
        cnpj="12.345.678/0001-90",
        phone_primary="+5511999999999",
        email_primary="contato@complete.com",
        website="https://complete.com",
        address_city="São Paulo",
        address_state="SP",
    )
    db_session.add(complete)
    db_session.flush()

    # Incomplete business
    incomplete = Business(
        name="Incomplete Corp",
    )
    db_session.add(incomplete)
    db_session.commit()

    # Quality score would be calculated in scraper
    # Here we just verify fields
    assert complete.has_valid_contact is True
    assert incomplete.has_valid_contact is False


def test_campaign_stats(db_session):
    """Test campaign statistics calculation."""
    from src.crm.pipeline import PipelineManager

    campaign = Campaign(
        name="Test Campaign",
        status=CampaignStatus.ACTIVE,
    )
    db_session.add(campaign)
    db_session.flush()

    # Create leads in different statuses
    statuses = [
        LeadStatus.NEW,
        LeadStatus.CALLING,
        LeadStatus.ANSWERED,
        LeadStatus.VOICEMAIL,
        LeadStatus.NO_ANSWER,
        LeadStatus.MEETING_SCHEDULED,
        LeadStatus.CLOSED_WON,
        LeadStatus.CLOSED_LOST,
    ]

    for i, status in enumerate(statuses):
        lead = Lead(
            source=LeadSource.MANUAL,
            source_id=f"test-{i}",
            status=status,
            campaign_id=campaign.id,
        )
        db_session.add(lead)

    db_session.commit()

    pipeline = PipelineManager(db_session)
    stats = pipeline.get_pipeline_stats(campaign.id)

    assert stats["total"] == 8
    assert stats["by_status"]["new"] == 1
    assert stats["by_status"]["answered"] == 1
    assert stats["by_status"]["meeting_scheduled"] == 1
    assert stats["by_status"]["closed_won"] == 1
    assert stats["by_status"]["closed_lost"] == 1