"""Run only against the dedicated seeded CI PostgreSQL database."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from ledgersignal.api import app

client=TestClient(app)
assert client.get("/health").status_code==200
before=client.get("/statistics").json()
assert before["members"]==1000
body={"as_of":"2026-12-18","occurrence":"ci-smoke","channel":"auto"}
r=client.post("/campaigns/unfunded/execute",json=body)
assert r.status_code==201,r.text
first=r.json()
assert first["eligible"]>0
assert first["duplicates"]==0
r=client.post("/campaigns/unfunded/execute",json=body)
assert r.status_code==201,r.text
assert r.json()["duplicates"]==first["eligible"]
assert client.get("/statistics").json()["outreach"]==before["outreach"]+first["eligible"]
print("PostgreSQL smoke passed:",first)
