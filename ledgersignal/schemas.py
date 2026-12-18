"""Validated API request and response contracts."""
from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

Channel = Literal["auto","email","sms","call"]
Status = Literal["pending","completed","suppressed","failed"]

class ORMModel(BaseModel):
    model_config=ConfigDict(from_attributes=True)

class MemberResponse(ORMModel):
    id: int
    first_name: str
    last_name: str
    email: str
    phone: str
    joined_on: date
    email_allowed: bool
    sms_allowed: bool
    call_allowed: bool
    marketing_allowed: bool
    home_owner: bool
    vehicle_interest: bool

class AccountResponse(ORMModel):
    id: int
    member_id: int
    kind: str
    balance_cents: int
    opened_on: date
    last_activity_on: date
    funded: bool
    debit_transactions: int
    direct_deposit: bool
    active: bool

class CampaignResponse(BaseModel):
    key: str
    name: str
    description: str
    promotional: bool
    eligible: int

class EligibleResponse(BaseModel):
    member_id: int
    member_name: str
    account_ids: list[int]
    reasons: list[str]
    channel: str
    message: str
    suppression: str

class ExecutionRequest(BaseModel):
    as_of: date = Field(default_factory=date.today)
    occurrence: str | None = Field(default=None, min_length=1, max_length=80)
    channel: Channel = "auto"
    @field_validator("occurrence")
    @classmethod
    def normalize_occurrence(cls, value):
        if value is not None:
            value=value.strip()
            if not value:
                raise ValueError("occurrence cannot be blank")
        return value

class RunResponse(ORMModel):
    id: int
    campaign: str
    occurrence: str
    as_of: date
    channel: str
    started_at: datetime
    finished_at: datetime | None
    eligible: int
    completed: int
    pending: int
    suppressed: int
    failed: int
    duplicates: int

class OutreachResponse(ORMModel):
    id: int
    run_id: int
    member_id: int
    campaign: str
    occurrence: str
    channel: str
    status: Status
    reason: str
    message: str
    detail: str
    created_at: datetime
    completed_at: datetime | None

class CallOutcome(BaseModel):
    outcome: str = Field(min_length=1, max_length=200)
    @field_validator("outcome")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("outcome cannot be blank")
        return value.strip()

class Statistics(BaseModel):
    members: int
    accounts: int
    runs: int
    outreach: int
    by_status: dict[str,int]
    by_campaign: dict[str,dict[str,int]]
