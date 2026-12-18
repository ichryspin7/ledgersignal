from sqlalchemy import select,func
from sqlalchemy.orm import sessionmaker
from ledgersignal.db import make_engine
from ledgersignal.models import Outreach,CampaignRun
from ledgersignal.outreach import execute_campaign,complete_call,plan_for
from ledgersignal.campaigns import evaluate,Rules
from conftest import DAY,add_account,add_member
import pytest

def test_opt_out_and_marketing_preference(db):
    blocked=add_member(db,email_allowed=False,sms_allowed=False,call_allowed=False)
    add_account(db,blocked)
    promotional=add_member(db,vehicle_interest=True,marketing_allowed=False)
    add_account(db,promotional)
    db.commit()
    run=execute_campaign(db,"unfunded",DAY,"test")
    assert (run.completed,run.suppressed)==(1,1)
    run=execute_campaign(db,"auto_promo",DAY,"test")
    assert run.suppressed==1
    assert "opted out" in db.scalar(select(Outreach).where(Outreach.campaign=="auto_promo")).detail

def test_requested_channel_and_auto_fallback(db):
    member=add_member(db,email_allowed=False,sms_allowed=True)
    add_account(db,member)
    candidate=evaluate(member,"unfunded",DAY,Rules())
    assert plan_for(candidate,"unfunded","email").suppression
    assert plan_for(candidate,"unfunded").channel=="sms"
    assert member.first_name in plan_for(candidate,"unfunded").message

def test_persistent_idempotency_after_restart(db,factory,db_url):
    add_account(db,add_member(db))
    db.commit()
    run=execute_campaign(db,"unfunded",DAY,"one")
    assert run.completed==1
    engine=make_engine(db_url)
    with sessionmaker(bind=engine)() as restarted:
        repeated=execute_campaign(restarted,"unfunded",DAY,"one","call")
        assert repeated.duplicates==1 and repeated.completed==0
        assert restarted.scalar(select(func.count(Outreach.id)))==1
        assert restarted.scalar(select(func.count(CampaignRun.id)))==2
        next_run=execute_campaign(restarted,"unfunded",DAY,"two")
        assert next_run.completed==1
        assert restarted.scalar(select(func.count(Outreach.id)))==2
    engine.dispose()

def test_call_queue_completion(db):
    add_account(db,add_member(db))
    db.commit()
    run=execute_campaign(db,"unfunded",DAY,"calls","call")
    assert run.pending==1
    row=db.scalar(select(Outreach))
    assert row.status=="pending"
    completed=complete_call(db,row.id,"Reached member (demo)")
    assert completed.status=="completed"
    assert completed.completed_at is not None
    with pytest.raises(ValueError):
        complete_call(db,row.id,"Repeated")

def test_provider_failure_persists(db):
    class Broken:
        def deliver(self,plan):
            raise RuntimeError("provider unavailable")
    add_account(db,add_member(db))
    db.commit()
    run=execute_campaign(db,"unfunded",DAY,"failed",provider=Broken())
    assert run.failed==1
    row=db.scalar(select(Outreach))
    assert (row.status,row.detail)==("failed","Simulated provider error")
    assert execute_campaign(db,"unfunded",DAY,"failed").duplicates==1

def test_concurrent_runs_respect_unique_occurrence(db,factory):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    add_account(db,add_member(db))
    db.commit()
    barrier=Barrier(2)
    def run():
        with factory() as session:
            barrier.wait(timeout=10)
            result=execute_campaign(session,"unfunded",DAY,"concurrent")
            return result.completed,result.duplicates
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:run(),range(2)))
    assert sorted(results)==[(0,1),(1,0)]
    assert db.scalar(select(func.count(Outreach.id)))==1
