"""LedgerSignal operations UI. Uses the REST API, not direct database access."""
import os
from datetime import date
import pandas as pd
import requests
import streamlit as st

API=os.getenv("API_URL","http://127.0.0.1:8000").rstrip("/")
st.set_page_config(page_title="LedgerSignal | Operations",layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 1450px;}
[data-testid="stMetric"] {border:1px solid #d8e0e6; border-radius:8px; padding:12px 16px;}
[data-testid="stSidebar"] {border-right:1px solid #d8e0e6;}
</style>
""", unsafe_allow_html=True)

def api(path,method="GET",**kwargs):
    response=requests.request(method,API+path,timeout=60,**kwargs)
    response.raise_for_status()
    return response.json()

with st.sidebar:
    st.title("LedgerSignal")
    st.caption("MEMBER OPERATIONS")
    page=st.radio("Workspace",["Overview","Campaign workspace","Outreach ledger","Call queue","Members & accounts","Run audit"],label_visibility="collapsed")
    as_of=st.date_input("Eligibility snapshot",date.today())
    st.divider()
    st.caption("Synthetic data · Simulated delivery")
    st.caption("v0.1.0 | Internal prototype")
try:
    stats=api("/statistics")
    campaigns=api("/campaigns",params={"as_of":as_of.isoformat()})
except requests.RequestException as exc:
    st.error(f"API unavailable at {API}. Start the seeded database and FastAPI service. {exc}")
    st.stop()

names={c["key"]:c["name"] for c in campaigns}
st.markdown("**LEDGERSIGNAL / OPERATIONS**")
st.title(page)
st.caption(f"Snapshot: {as_of:%B %d, %Y}  ·  All records and communications are fictional.")
if page=="Overview":
    cols=st.columns(4)
    for col,label,value in zip(cols,["Members","Accounts","Outreach records","Campaign runs"],
        [stats["members"],stats["accounts"],stats["outreach"],stats["runs"]]):
        col.metric(label,f"{value:,}")
    st.subheader("Campaign opportunities")
    df=pd.DataFrame(campaigns).rename(columns={"name":"Campaign","eligible":"Eligible members","description":"Eligibility criteria"})
    st.dataframe(df[["Campaign","Eligible members","Eligibility criteria"]],hide_index=True,use_container_width=True)
    left,right=st.columns([2,1])
    with left:
        st.subheader("Outreach status by campaign")
        chart=pd.DataFrame.from_dict(stats["by_campaign"],orient="index").rename(index=names)
        st.bar_chart(chart,horizontal=True,stack=True)
    with right:
        st.subheader("Delivery ledger")
        for status,count in stats["by_status"].items():
            st.metric(status.title(),f"{count:,}")

elif page=="Campaign workspace":
    key=st.selectbox("Campaign",list(names),format_func=names.get)
    c=next(c for c in campaigns if c["key"]==key)
    st.caption(c["description"])
    if c["promotional"]:
        st.info("Marketing audience only. Not underwriting, credit approval, or a real offer.")
    x,y=st.columns(2)
    channel=x.selectbox("Channel",["auto","email","sms","call"],format_func=lambda s:"First permitted channel" if s=="auto" else s.upper())
    occurrence=y.text_input("Campaign occurrence",value=as_of.isoformat(),key=f"occurrence-{as_of}",max_chars=80,
        help="Same campaign + occurrence + member always deduplicates.")
    if "run_result" in st.session_state:
        run=st.session_state.run_result
        st.success(f"Run #{run['id']} · {run['completed']} completed · {run['pending']} queued · {run['suppressed']} suppressed · {run['failed']} failed · {run['duplicates']} duplicates")
    candidates=api(f"/campaigns/{key}/eligible",params={"as_of":as_of.isoformat(),"channel":channel})
    metrics=st.columns(3)
    metrics[0].metric("Eligible",len(candidates))
    metrics[1].metric("Permitted",sum(not c["suppression"] for c in candidates))
    metrics[2].metric("Suppressed",sum(bool(c["suppression"]) for c in candidates))
    if candidates:
        data=pd.DataFrame([{"Member ID":c["member_id"],"Member":c["member_name"],
                            "Qualification":" | ".join(c["reasons"]),"Channel":c["channel"],"Suppression":c["suppression"]} for c in candidates])
        st.dataframe(data,hide_index=True,use_container_width=True)
        selected=st.selectbox("Preview member",candidates,format_func=lambda c:f"#{c['member_id']} · {c['member_name']}")
        st.subheader("Communication preview")
        st.text(selected["message"] or selected["suppression"])
    else:
        st.info("No eligible candidates for this snapshot.")
    if st.button("Execute simulated campaign",type="primary",disabled=not (occurrence.strip() and candidates)):
        try:
            st.session_state.run_result=api(f"/campaigns/{key}/execute","POST",
                json={"as_of":as_of.isoformat(),"occurrence":occurrence,"channel":channel})
            st.rerun()
        except requests.RequestException as exc:
            st.error(f"Execution failed: {exc}")

elif page in ("Outreach ledger","Call queue"):
    status=st.selectbox("Status",["All","pending","completed","suppressed","failed"]) if page=="Outreach ledger" else "pending"
    key=st.selectbox("Campaign",["All",*names],format_func=lambda k:names.get(k,k))
    params={"limit":1000}
    if status!="All": params["status"]=status
    if key!="All": params["campaign"]=key
    rows=api("/outreach",params=params)
    if page=="Call queue": rows=[r for r in rows if r["channel"]=="call"]
    st.caption(f"{len(rows)} most recent matching records (up to 1,000)")
    if rows:
        st.dataframe(pd.DataFrame(rows)[["id","member_id","campaign","occurrence","channel","status","reason","detail"]],hide_index=True,use_container_width=True)
        row=st.selectbox("Inspect record",rows,format_func=lambda r:f"#{r['id']} · member {r['member_id']} · {r['status']}")
        st.text(row["message"] or row["detail"])
        if page=="Call queue":
            outcome=st.text_input("Simulated call outcome",max_chars=200)
            if st.button("Record completion",disabled=not outcome.strip(),type="primary"):
                try:
                    api(f"/outreach/{row['id']}/complete-call","POST",json={"outcome":outcome})
                    st.rerun()
                except requests.RequestException as exc:
                    st.error(str(exc))
    else: st.info("No matching outreach records.")

elif page=="Members & accounts":
    members=api("/members",params={"limit":1000})
    st.dataframe(pd.DataFrame(members),hide_index=True,use_container_width=True)
    if members:
        member=st.selectbox("Inspect member",members,format_func=lambda m:f"#{m['id']} · {m['first_name']} {m['last_name']}")
        accounts=api("/accounts",params={"member_id":member["id"]})
        st.subheader("Linked accounts")
        if accounts:
            df=pd.DataFrame(accounts)
            df["balance_usd"]=df.pop("balance_cents")/100
            st.dataframe(df,hide_index=True,use_container_width=True)
        else: st.info("No linked accounts.")
else:
    rows=api("/runs",params={"limit":1000})
    st.caption("Immutable execution-time counts; later call completion appears in the outreach ledger.")
    if rows: st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
    else: st.info("No runs recorded.")
