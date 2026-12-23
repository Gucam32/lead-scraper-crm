from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from enum import Enum
import logging

from src.models.lead import Lead
from src.models.call_log import CallLog, CallOutcome, CallDirection
from src.models.decision_maker import DecisionMaker
from src.config import settings

logger = logging.getLogger(__name__)


class DialerType(str, Enum):
    MANUAL = "manual"
    PREVIEW = "preview"
    PROGRESSIVE = "progressive"
    PREDICTIVE = "predictive"


@dataclass
class CallSession:
    """Active call session."""
    lead: Lead
    decision_maker: DecisionMaker
    phone_number: str
    call_log: CallLog
    recording_url: Optional[str] = None


class BaseDialer:
    """Base dialer class."""

    def __init__(self, db):
        self.db = db
        self.active_calls: Dict[int, CallSession] = {}

    def get_next_lead(self, campaign_id: int = None) -> Optional[Lead]:
        """Get next lead to call based on dialer strategy."""
        from src.crm.pipeline import PipelineManager
        pipeline = PipelineManager(self.db)
        leads = pipeline.get_leads_to_call(campaign_id, limit=1)
        return leads[0] if leads else None

    def prepare_call(self, lead: Lead, decision_maker: DecisionMaker = None) -> CallSession:
        """Prepare a call session."""
        # Select best decision maker
        if not decision_maker:
            decision_maker = lead.primary_decision_maker
            if not decision_maker and lead.decision_makers:
                decision_maker = max(lead.decision_makers, key=lambda dm: dm.priority_score)

        # Select best phone
        phone = decision_maker.best_phone if decision_maker else lead.business.phone_primary
        if not phone and lead.business.phone_whatsapp:
            phone = lead.business.phone_whatsapp
        if not phone and lead.business.phone_secondary:
            phone = lead.business.phone_secondary

        if not phone:
            raise ValueError("No phone number available for lead")

        # Create call log entry
        call_log = CallLog(
            lead_id=lead.id,
            decision_maker_id=decision_maker.id if decision_maker else None,
            direction=CallDirection.OUTBOUND,
            outcome=CallOutcome.NO_ANSWER,  # Will be updated
            phone_dialed=phone,
            agent_id=1,  # TODO: Get from context
        )
        self.db.add(call_log)
        self.db.flush()

        # Update lead
        lead.call_attempts += 1
        lead.last_contacted_at = call_log.started_at
        self.db.add(lead)

        session = CallSession(
            lead=lead,
            decision_maker=decision_maker,
            phone_number=phone,
            call_log=call_log
        )

        self.active_calls[call_log.id] = session
        return session

    def complete_call(self, call_log_id: int, outcome: CallOutcome, **kwargs) -> CallLog:
        """Complete a call with outcome."""
        session = self.active_calls.pop(call_log_id, None)
        if not session:
            # Find by ID
            call_log = self.db.query(CallLog).filter(CallLog.id == call_log_id).first()
            if not call_log:
                raise ValueError(f"Call log {call_log_id} not found")
        else:
            call_log = session.call_log

        # Update call log
        call_log.outcome = outcome
        call_log.ended_at = kwargs.get("ended_at")
        call_log.duration_seconds = kwargs.get("duration_seconds", 0)
        call_log.talk_time_seconds = kwargs.get("talk_time_seconds", 0)
        call_log.recording_url = kwargs.get("recording_url")
        call_log.notes = kwargs.get("notes")
        call_log.summary = kwargs.get("summary")
        call_log.objection = kwargs.get("objection")
        call_log.next_action = kwargs.get("next_action")
        call_log.follow_up_required = kwargs.get("follow_up_required", False)
        call_log.follow_up_date = kwargs.get("follow_up_date")
        call_log.follow_up_type = kwargs.get("follow_up_type")
        call_log.meeting_scheduled = kwargs.get("meeting_scheduled", False)
        call_log.meeting_date = kwargs.get("meeting_date")
        call_log.meeting_link = kwargs.get("meeting_link")

        self.db.add(call_log)

        # Process pipeline transition
        from src.crm.pipeline import PipelineManager
        pipeline = PipelineManager(self.db)
        pipeline.process_call_outcome(session.lead if session else call_log.lead, call_log)

        return call_log

    def get_call_script(self, lead: Lead, decision_maker: DecisionMaker = None) -> str:
        """Get appropriate script for lead."""
        from src.crm.scripts import ScriptManager
        scripts = ScriptManager(self.db)
        return scripts.get_script_for_lead(lead, decision_maker)


class ManualDialer(BaseDialer):
    """Manual click-to-call dialer."""

    def __init__(self, db):
        super().__init__(db)
        self.type = DialerType.MANUAL

    def make_call(self, lead: Lead, decision_maker: DecisionMaker = None) -> Dict[str, Any]:
        """Initiate a manual call - returns info for click-to-call."""
        session = self.prepare_call(lead, decision_maker)

        # Format phone for dialing (remove +, spaces, etc.)
        dial_number = session.phone_number
        if dial_number.startswith("+"):
            dial_number = dial_number[1:]

        return {
            "call_log_id": session.call_log.id,
            "phone_number": session.phone_number,
            "dial_number": dial_number,
            "lead_name": session.lead.business.display_name if session.lead.business else "Unknown",
            "contact_name": session.decision_maker.display_name if session.decision_maker else "Decision Maker",
            "contact_role": session.decision_maker.role_display if session.decision_maker else "Unknown",
            "script": self.get_call_script(lead, decision_maker),
            "lead_id": lead.id,
            "twilio_enabled": bool(settings.twilio_account_sid),
        }


class TwilioDialer(BaseDialer):
    """Twilio-powered dialer."""

    def __init__(self, db):
        super().__init__(db)
        self.type = DialerType.PREVIEW
        self.client = None
        self._setup_twilio()

    def _setup_twilio(self):
        if settings.twilio_account_sid and settings.twilio_auth_token:
            from twilio.rest import Client
            self.client = Client(settings.twilio_account_sid, settings.twilio_auth_token)

    def make_call(self, lead: Lead, decision_maker: DecisionMaker = None,
                  record: bool = True, callback_url: str = None) -> Dict[str, Any]:
        """Make a call via Twilio."""
        if not self.client:
            raise ValueError("Twilio not configured")

        session = self.prepare_call(lead, decision_maker)

        # Make the call
        call = self.client.calls.create(
            to=session.phone_number,
            from_=settings.twilio_phone_number,
            url=callback_url or "http://your-server.com/twilio/voice",  # TwiML endpoint
            record=record,
            recording_channels="dual" if record else "mono",
            status_callback=callback_url + "/status" if callback_url else None,
            status_callback_event=["initiated", "ringing", "answered", "completed"],
            machine_detection="Enable" if record else "Disable",
        )

        # Update call log with Twilio SID
        session.call_log.twilio_call_sid = call.sid
        self.db.add(session.call_log)

        return {
            "call_log_id": session.call_log.id,
            "twilio_call_sid": call.sid,
            "status": call.status,
            "phone_number": session.phone_number,
            "lead_name": session.lead.business.display_name if session.lead.business else "Unknown",
            "contact_name": session.decision_maker.display_name if session.decision_maker else "Decision Maker",
            "script": self.get_call_script(lead, decision_maker),
        }

    def handle_webhook(self, webhook_data: Dict[str, Any]) -> CallLog:
        """Handle Twilio status callback webhook."""
        call_sid = webhook_data.get("CallSid")
        call_status = webhook_data.get("CallStatus")

        call_log = self.db.query(CallLog).filter(CallLog.twilio_call_sid == call_sid).first()
        if not call_log:
            logger.warning(f"Call log not found for Twilio SID: {call_sid}")
            return None

        # Map Twilio status to our outcome
        status_map = {
            "completed": CallOutcome.ANSWERED,
            "busy": CallOutcome.BUSY,
            "no-answer": CallOutcome.NO_ANSWER,
            "failed": CallOutcome.INVALID_NUMBER,
            "canceled": CallOutcome.NO_ANSWER,
        }

        outcome = status_map.get(call_status, CallOutcome.NO_ANSWER)

        # Get duration
        duration = int(webhook_data.get("CallDuration", 0)) if webhook_data.get("CallDuration") else 0

        return self.complete_call(
            call_log.id,
            outcome,
            duration_seconds=duration,
            talk_time_seconds=duration,  # Approximate
        )


class ProgressiveDialer(BaseDialer):
    """Progressive dialer - dials next number when agent is ready."""

    def __init__(self, db):
        super().__init__(db)
        self.type = DialerType.PROGRESSIVE
        self.agent_status: Dict[int, str] = {}  # agent_id -> status

    def agent_ready(self, agent_id: int) -> Optional[Dict[str, Any]]:
        """Agent signals ready for next call."""
        self.agent_status[agent_id] = "ready"
        lead = self.get_next_lead()
        if lead:
            return self.make_call(lead)
        return None

    def agent_busy(self, agent_id: int):
        """Agent is busy (on call, wrap-up, etc.)."""
        self.agent_status[agent_id] = "busy"


class PredictiveDialer(BaseDialer):
    """Predictive dialer - dials multiple numbers per agent."""

    def __init__(self, db):
        super().__init__(db)
        self.type = DialerType.PREDICTIVE
        self.lines_per_agent = 1.5
        self.max_wait_time = 3  # seconds

    def get_dial_rate(self, available_agents: int) -> int:
        """Calculate how many lines to dial."""
        return int(available_agents * self.lines_per_agent)