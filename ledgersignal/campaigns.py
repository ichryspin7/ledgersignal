"""Pure campaign evaluation. Illustrative thresholds, never actual Canvas policy."""
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from .models import Member

class Rules(BaseModel):
    closure_after_days: int = Field(30, gt=0)
    closure_warning_days: int = Field(7, gt=0)
    high_yield_min_debits: int = Field(12, ge=0)
    high_yield_requires_direct_deposit: bool = True
    dormant_after_days: int = Field(180, gt=0)

    @model_validator(mode="after")
    def validate_warning(self):
        if self.closure_warning_days > self.closure_after_days:
            raise ValueError("closure warning cannot exceed closure window")
        return self

def load_rules():
    return Rules.model_validate(json.loads(Path(__file__).with_name("rules.json").read_text()))

@dataclass(frozen=True)
class Campaign:
    name: str
    description: str
    promotional: bool
    purpose: str

CAMPAIGNS = {
    "unfunded": Campaign("Unfunded account", "Unfunded deposit account nearing illustrative closure deadline", False,
        "review an unfunded account before its illustrative closure window"),
    "high_yield": Campaign("High-yield qualification", "High-yield account missing activity requirements", False,
        "review your high-yield savings qualification requirements"),
    "auto_promo": Campaign("Auto loan outreach", "Expressed vehicle interest; no active auto loan on file", True,
        "learn about a fictional auto loan promotion, subject to separate application and review"),
    "heloc_promo": Campaign("HELOC outreach", "Self-reported homeownership; no active HELOC on file", True,
        "learn about a fictional home equity line of credit promotion, subject to separate application and review"),
    "dormant": Campaign("Dormant account", "Funded deposit account with prolonged inactivity", False,
        "review an inactive account and available account-service options"),
}

@dataclass(frozen=True)
class Eligibility:
    member: Member
    reasons: tuple[str, ...]
    account_ids: tuple[int, ...]

def evaluate(member: Member, key: str, as_of: date, rules: Rules) -> Eligibility | None:
    if key not in CAMPAIGNS:
        raise ValueError(f"Unknown campaign: {key}")
    accounts = [a for a in member.accounts if a.active and
                a.opened_on and a.last_activity_on and
                a.opened_on <= a.last_activity_on <= as_of and
                a.balance_cents is not None and a.balance_cents >= 0 and
                a.debit_transactions is not None and a.debit_transactions >= 0]
    reasons, ids = [], []
    # Promotional candidates are marketing audiences, not credit decisions.
    if key == "auto_promo" and member.vehicle_interest and accounts and not any(
        a.active and a.kind == "auto_loan" for a in member.accounts):
        reasons.append("Synthetic vehicle-interest flag; no active auto loan on file")
    elif key == "heloc_promo" and member.home_owner and accounts and not any(
        a.active and a.kind == "heloc" for a in member.accounts):
        reasons.append("Synthetic self-reported homeownership; no active HELOC on file")
    for a in accounts:
        if a.kind not in {"checking", "savings", "high_yield"}:
            continue
        age=(as_of-a.opened_on).days
        inactivity=(as_of-a.last_activity_on).days
        if key=="unfunded" and not a.funded and a.balance_cents==0 and (
            rules.closure_after_days-rules.closure_warning_days <= age < rules.closure_after_days):
            reasons.append(f"Account #{a.id}: unfunded; {rules.closure_after_days-age} days before illustrative closure")
            ids.append(a.id)
        elif key=="high_yield" and a.kind=="high_yield" and a.funded:
            missing=[]
            if a.debit_transactions < rules.high_yield_min_debits:
                missing.append(f"{a.debit_transactions}/{rules.high_yield_min_debits} debit transactions")
            if rules.high_yield_requires_direct_deposit and not a.direct_deposit:
                missing.append("direct deposit not recorded")
            if missing:
                reasons.append(f"Account #{a.id}: " + "; ".join(missing))
                ids.append(a.id)
        elif key=="dormant" and a.funded and inactivity >= rules.dormant_after_days:
            reasons.append(f"Account #{a.id}: {inactivity} days without activity")
            ids.append(a.id)
    return Eligibility(member, tuple(reasons), tuple(ids)) if reasons else None

def eligible_members(session, key: str, as_of: date, rules: Rules | None = None) -> list[Eligibility]:
    rules=rules or load_rules()
    members=session.scalars(select(Member).options(selectinload(Member.accounts)).order_by(Member.id))
    return [e for MemberRow in members if (e:=evaluate(MemberRow,key,as_of,rules))]
