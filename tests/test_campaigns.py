from datetime import timedelta
import pytest
from pydantic import ValidationError
from ledgersignal.campaigns import evaluate,Rules,eligible_members
from conftest import DAY,add_account,add_member

@pytest.mark.parametrize("age,expected",[(22,False),(23,True),(29,True),(30,False),(31,False)])
def test_unfunded_closure_boundaries(db,age,expected):
    m=add_member(db)
    add_account(db,m,opened_on=DAY-timedelta(days=age),last_activity_on=DAY-timedelta(days=age))
    result=evaluate(m,"unfunded",DAY,Rules())
    assert bool(result)==expected
    if expected:
        assert f"{30-age} days" in result.reasons[0]

def test_funded_inactive_and_future_accounts_excluded(db):
    m=add_member(db)
    add_account(db,m,funded=True)
    add_account(db,m,active=False)
    add_account(db,m,last_activity_on=DAY+timedelta(days=1))
    assert evaluate(m,"unfunded",DAY,Rules()) is None

def test_multiple_accounts_one_candidate(db):
    m=add_member(db)
    first=add_account(db,m)
    second=add_account(db,m)
    result=eligible_members(db,"unfunded",DAY)
    assert len(result)==1
    assert result[0].account_ids==(first.id,second.id)
    assert len(result[0].reasons)==2

def test_high_yield_rules(db):
    m=add_member(db)
    a=add_account(db,m,kind="high_yield",funded=True,balance_cents=50000,debit_transactions=11,direct_deposit=False)
    assert "11/12" in evaluate(m,"high_yield",DAY,Rules()).reasons[0]
    a.debit_transactions=12
    assert "direct deposit" in evaluate(m,"high_yield",DAY,Rules()).reasons[0]
    a.direct_deposit=True
    assert evaluate(m,"high_yield",DAY,Rules()) is None

@pytest.mark.parametrize("key,flag,loan",[("auto_promo","vehicle_interest","auto_loan"),("heloc_promo","home_owner","heloc")])
def test_promo_audience_not_existing_loan(db,key,flag,loan):
    m=add_member(db,**{flag:True})
    add_account(db,m)
    assert evaluate(m,key,DAY,Rules())
    add_account(db,m,kind=loan,funded=True,balance_cents=50000)
    assert evaluate(m,key,DAY,Rules()) is None

def test_dormant_boundary(db):
    m=add_member(db)
    a=add_account(db,m,funded=True,balance_cents=100,
        opened_on=DAY-timedelta(days=240),last_activity_on=DAY-timedelta(days=179))
    assert evaluate(m,"dormant",DAY,Rules()) is None
    a.last_activity_on=DAY-timedelta(days=180)
    assert "180 days" in evaluate(m,"dormant",DAY,Rules()).reasons[0]

def test_invalid_rules():
    with pytest.raises(ValidationError):
        Rules(closure_after_days=5,closure_warning_days=6)
