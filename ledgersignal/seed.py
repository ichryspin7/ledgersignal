"""Reproducible synthetic data only. No real member/contact information."""
import argparse
import os
import random
from datetime import date, timedelta
from faker import Faker
from sqlalchemy import func, select
from .db import SessionLocal, init_db
from .models import Account, Member

def seed(session, count=1000, as_of=None, seed_value=42):
    if count < 1:
        raise ValueError("count must be positive")
    if session.scalar(select(func.count(Member.id))):
        return False
    as_of = as_of or date.today()
    rng = random.Random(seed_value)
    fake = Faker("en_US")
    fake.seed_instance(seed_value)
    for i in range(1, count + 1):
        member = Member(first_name=fake.first_name(), last_name=fake.last_name(),
            email=f"member{i:04d}@example.invalid", phone=f"+1-202-555-{100+i%100:04d}",
            joined_on=as_of-timedelta(days=rng.randint(400, 2500)),
            email_allowed=rng.random()<.88, sms_allowed=rng.random()<.62,
            call_allowed=rng.random()<.75, marketing_allowed=rng.random()<.82,
            home_owner=rng.random()<.42, vehicle_interest=rng.random()<.22)
        session.add(member)
        kinds = ["checking"]
        if rng.random()<.68: kinds.append("savings")
        if rng.random()<.38: kinds.append("high_yield")
        if rng.random()<.19: kinds.append("auto_loan")
        if member.home_owner and rng.random()<.12: kinds.append("heloc")
        # Draw variations for every account, including known edge cases.
        for kind in kinds:
            loan = kind in {"auto_loan","heloc"}
            unfunded = not loan and rng.random()<.13
            age = rng.randint(15, 30) if unfunded else rng.randint(90, 360)
            opened = as_of-timedelta(days=age)
            inactive_days = rng.randint(90, 330) if rng.random()<.13 else rng.randint(0, 30)
            member.accounts.append(Account(kind=kind, funded=not unfunded,
                balance_cents=0 if unfunded else rng.randint(100, 4_000_000 if loan else 1_500_000),
                opened_on=opened,
                last_activity_on=max(opened, as_of-timedelta(days=inactive_days)),
                debit_transactions=rng.randint(0,24), direct_deposit=rng.random()<.65,
                active=rng.random()<.98))
    session.commit()
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--count", type=int, default=1000)
    p.add_argument("--as-of", type=date.fromisoformat,
        default=date.fromisoformat(os.environ["SEED_AS_OF"]) if "SEED_AS_OF" in os.environ else date.today())
    args=p.parse_args()
    init_db()
    with SessionLocal() as session:
        created=seed(session,args.count,args.as_of)
        print(f"{'Seeded' if created else 'Existing'}: {session.scalar(select(func.count(Member.id)))} synthetic members; "
              f"{session.scalar(select(func.count(Account.id)))} accounts")
if __name__=="__main__":
    main()
