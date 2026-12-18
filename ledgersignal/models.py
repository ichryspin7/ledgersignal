"""Relational schema; currency is represented as integer cents."""
from datetime import date, datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base

def utcnow():
    return datetime.now(timezone.utc)

class Member(Base):
    __tablename__ = "members"
    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    phone: Mapped[str] = mapped_column(String(32))
    joined_on: Mapped[date] = mapped_column(Date)
    email_allowed: Mapped[bool] = mapped_column(Boolean, default=True)
    sms_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    call_allowed: Mapped[bool] = mapped_column(Boolean, default=True)
    marketing_allowed: Mapped[bool] = mapped_column(Boolean, default=True)
    home_owner: Mapped[bool] = mapped_column(Boolean, default=False)
    vehicle_interest: Mapped[bool] = mapped_column(Boolean, default=False)
    accounts: Mapped[list["Account"]] = relationship(back_populates="member")

class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("balance_cents >= 0", name="nonnegative_balance"),
        CheckConstraint("debit_transactions >= 0", name="nonnegative_transactions"),
        CheckConstraint("kind IN ('checking','savings','high_yield','auto_loan','heloc')", name="valid_kind"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    balance_cents: Mapped[int] = mapped_column(Integer)
    opened_on: Mapped[date] = mapped_column(Date)
    last_activity_on: Mapped[date] = mapped_column(Date)
    funded: Mapped[bool] = mapped_column(Boolean, default=True)
    debit_transactions: Mapped[int] = mapped_column(Integer, default=0)
    direct_deposit: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    member: Mapped[Member] = relationship(back_populates="accounts")

class CampaignRun(Base):
    __tablename__ = "campaign_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign: Mapped[str] = mapped_column(String(40), index=True)
    occurrence: Mapped[str] = mapped_column(String(80), index=True)
    as_of: Mapped[date] = mapped_column(Date)
    channel: Mapped[str] = mapped_column(String(12))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    eligible: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[int] = mapped_column(Integer, default=0)
    pending: Mapped[int] = mapped_column(Integer, default=0)
    suppressed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)

class Outreach(Base):
    __tablename__ = "outreach"
    __table_args__ = (
        UniqueConstraint("campaign", "occurrence", "member_id", name="unique_member_occurrence"),
        CheckConstraint("status IN ('pending','completed','suppressed','failed')", name="valid_status"),
        CheckConstraint("channel IN ('email','sms','call','none')", name="valid_channel"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("campaign_runs.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"), index=True)
    campaign: Mapped[str] = mapped_column(String(40), index=True)
    occurrence: Mapped[str] = mapped_column(String(80), index=True)
    channel: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(16), index=True)
    reason: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
