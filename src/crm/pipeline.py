from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass

from src.models.lead import Lead, LeadStatus
from src.models.call_log import CallLog, CallOutcome
from src.models.decision_maker import DecisionMaker
from src.config import settings


class PipelineAction(str, Enum):
    """Actions that can be taken on a lead."""
    CALL = "call"
    SEND_EMAIL = "send_email"
    SEND_WHATSAPP = "send_whatsapp"
    SCHEDULE_MEETING = "schedule_meeting"
    ADD_TO_DNC = "add_to_dnc"
    ARCHIVE = "archive"
    REASSIGN = "reassign"
    CHANGE_STATUS = "change_status"
    ADD_NOTE = "add_note"
    SET_FOLLOW_UP = "set_follow_up"


@dataclass
class PipelineTransition:
    """Represents a valid status transition."""
    from_status: LeadStatus
    to_status: LeadStatus
    trigger: str  # What causes this transition
    auto: bool = False  # Happens automatically


# Define valid pipeline transitions
VALID_TRANSITIONS = {
    LeadStatus.NEW: [
        PipelineTransition(LeadStatus.NEW, LeadStatus.ENRICHING, "enrichment_started", auto=True),
        PipelineTransition(LeadStatus.NEW, LeadStatus.CALLING, "call_started"),
        PipelineTransition(LeadStatus.NEW, LeadStatus.DNC, "dnc_added"),
        PipelineTransition(LeadStatus.NEW, LeadStatus.ARCHIVED, "archived"),
    ],
    LeadStatus.ENRICHING: [
        PipelineTransition(LeadStatus.ENRICHING, LeadStatus.ENRICHED, "enrichment_completed", auto=True),
        PipelineTransition(LeadStatus.ENRICHING, LeadStatus.NEW, "enrichment_failed"),
    ],
    LeadStatus.ENRICHED: [
        PipelineTransition(LeadStatus.ENRICHED, LeadStatus.CALLING, "call_started"),
        PipelineTransition(LeadStatus.ENRICHED, LeadStatus.DNC, "dnc_added"),
    ],
    LeadStatus.CALLING: [
        PipelineTransition(LeadStatus.CALLING, LeadStatus.ANSWERED, "call_answered", auto=True),
        PipelineTransition(LeadStatus.CALLING, LeadStatus.VOICEMAIL, "call_voicemail", auto=True),
        PipelineTransition(LeadStatus.CALLING, LeadStatus.NO_ANSWER, "call_no_answer", auto=True),
        PipelineTransition(LeadStatus.CALLING, LeadStatus.BUSY, "call_busy", auto=True),
        PipelineTransition(LeadStatus.CALLING, LeadStatus.INVALID_NUMBER, "call_invalid", auto=True),
        PipelineTransition(LeadStatus.CALLING, LeadStatus.DNC, "call_dnc", auto=True),
        PipelineTransition(LeadStatus.CALLING, LeadStatus.GATEKEEPER, "call_gatekeeper", auto=True),
    ],
    LeadStatus.ANSWERED: [
        PipelineTransition(LeadStatus.ANSWERED, LeadStatus.INTERESTED, "expressed_interest"),
        PipelineTransition(LeadStatus.ANSWERED, LeadStatus.NOT_INTERESTED, "not_interested"),
        PipelineTransition(LeadStatus.ANSWERED, LeadStatus.MEETING_SCHEDULED, "meeting_scheduled"),
        PipelineTransition(LeadStatus.ANSWERED, LeadStatus.CALLBACK_SCHEDULED, "callback_scheduled"),
        PipelineTransition(LeadStatus.ANSWERED, LeadStatus.SENT_TO_EMAIL, "sent_to_email"),
        PipelineTransition(LeadStatus.ANSWERED, LeadStatus.SENT_TO_WHATSAPP, "sent_to_whatsapp"),
        PipelineTransition(LeadStatus.ANSWERED, LeadStatus.DNC, "dnc_requested"),
        PipelineTransition(LeadStatus.ANSWERED, LeadStatus.CLOSED_LOST, "closed_lost"),
    ],
    LeadStatus.VOICEMAIL: [
        PipelineTransition(LeadStatus.VOICEMAIL, LeadStatus.CALLING, "retry_call"),
        PipelineTransition(LeadStatus.VOICEMAIL, LeadStatus.NEW, "reset_for_retry", auto=True),
    ],
    LeadStatus.NO_ANSWER: [
        PipelineTransition(LeadStatus.NO_ANSWER, LeadStatus.CALLING, "retry_call"),
        PipelineTransition(LeadStatus.NO_ANSWER, LeadStatus.NEW, "reset_for_retry", auto=True),
    ],
    LeadStatus.BUSY: [
        PipelineTransition(LeadStatus.BUSY, LeadStatus.CALLING, "retry_call"),
        PipelineTransition(LeadStatus.BUSY, LeadStatus.NEW, "reset_for_retry", auto=True),
    ],
    LeadStatus.INVALID_NUMBER: [
        PipelineTransition(LeadStatus.INVALID_NUMBER, LeadStatus.ARCHIVED, "archive_invalid"),
        PipelineTransition(LeadStatus.INVALID_NUMBER, LeadStatus.NEW, "number_corrected"),
    ],
    LeadStatus.INTERESTED: [
        PipelineTransition(LeadStatus.INTERESTED, LeadStatus.MEETING_SCHEDULED, "meeting_scheduled"),
        PipelineTransition(LeadStatus.INTERESTED, LeadStatus.CALLBACK_SCHEDULED, "callback_scheduled"),
        PipelineTransition(LeadStatus.INTERESTED, LeadStatus.NOT_INTERESTED, "lost_interest"),
        PipelineTransition(LeadStatus.INTERESTED, LeadStatus.CLOSED_LOST, "closed_lost"),
    ],
    LeadStatus.NOT_INTERESTED: [
        PipelineTransition(LeadStatus.NOT_INTERESTED, LeadStatus.CLOSED_LOST, "closed_lost"),
        PipelineTransition(LeadStatus.NOT_INTERESTED, LeadStatus.DNC, "dnc_requested"),
        PipelineTransition(LeadStatus.NOT_INTERESTED, LeadStatus.ARCHIVED, "archived"),
    ],
    LeadStatus.MEETING_SCHEDULED: [
        PipelineTransition(LeadStatus.MEETING_SCHEDULED, LeadStatus.MEETING_COMPLETED, "meeting_completed"),
        PipelineTransition(LeadStatus.MEETING_SCHEDULED, LeadStatus.INTERESTED, "meeting_cancelled"),
        PipelineTransition(LeadStatus.MEETING_SCHEDULED, LeadStatus.CLOSED_LOST, "meeting_no_show"),
    ],
    LeadStatus.MEETING_COMPLETED: [
        PipelineTransition(LeadStatus.MEETING_COMPLETED, LeadStatus.CLOSED_WON, "closed_won"),
        PipelineTransition(LeadStatus.MEETING_COMPLETED, LeadStatus.CLOSED_LOST, "closed_lost"),
        PipelineTransition(LeadStatus.MEETING_COMPLETED, LeadStatus.INTERESTED, "needs_follow_up"),
    ],
    LeadStatus.CALLBACK_SCHEDULED: [
        PipelineTransition(LeadStatus.CALLBACK_SCHEDULED, LeadStatus.CALLING, "callback_time"),
        PipelineTransition(LeadStatus.CALLBACK_SCHEDULED, LeadStatus.NEW, "callback_missed"),
    ],
    LeadStatus.SENT_TO_EMAIL: [
        PipelineTransition(LeadStatus.SENT_TO_EMAIL, LeadStatus.INTERESTED, "email_replied"),
        PipelineTransition(LeadStatus.SENT_TO_EMAIL, LeadStatus.CALLBACK_SCHEDULED, "callback_from_email"),
        PipelineTransition(LeadStatus.SENT_TO_EMAIL, LeadStatus.CLOSED_LOST, "no_response"),
    ],
    LeadStatus.SENT_TO_WHATSAPP: [
        PipelineTransition(LeadStatus.SENT_TO_WHATSAPP, LeadStatus.INTERESTED, "whatsapp_replied"),
        PipelineTransition(LeadStatus.SENT_TO_WHATSAPP, LeadStatus.CALLBACK_SCHEDULED, "callback_from_whatsapp"),
        PipelineTransition(LeadStatus.SENT_TO_WHATSAPP, LeadStatus.CLOSED_LOST, "no_response"),
    ],
    LeadStatus.DNC: [
        PipelineTransition(LeadStatus.DNC, LeadStatus.ARCHIVED, "archive_dnc"),
    ],
    LeadStatus.CLOSED_WON: [
        PipelineTransition(LeadStatus.CLOSED_WON, LeadStatus.ARCHIVED, "archive_won"),
    ],
    LeadStatus.CLOSED_LOST: [
        PipelineTransition(LeadStatus.CLOSED_LOST, LeadStatus.ARCHIVED, "archive_lost"),
    ],
}


class PipelineManager:
    """Manages lead pipeline transitions and business logic."""

    def __init__(self, db):
        self.db = db

    def get_valid_transitions(self, current_status: LeadStatus) -> List[PipelineTransition]:
        """Get valid next statuses for current status."""
        return VALID_TRANSITIONS.get(current_status, [])

    def can_transition(self, current_status: LeadStatus, new_status: LeadStatus) -> bool:
        """Check if transition is valid."""
        transitions = self.get_valid_transitions(current_status)
        return any(t.to_status == new_status for t in transitions)

    def transition(self, lead: Lead, new_status: LeadStatus, trigger: str = None, db=None) -> bool:
        """Transition lead to new status if valid."""
        if not self.can_transition(lead.status, new_status):
            raise ValueError(f"Invalid transition: {lead.status.value} -> {new_status.value}")

        lead.previous_status = lead.status
        lead.status = new_status
        lead.status_changed_at = datetime.utcnow()

        # Auto-set follow-up based on new status
        self._set_auto_followup(lead, new_status)

        if db:
            db.add(lead)
        return True

    def _set_auto_followup(self, lead: Lead, status: LeadStatus):
        """Automatically set follow-up based on status."""
        if status == LeadStatus.VOICEMAIL:
            lead.next_follow_up_at = datetime.utcnow() + timedelta(days=settings.voicemail_follow_up_days)
        elif status == LeadStatus.NO_ANSWER:
            lead.next_follow_up_at = datetime.utcnow() + timedelta(days=settings.follow_up_days)
        elif status == LeadStatus.BUSY:
            lead.next_follow_up_at = datetime.utcnow() + timedelta(hours=4)
        elif status == LeadStatus.CALLBACK_SCHEDULED:
            # Follow-up should be set manually to callback time
            pass
        elif status == LeadStatus.INTERESTED:
            lead.next_follow_up_at = datetime.utcnow() + timedelta(days=1)
        elif status == LeadStatus.MEETING_SCHEDULED:
            lead.next_follow_up_at = datetime.utcnow() + timedelta(days=1)  # Pre-meeting reminder

    def process_call_outcome(self, lead: Lead, call_log: CallLog) -> LeadStatus:
        """Determine new lead status based on call outcome."""
        outcome_to_status = {
            CallOutcome.ANSWERED: LeadStatus.ANSWERED,
            CallOutcome.VOICEMAIL: LeadStatus.VOICEMAIL,
            CallOutcome.NO_ANSWER: LeadStatus.NO_ANSWER,
            CallOutcome.BUSY: LeadStatus.BUSY,
            CallOutcome.INVALID_NUMBER: LeadStatus.INVALID_NUMBER,
            CallOutcome.DNC: LeadStatus.DNC,
            CallOutcome.GATEKEEPER: LeadStatus.GATEKEEPER if hasattr(LeadStatus, 'GATEKEEPER') else LeadStatus.NO_ANSWER,
            CallOutcome.WRONG_NUMBER: LeadStatus.INVALID_NUMBER,
            CallOutcome.FAX_MODEM: LeadStatus.INVALID_NUMBER,
            CallOutcome.DISCONNECTED: LeadStatus.INVALID_NUMBER,
            CallOutcome.CALLBACK_SCHEDULED: LeadStatus.CALLBACK_SCHEDULED,
            CallOutcome.MEETING_SCHEDULED: LeadStatus.MEETING_SCHEDULED,
            CallOutcome.SENT_TO_EMAIL: LeadStatus.SENT_TO_EMAIL,
            CallOutcome.SENT_TO_WHATSAPP: LeadStatus.SENT_TO_WHATSAPP,
        }

        new_status = outcome_to_status.get(call_log.outcome)
        if new_status and self.can_transition(lead.status, new_status):
            self.transition(lead, new_status, trigger=f"call_outcome_{call_log.outcome.value}")
            return new_status

        return lead.status

    def get_next_action(self, lead: Lead) -> Dict[str, Any]:
        """Get recommended next action for a lead."""
        actions = {
            LeadStatus.NEW: {"action": "enrich_or_call", "priority": "high"},
            LeadStatus.ENRICHING: {"action": "wait_enrichment", "priority": "low"},
            LeadStatus.ENRICHED: {"action": "call", "priority": "high"},
            LeadStatus.CALLING: {"action": "wait_call_result", "priority": "high"},
            LeadStatus.ANSWERED: {"action": "qualify_and_next_step", "priority": "high"},
            LeadStatus.VOICEMAIL: {"action": "leave_voicemail_callback", "priority": "medium", "follow_up_days": settings.voicemail_follow_up_days},
            LeadStatus.NO_ANSWER: {"action": "retry_call", "priority": "medium", "follow_up_days": settings.follow_up_days},
            LeadStatus.BUSY: {"action": "retry_call", "priority": "medium", "follow_up_hours": 4},
            LeadStatus.INVALID_NUMBER: {"action": "find_correct_number_or_archive", "priority": "low"},
            LeadStatus.DNC: {"action": "archive", "priority": "none"},
            LeadStatus.INTERESTED: {"action": "schedule_meeting_or_send_material", "priority": "high"},
            LeadStatus.NOT_INTERESTED: {"action": "archive_or_dnc", "priority": "low"},
            LeadStatus.MEETING_SCHEDULED: {"action": "prepare_meeting", "priority": "high"},
            LeadStatus.MEETING_COMPLETED: {"action": "close_deal_or_follow_up", "priority": "high"},
            LeadStatus.CALLBACK_SCHEDULED: {"action": "wait_callback_time", "priority": "high"},
            LeadStatus.SENT_TO_EMAIL: {"action": "track_email_engagement", "priority": "medium"},
            LeadStatus.SENT_TO_WHATSAPP: {"action": "track_whatsapp_reply", "priority": "medium"},
            LeadStatus.CLOSED_WON: {"action": "onboard_customer", "priority": "high"},
            LeadStatus.CLOSED_LOST: {"action": "archive", "priority": "none"},
            LeadStatus.ARCHIVED: {"action": "none", "priority": "none"},
        }
        return actions.get(lead.status, {"action": "review", "priority": "medium"})

    def get_leads_to_call(self, campaign_id: int = None, limit: int = 50) -> List[Lead]:
        """Get leads ready for calling, prioritized."""
        from sqlalchemy import or_, and_

        query = self.db.query(Lead).filter(
            Lead.is_active == True,
            Lead.call_attempts < Lead.max_attempts,
            Lead.status.in_([
                LeadStatus.NEW,
                LeadStatus.ENRICHED,
                LeadStatus.VOICEMAIL,
                LeadStatus.NO_ANSWER,
                LeadStatus.BUSY,
                LeadStatus.CALLBACK_SCHEDULED,
            ])
        )

        if campaign_id:
            query = query.filter(Lead.campaign_id == campaign_id)

        # Exclude DNC
        from src.models.dnc import DNCList
        dnc_subquery = self.db.query(DNCList.phone_raw).filter(DNCList.is_active == True).subquery()
        query = query.join(Lead.business).filter(
            or_(
                Business.phone_primary.is_(None),
                ~Business.phone_primary.op("REGEXP")(f"^.*({dnc_subquery}).*$")  # Simplified
            )
        )

        # Order by priority: callback scheduled first, then by next_follow_up_at, then by score
        query = query.order_by(
            Lead.status == LeadStatus.CALLBACK_SCHEDULED,  # True first
            Lead.next_follow_up_at.asc().nullslast(),
            Lead.score.desc(),
            Lead.created_at.asc()
        )

        return query.limit(limit).all()

    def get_pipeline_stats(self, campaign_id: int = None) -> Dict[str, Any]:
        """Get pipeline statistics."""
        from sqlalchemy import func

        query = self.db.query(Lead.status, func.count(Lead.id))
        if campaign_id:
            query = query.filter(Lead.campaign_id == campaign_id)
        query = query.group_by(Lead.status)

        stats = dict(query.all())

        # Calculate rates
        total = sum(stats.values())
        called = stats.get(LeadStatus.ANSWERED, 0) + stats.get(LeadStatus.VOICEMAIL, 0) + \
                 stats.get(LeadStatus.NO_ANSWER, 0) + stats.get(LeadStatus.BUSY, 0) + \
                 stats.get(LeadStatus.INVALID_NUMBER, 0) + stats.get(LeadStatus.DNC, 0)

        answered = stats.get(LeadStatus.ANSWERED, 0)
        meetings = stats.get(LeadStatus.MEETING_SCHEDULED, 0) + stats.get(LeadStatus.MEETING_COMPLETED, 0)
        won = stats.get(LeadStatus.CLOSED_WON, 0)
        lost = stats.get(LeadStatus.CLOSED_LOST, 0)

        return {
            "by_status": {k.value: v for k, v in stats.items()},
            "total": total,
            "called": called,
            "answer_rate": round((answered / called * 100), 2) if called > 0 else 0,
            "meetings": meetings,
            "meeting_rate": round((meetings / answered * 100), 2) if answered > 0 else 0,
            "won": won,
            "lost": lost,
            "close_rate": round((won / (won + lost) * 100), 2) if (won + lost) > 0 else 0,
        }