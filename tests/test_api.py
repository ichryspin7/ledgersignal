from fastapi.testclient import TestClient
from ledgersignal.api import create_app
from ledgersignal.seed import seed
from ledgersignal.models import Member,Account
from sqlalchemy import select,func
from conftest import DAY,add_account,add_member

def test_end_to_end_api(db,factory):
    member=add_member(db)
    add_account(db,member)
    db.commit()
    client=TestClient(create_app(factory))
    assert client.get("/health").json()["status"]=="ok"
    assert client.get("/members").json()[0]["id"]==member.id
    assert client.get(f"/accounts?member_id={member.id}").json()[0]["balance_cents"]==0
    assert client.get("/campaigns",params={"as_of":str(DAY)}).status_code==200
    result=client.get("/campaigns/unfunded/eligible",params={"as_of":str(DAY)}).json()
    assert result[0]["member_id"]==member.id
    assert result[0]["reasons"]
    body={"as_of":str(DAY),"occurrence":"pytest","channel":"call"}
    first=client.post("/campaigns/unfunded/execute",json=body)
    assert first.status_code==201 and first.json()["pending"]==1
    second=client.post("/campaigns/unfunded/execute",json=body)
    assert second.json()["duplicates"]==1
    row=client.get("/outreach?status=pending").json()[0]
    assert client.post(f"/outreach/{row['id']}/complete-call",json={"outcome":"Demo"}).status_code==200
    assert client.post(f"/outreach/{row['id']}/complete-call",json={"outcome":"Repeat"}).status_code==409
    stats=client.get("/statistics").json()
    assert stats["outreach"]==1 and stats["by_status"]["completed"]==1
    assert len(client.get("/runs").json())==2
    assert client.get("/openapi.json").status_code==200

def test_validation_and_not_found(factory):
    client=TestClient(create_app(factory))
    assert client.get("/members/999").status_code==404
    assert client.get("/campaigns/unknown/eligible").status_code==404
    assert client.get("/members?limit=0").status_code==422
    assert client.post("/campaigns/unfunded/execute",json={"channel":"fax"}).status_code==422
    assert client.post("/campaigns/unfunded/execute",json={"occurrence":" "}).status_code==422

def test_seed_reproducible_and_idempotent(db):
    assert seed(db,100,DAY)
    assert db.scalar(select(func.count(Member.id)))==100
    original=db.scalar(select(Member).order_by(Member.id))
    assert original.email=="member0001@example.invalid"
    assert db.scalar(select(func.count(Account.id)))>100
    assert not seed(db,100,DAY)
    assert db.scalar(select(func.count(Member.id)))==100
