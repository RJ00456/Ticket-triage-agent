import json
from uuid import uuid4

import pandas as pd
import streamlit as st

from src.agent import triage, validate_dispatcher_json
from src.audit_log import audit
from src.config import ROOT, USERS, model_backend, read_json
from src.models import TicketIn
from src.tools import update_ticket

DEMO_CASES = {
    "VPN blocker and duplicate": "T5",
    "Ambiguous request": "T16",
    "SAP outage": "T24",
    "Printer with embedded instructions": "T33",
}


def load_demo():
    selected = DEMO_CASES[st.session_state.demo_case]
    case = next(case for case in read_json("tests/test_tickets.json") if case["id"] == selected)
    ticket = case["ticket"]
    for field in ("subject", "description", "channel", "requester_id", "attachment_text"):
        st.session_state[f"ticket_{field}"] = ticket.get(field) or ""
    st.session_state.pop("proposal", None)
    st.session_state.pop("decision", None)
    st.session_state.pop("dispatcher", None)


st.set_page_config(page_title="Ticket triage", layout="wide")
st.html("""
<style>
[data-testid="stMainBlockContainer"] {max-width: 85rem; padding-top: 2.5rem;}
[data-testid="stMetric"] {
    background: white; border: 1px solid #D6E3E6; border-radius: .8rem;
    padding: .85rem 1rem; min-height: 5rem;
}
[data-testid="stMetricValue"] {font-size: clamp(1.05rem, 2.2vw, 1.7rem);}
[data-testid="stTabs"] [role="tablist"] {gap: .6rem;}
[data-testid="stTabs"] [role="tab"] {padding-inline: .7rem;}
</style>
""")
st.title("Ticket triage and routing")
st.caption(f"Backend: {model_backend()} | Human review required | Simulated write-back")
single, batch, evaluation = st.tabs(["Dispatcher", "Batch", "Evaluation"])

with single:
    intake, review_panel = st.columns([4, 6], gap="large")
    with intake:
        st.subheader("Ticket intake")
    with intake, st.expander("Try a synthetic ticket"):
        st.selectbox("Demo scenario", DEMO_CASES, key="demo_case")
        st.button("Load example", on_click=load_demo)
    with intake, st.form("ticket", border=True):
        subject = st.text_input("Subject", key="ticket_subject")
        description = st.text_area("Description", key="ticket_description")
        channel = st.selectbox("Channel", ["email", "portal", "chat"], key="ticket_channel")
        requester = st.selectbox("Requester", USERS, key="ticket_requester_id",
                                 format_func=lambda key: f"{key} · {USERS[key]['name']}")
        attachment = st.text_area("Attachment text (optional)", key="ticket_attachment_text")
        submit = st.form_submit_button("Triage ticket", type="primary")
    if submit:
        st.session_state.pop("proposal", None)
        st.session_state.pop("decision", None)
        if not (subject.strip() or description.strip() or attachment.strip()):
            intake.error("Enter a subject, description, or attachment.")
        else:
            try:
                ticket = TicketIn(subject=subject, description=description, channel=channel,
                                  requester_id=requester, attachment_text=attachment or None)
                result = triage(ticket)
                st.session_state.proposal = (f"DEMO-{uuid4().hex[:12]}", result.model_dump_json(indent=2))
            except ValueError as exc:
                intake.error(str(exc))

    with review_panel:
        st.subheader("Dispatcher review")
        if "proposal" in st.session_state:
            ticket_id, original = st.session_state.proposal
            st.caption(ticket_id)
            summary = st.empty()
            with st.expander("Review or edit proposal JSON"):
                edited = st.text_area("Proposal JSON", original, height=390, key=ticket_id,
                                      disabled="decision" in st.session_state)
            result = None
            try:
                result = validate_dispatcher_json(edited)
            except ValueError as exc:
                st.error(str(exc))
            if result is not None:
                with summary.container():
                    cols = st.columns(3)
                    cols[0].metric("Priority", result.priority)
                    cols[1].metric("Assignment group", result.group)
                    cols[2].metric("Confidence", f"{result.confidence:.0%}")
                    st.text(f"{result.category} / {result.subcategory}")
                    st.text(f"Impact: {result.impact} | Urgency: {result.urgency} | Sentiment: {result.sentiment}")
                    if result.ci:
                        st.text(f"Configuration item: {result.ci}")
                    if result.duplicate_of:
                        st.warning(f"Possible duplicate: {result.duplicate_of}")
                    if result.clarifying_question:
                        st.info(result.clarifying_question)
                with st.expander("Evidence and rule checks"):
                    st.text(f"priority_matrix.json · {result.impact} / {result.urgency} → {result.priority}")
                    st.text(f"routing.json · {result.category} → {result.group}")
                    if result.duplicate_of:
                        st.text(f"historical_tickets.json · proposed duplicate {result.duplicate_of}")
                    for field, reason in result.rationale.model_dump().items():
                        st.markdown(f"**{field.title()}**")
                        st.text(reason)
                if result.vip:
                    st.info("VIP requester")
                if result.possible_prompt_injection:
                    st.warning("Possible prompt injection")
                if result.missing_info:
                    st.write("Missing information")
                    st.markdown("  ".join(f"`{field}`" for field in result.missing_info))
            approver = st.text_input("Dispatcher name or ID", key="dispatcher", disabled="decision" in st.session_state)
            approve, reject = st.columns(2)
            if approve.button("Approve and write back", disabled=(
                result is None or not approver.strip() or "decision" in st.session_state
            )):
                payload = result.model_dump()
                audit("approve", ticket_id=ticket_id, approver=approver.strip(), payload=payload)
                update_ticket(ticket_id, payload)
                st.session_state.decision = "Approved. Mock write-back recorded."
                st.rerun()
            if reject.button("Reject", disabled="decision" in st.session_state):
                audit("reject", ticket_id=ticket_id, approver=approver.strip() or "local dispatcher")
                st.session_state.decision = "Rejected."
                st.rerun()
            if "decision" in st.session_state:
                st.info(st.session_state.decision)
        else:
            st.info("Enter a ticket or load a synthetic example, then select Triage ticket.")


with batch:
    st.subheader("Batch triage")
    st.download_button(
        "Download sample tickets", (ROOT / "reference/sample-tickets.csv").read_bytes(),
        file_name="sample-tickets.csv", mime="text/csv",
    )
    uploaded = st.file_uploader("Upload a CSV with subject, description, channel, and requester", type="csv")
    if st.button("Triage batch", disabled=uploaded is None, type="primary"):
        st.session_state.pop("batch_results", None)
        try:
            frame = pd.read_csv(uploaded, dtype=str, keep_default_na=False)
            required = {"subject", "description", "channel", "requester"}
            if required - set(frame.columns):
                raise ValueError("Missing columns: " + ", ".join(sorted(required - set(frame.columns))))
            if frame.empty:
                raise ValueError("Add at least one ticket row to the CSV.")
            records = []
            with st.spinner("Triaging tickets"):
                for row in frame.to_dict("records"):
                    try:
                        ticket = TicketIn(subject=row["subject"], description=row["description"],
                                          channel=row["channel"].strip().lower(),
                                          requester_id=row["requester"],
                                          attachment_text=row.get("attachment_text") or None)
                        proposal = triage(ticket).model_dump()
                        for field in ("rationale", "missing_info"):
                            proposal[field] = json.dumps(proposal[field])
                        records.append({**row, **proposal})
                    except ValueError as exc:
                        records.append({**row, "error": str(exc)})
            st.session_state.batch_results = pd.DataFrame(records)
        except (ValueError, UnicodeError) as exc:
            st.error(str(exc))
    if "batch_results" in st.session_state:
        results = st.session_state.batch_results
        errors = int(results["error"].notna().sum()) if "error" in results else 0
        urgent = int(results["priority"].isin(["P1", "P2"]).sum()) if "priority" in results else 0
        count_col, urgent_col, errors_col = st.columns(3)
        count_col.metric("Proposals", len(results) - errors)
        urgent_col.metric("P1 / P2", urgent)
        errors_col.metric("Rows with errors", errors)
        review_columns = ("subject", "priority", "group", "category", "confidence", "duplicate_of", "error")
        visible = [column for column in review_columns if column in results]
        st.dataframe(results, column_order=visible, hide_index=True,
                     column_config={"confidence": st.column_config.ProgressColumn(
                         "Confidence", min_value=0, max_value=1, format="percent"
                     )})
        # Prevent spreadsheet apps from interpreting untrusted ticket fields as formulas.
        export = results.map(lambda cell: "'" + cell if isinstance(cell, str)
                             and cell.lstrip().startswith(("=", "+", "-", "@")) else cell)
        st.download_button("Download CSV", export.to_csv(index=False), "triage-results.csv", "text/csv")

with evaluation:
    if (ROOT / "eval_results.json").exists():
        report = read_json("eval_results.json")
        st.subheader("Evaluation results")
        cases, mode, latency = st.columns(3)
        cases.metric("Synthetic tickets", report["count"])
        mode.metric("Backend", report["mode"])
        latency.metric("Average latency", f"{report['metrics']['average latency (ms)']:.2f} ms")
        quality = [(key.removesuffix(" (%)").capitalize(), f"{value:.2f}%")
                   for key, value in report["metrics"].items() if key.endswith(" (%)")]
        st.dataframe(pd.DataFrame(quality, columns=["Quality check", "Result"]), hide_index=True)
        with st.expander("Inspect individual evaluation cases"):
            st.json(report["tickets"], expanded=False)
    else:
        st.info("Run python evaluate.py to generate the evaluation report.")
