"""FastAPI HTTP boundary. All mutation is delegated to domain services."""
from datetime import date
import logging
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from .campaigns import CAMPAIGNS, eligible_members, load_rules
from .db import SessionLocal
from .models import Member, Account, Outreach, CampaignRun
from .outreach import complete_call, execute_campaign, plan_for
from .schemas import (MemberResponse, AccountResponse, CampaignResponse, EligibleResponse,
    ExecutionRequest, RunResponse, OutreachResponse, CallOutcome, Statistics, Channel, Status)

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')

def create_app(session_factory=SessionLocal):
    app=FastAPI(title="LedgerSignal API",version="0.1.0",
        description="Synthetic credit union outreach prototype. No real communications or underwriting.")
    def get_db():
        with session_factory() as session:
            yield session

    DB=Annotated[Session, Depends(get_db)]
    Limit=Annotated[int, Query(ge=1,le=1000)]
    Offset=Annotated[int, Query(ge=0)]

    def known(campaign):
        if campaign not in CAMPAIGNS:
            raise HTTPException(404,"Unknown campaign")

    @app.get("/health")
    def health(db: DB):
        db.execute(select(1))
        return {"status":"ok","delivery":"simulated"}

    @app.get("/members",response_model=list[MemberResponse])
    def members(db: DB,limit: Limit=100,offset: Offset=0):
        return list(db.scalars(select(Member).order_by(Member.id).offset(offset).limit(limit)))

    @app.get("/members/{member_id}",response_model=MemberResponse)
    def member(member_id: int,db: DB):
        item=db.get(Member,member_id)
        if item is None:
            raise HTTPException(404,"Member not found")
        return item

    @app.get("/accounts",response_model=list[AccountResponse])
    def accounts(db: DB, member_id: int | None=None,limit: Limit=100,offset: Offset=0):
        query=select(Account)
        if member_id is not None:
            query=query.where(Account.member_id==member_id)
        return list(db.scalars(query.order_by(Account.id).offset(offset).limit(limit)))

    @app.get("/campaigns",response_model=list[CampaignResponse])
    def campaigns(db: DB,as_of: date | None=None):
        day=as_of or date.today()
        rules=load_rules()
        return [CampaignResponse(key=k,name=c.name,description=c.description,promotional=c.promotional,
                    eligible=len(eligible_members(db,k,day,rules))) for k,c in CAMPAIGNS.items()]

    @app.get("/campaigns/{campaign}/eligible",response_model=list[EligibleResponse])
    def eligible(campaign: str,db: DB,as_of: date | None=None,channel: Channel="auto",
                 limit: Limit=1000,offset: Offset=0):
        known(campaign)
        candidates=eligible_members(db,campaign,as_of or date.today())
        result=[]
        for item in candidates[offset:offset+limit]:
            plan=plan_for(item,campaign,channel)
            result.append(EligibleResponse(member_id=item.member.id,
                member_name=f"{item.member.first_name} {item.member.last_name}",
                account_ids=list(item.account_ids),reasons=list(item.reasons),
                channel=plan.channel,message=plan.message,suppression=plan.suppression))
        return result

    @app.post("/campaigns/{campaign}/execute",response_model=RunResponse,status_code=201)
    def execute(campaign: str,request: ExecutionRequest,db: DB):
        known(campaign)
        return execute_campaign(db,campaign,request.as_of,
                                request.occurrence or request.as_of.isoformat(),request.channel)

    @app.get("/outreach",response_model=list[OutreachResponse])
    def outreach(db: DB,campaign: str | None=None,status: Status | None=None,channel: str | None=None,
                 limit: Limit=100,offset: Offset=0):
        query=select(Outreach)
        if campaign:
            known(campaign)
            query=query.where(Outreach.campaign==campaign)
        if status:
            query=query.where(Outreach.status==status)
        if channel:
            if channel not in {"email","sms","call","none"}:
                raise HTTPException(422,"Invalid channel")
            query=query.where(Outreach.channel==channel)
        return list(db.scalars(query.order_by(Outreach.id.desc()).offset(offset).limit(limit)))

    @app.post("/outreach/{outreach_id}/complete-call",response_model=OutreachResponse)
    def close_call(outreach_id: int,request: CallOutcome,db: DB):
        if db.get(Outreach,outreach_id) is None:
            raise HTTPException(404,"Outreach record not found")
        try:
            return complete_call(db,outreach_id,request.outcome)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc

    @app.get("/runs",response_model=list[RunResponse])
    def runs(db: DB,limit: Limit=100,offset: Offset=0):
        return list(db.scalars(select(CampaignRun).order_by(CampaignRun.id.desc()).offset(offset).limit(limit)))

    @app.get("/statistics",response_model=Statistics)
    def statistics(db: DB):
        statuses=("pending","completed","suppressed","failed")
        by_status=dict.fromkeys(statuses,0)
        by_campaign={key:dict.fromkeys(statuses,0) for key in CAMPAIGNS}
        rows=db.execute(select(Outreach.campaign,Outreach.status,func.count(Outreach.id))
                        .group_by(Outreach.campaign,Outreach.status))
        for campaign,status,count in rows:
            by_status[status]+=count
            by_campaign[campaign][status]=count
        return Statistics(members=db.scalar(select(func.count(Member.id))),
            accounts=db.scalar(select(func.count(Account.id))),
            runs=db.scalar(select(func.count(CampaignRun.id))),
            outreach=sum(by_status.values()),by_status=by_status,by_campaign=by_campaign)
    return app

app=create_app()
