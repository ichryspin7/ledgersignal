from datetime import date,timedelta
import pytest
from sqlalchemy.orm import sessionmaker
from ledgersignal.db import make_engine,init_db
from ledgersignal.models import Member,Account

DAY=date(2026,12,18)

@pytest.fixture
def db_url(tmp_path):
    return f"sqlite:///{tmp_path/'test.db'}"

@pytest.fixture
def factory(db_url):
    engine=make_engine(db_url)
    init_db(engine)
    factory=sessionmaker(bind=engine,expire_on_commit=False)
    yield factory
    engine.dispose()

@pytest.fixture
def db(factory):
    with factory() as s:
        yield s

def add_member(db, **overrides):
    from uuid import uuid4
    defaults=dict(first_name="Alex",last_name="Example",email=f"{uuid4()}@example.invalid",
        phone="+1-202-555-0100",joined_on=DAY-timedelta(days=500),email_allowed=True,
        sms_allowed=True,call_allowed=True,marketing_allowed=True,home_owner=False,vehicle_interest=False)
    defaults.update(overrides)
    m=Member(**defaults)
    db.add(m)
    db.flush()
    return m

def add_account(db,member,**overrides):
    defaults=dict(kind="checking",balance_cents=0,opened_on=DAY-timedelta(days=25),
        last_activity_on=DAY-timedelta(days=25),funded=False,debit_transactions=0,direct_deposit=False,
        active=True)
    defaults.update(overrides)
    a=Account(**defaults)
    member.accounts.append(a)
    db.flush()
    return a
