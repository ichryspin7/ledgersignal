"""Exercise the Streamlit UI against a real FastAPI app using TestClient."""
from pathlib import Path
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from ledgersignal.api import create_app
from ledgersignal.seed import seed
from conftest import DAY

def test_dashboard_workspaces_and_controls(db,factory,monkeypatch):
    seed(db,100,DAY)
    client=TestClient(create_app(factory))
    # Streamlit still uses HTTP-shaped requests and the real API validation/business logic.
    def local_request(method,url,timeout=30,**kwargs):
        return client.request(method,url,**kwargs)
    monkeypatch.setattr("requests.request",local_request)
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"dashboard.py"),default_timeout=30).run()
    app.sidebar.date_input[0].set_value(DAY).run()
    assert not app.exception
    for page in ["Campaign workspace","Outreach ledger","Call queue","Members & accounts","Run audit"]:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception
        if page=="Campaign workspace":
            app.selectbox[1].select("call").run()
            app.text_input[0].set_value("ui-test").run()
            app.button[0].click().run()
            assert not app.exception and len(app.success)==1
            assert client.get("/statistics").json()["outreach"]>0
        if page=="Call queue":
            assert app.button
            app.text_input[0].set_value("Simulated call completed").run()
            app.button[0].click().run()
            assert not app.exception
            assert client.get("/statistics").json()["by_status"]["completed"]==1
