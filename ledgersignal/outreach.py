"""Outreach planning, consent enforcement, simulated delivery and audit records."""
import json
import logging
from dataclasses import dataclass
from datetime import date
from typing import Protocol
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .campaigns import CAMPAIGNS, Eligibility, eligible_members
from .models import CampaignRun, Outreach, utcnow

logger = logging.getLogger("ledgersignal.outreach")
CHANNELS = ("email", "sms", "call")

@dataclass(frozen=True)
class Plan:
    channel: str
    message: str
    suppression: str = ""

@dataclass(frozen=True)
class DeliveryResult:
    status: str
    detail: str

class DeliveryProvider(Protocol):
    def deliver(self, plan: Plan) -> DeliveryResult: ...

class SimulatedProvider:
    """No network calls, even when an address is configured."""
    def deliver(self, plan: Plan) -> DeliveryResult:
        if plan.channel == "call":
            return DeliveryResult("pending", "Employee call queue; no call placed")
        return DeliveryResult("completed", "Simulated only; no message transmitted")

def plan_for(candidate: Eligibility, key: str, requested: str = "auto") -> Plan:
    m=candidate.member
    campaign=CAMPAIGNS[key]
    if campaign.promotional and not m.marketing_allowed:
        return Plan("none", "", "Member opted out of promotional outreach")
    allowed={"email":m.email_allowed and bool(m.email),
             "sms":m.sms_allowed and bool(m.phone),
             "call":m.call_allowed and bool(m.phone)}
    if requested not in ("auto", *CHANNELS):
        raise ValueError("Unsupported outreach channel")
    channel=next((c for c in CHANNELS if allowed[c]), None) if requested=="auto" else (
        requested if allowed[requested] else None)
    if channel is None:
        return Plan("none", "", "No permitted requested communication channel")
    if channel=="email":
        text=(f"Subject: {campaign.name}\n\nHello {m.first_name},\n\n"
              f"We are reaching out to help you {campaign.purpose}. "
              "Please contact your fictional credit union through its official channels. "
              "This is a synthetic demonstration; no action is required.\n\nLedgerSignal demo")
    elif channel=="sms":
        text=(f"Hi {m.first_name}, we'd like to help you {campaign.purpose}. "
              "Demo only; no action required.")
    else:
        text=(f"Call script for {m.first_name}: verify identity via approved procedures before discussing accounts. "
              f"Explain that we would like to help them {campaign.purpose}. Record the outcome. Demo only.")
    return Plan(channel, text)

def execute_campaign(session, key: str, as_of: date, occurrence: str, channel="auto",
                     provider: DeliveryProvider | None = None) -> CampaignRun:
    if key not in CAMPAIGNS or channel not in ("auto", *CHANNELS) or not occurrence.strip() or len(occurrence)>80:
        raise ValueError("Invalid campaign, occurrence, or channel")
    provider=provider or SimulatedProvider()
    run=CampaignRun(campaign=key, occurrence=occurrence, as_of=as_of, channel=channel)
    session.add(run)
    session.flush()
    candidates=eligible_members(session,key,as_of)
    run.eligible=len(candidates)
    counts={"pending":0, "completed":0, "suppressed":0, "failed":0, "duplicates":0}
    for candidate in candidates:
        m=candidate.member
        query=select(Outreach.id).where(Outreach.campaign==key, Outreach.occurrence==occurrence,
                                         Outreach.member_id==m.id)
        if session.scalar(query) is not None:
            counts["duplicates"]+=1
            continue
        plan=plan_for(candidate,key,channel)
        row=Outreach(run_id=run.id, member_id=m.id, campaign=key, occurrence=occurrence,
                     channel=plan.channel,status="suppressed" if plan.suppression else "pending",
                     reason=" | ".join(candidate.reasons),message=plan.message,detail=plan.suppression)
        # Database uniqueness is the final race-safe guard, not just the pre-check.
        try:
            with session.begin_nested():
                session.add(row)
                session.flush()
        except IntegrityError:
            if session.scalar(query) is None:
                raise
            counts["duplicates"]+=1
            continue
        if not plan.suppression:
            try:
                result=provider.deliver(plan)
                if result.status not in {"pending","completed","failed"}:
                    raise ValueError("Invalid provider status")
                row.status,row.detail=result.status,result.detail
            except Exception:
                row.status,row.detail="failed","Simulated provider error"
                logger.exception("provider_failed run_id=%s member_id=%s",run.id,m.id)
        if row.status=="completed":
            row.completed_at=utcnow()
        counts[row.status]+=1
    for name, value in counts.items():
        setattr(run,name,value)
    run.finished_at=utcnow()
    session.commit()
    logger.info(json.dumps({"event":"campaign_executed","run_id":run.id,"campaign":key,
                            "occurrence":occurrence,"eligible":run.eligible,**counts}))
    return run

def complete_call(session, outreach_id: int, outcome: str) -> Outreach:
    # Atomic state transition prevents concurrent employees completing the same call.
    from sqlalchemy import update
    result=session.execute(update(Outreach).where(Outreach.id==outreach_id,
        Outreach.status=="pending",Outreach.channel=="call").values(
        status="completed",detail=f"Simulated call outcome: {outcome}",completed_at=utcnow()))
    if result.rowcount!=1:
        session.rollback()
        raise ValueError("Only pending call records can be completed")
    session.commit()
    return session.get(Outreach,outreach_id)
