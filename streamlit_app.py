"""Streamlit review interface for feedback-to-ticket drafts."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from pathlib import Path

import streamlit as st
from openai import APIConnectionError, AuthenticationError, OpenAIError, RateLimitError
from pydantic import ValidationError

from feedback_tickets import Category, generate_tickets, validate_feedback, validate_bundle_against_sources

ROOT = Path(__file__).resolve().parent
SAMPLE_PATH = ROOT / "sample_feedback.json"

st.set_page_config(page_title="Feedback to Engineering Tickets", page_icon="🧭", layout="wide")
st.markdown("""
<style>
  .stApp {background:linear-gradient(145deg,#f5f8fc 0%,#ffffff 56%,#eef4fb 100%)}
  .block-container {max-width:1200px;padding-top:2rem;padding-bottom:4rem}
  .hero {padding:1.4rem 1.6rem;border-radius:18px;background:linear-gradient(120deg,#10243b,#264e72);color:#fff;margin-bottom:1.2rem}
  .hero p {color:#dce9f6;margin-bottom:0}
  .tag {font-size:.75rem;letter-spacing:.12em;text-transform:uppercase;color:#b6d6fa}
  div[data-testid="stMetric"] {background:#fff;padding:.8rem 1rem;border:1px solid #dce5ef;border-radius:14px}
  .disclaimer {padding:.8rem 1rem;background:#fff8e9;border:1px solid #f0d8a9;border-radius:12px;color:#614b25;font-size:.9rem}
</style>
""", unsafe_allow_html=True)


def load_sample() -> list[dict]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def read_upload(upload) -> list[dict]:
    raw = upload.getvalue().decode("utf-8-sig")
    if upload.name.lower().endswith(".json"):
        data = json.loads(raw)
        if not isinstance(data, list):
            raise ValueError("JSON upload must contain a list of feedback records.")
        return data
    reader = csv.DictReader(io.StringIO(raw))
    if not reader.fieldnames or not {"id", "text"}.issubset(reader.fieldnames):
        raise ValueError("CSV needs at least id and text columns.")
    return list(reader)


def csv_bytes(rows: list[dict]) -> bytes:
    output = io.StringIO(newline="")
    fields = ["title", "category", "problem_summary", "source_ids", "evidence", "acceptance_criteria", "missing_information", "status"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({
            "title": row["title"],
            "category": row["category"],
            "problem_summary": row["problem_summary"],
            "source_ids": "; ".join(row["source_ids"]),
            "evidence": " | ".join(f"{item['feedback_id']}: {item['quote']}" for item in row["evidence"]),
            "acceptance_criteria": " | ".join(row["acceptance_criteria"]),
            "missing_information": " | ".join(row["missing_information"]),
            "status": "draft - human review required",
        })
    return output.getvalue().encode("utf-8-sig")


if "feedback_rows" not in st.session_state:
    st.session_state.feedback_rows = load_sample()
if "draft_rows" not in st.session_state:
    st.session_state.draft_rows = []
if "draft_sources" not in st.session_state:
    st.session_state.draft_sources = []

st.markdown("<section class='hero'><div class='tag'>Human-in-the-loop product prototype</div><h1>Customer feedback → engineering-ready drafts</h1><p>Keep the source evidence attached. Review every classification and ticket before it leaves this workspace.</p></section>", unsafe_allow_html=True)
st.markdown("<div class='disclaimer'><strong>Prototype boundary:</strong> examples are fictional. This app creates drafts only; it does not file Jira tickets or make product decisions. LLM mode sends the feedback you submit to the configured API provider.</div>", unsafe_allow_html=True)

left, right = st.columns([0.95, 1.05], gap="large")
with left:
    st.subheader("1. Feedback to review")
    upload = st.file_uploader("Upload JSON or CSV", type=["json", "csv"], help="Required fields: id and text. Optional fields: source and product_area.")
    if upload is not None:
        try:
            upload_hash = hashlib.sha256(upload.getvalue()).hexdigest()
            if upload_hash != st.session_state.get("upload_hash"):
                st.session_state.feedback_rows = read_upload(upload)
                st.session_state.draft_rows = []
                st.session_state.upload_hash = upload_hash
                st.session_state.pop("feedback_editor", None)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
            st.error(str(error))

    edited = st.data_editor(
        st.session_state.feedback_rows,
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        column_config={
            "id": st.column_config.TextColumn("Source ID", required=True),
            "text": st.column_config.TextColumn("Customer wording", required=True, width="large"),
            "source": st.column_config.TextColumn("Channel"),
            "product_area": st.column_config.TextColumn("Product area"),
        },
        key="feedback_editor",
    )
    st.session_state.feedback_rows = edited
    st.caption("Keep the source ID stable so the draft can link back to the report.")

    mode = st.radio("Generation mode", ["Rules baseline", "LLM with structured output"], horizontal=True)
    llm_mode = mode.startswith("LLM")
    if llm_mode:
        if os.environ.get("OPENAI_API_KEY"):
            st.info("LLM mode is enabled. Feedback text will be sent to the configured model provider.")
        else:
            st.warning("Set OPENAI_API_KEY in the server environment before using LLM mode. The key is never entered in this page.")
    else:
        st.caption("Rules baseline is deterministic and uses no external service.")

    if st.button("Generate draft tickets", type="primary", width="stretch"):
        try:
            records = validate_feedback(edited)
            bundle = generate_tickets([record.model_dump() for record in records], mode="llm" if llm_mode else "rules")
            validate_bundle_against_sources(bundle, records)
            st.session_state.draft_rows = [ticket.model_dump(mode="json") for ticket in bundle.tickets]
            st.session_state.draft_sources = [record.model_dump() for record in records]
            st.session_state.unassigned_ids = bundle.unassigned_feedback_ids
            st.session_state.generated_mode = "LLM" if llm_mode else "Rules baseline"
            for index in range(len(bundle.tickets)):
                st.session_state[f"reviewed_{index}"] = False
        except (ValidationError, ValueError, RuntimeError) as error:
            st.error(str(error))
        except RateLimitError as error:
            error_code = getattr(error, "code", None)
            error_type = getattr(error, "type", None)
            message = str(error).lower()
            if error_code in {"insufficient_quota", "credit_balance_exhausted"} or error_type == "insufficient_quota" or "no credits remaining" in message:
                st.error("The OpenAI API project has no credits remaining. Add API billing or credits, then retry. This attempt did not create new drafts.")
            else:
                st.error("The OpenAI API rate limit was reached. Wait and retry, or check the API project's limits.")
        except AuthenticationError:
            st.error("OpenAI rejected the API key. Check that the key is active and belongs to a project with model access.")
        except APIConnectionError:
            st.error("Could not connect to the OpenAI API. Check your internet connection and retry.")
        except OpenAIError:
            st.error("The OpenAI API request failed. Check the API project status and retry.")
        except Exception:
            st.error("Draft generation failed unexpectedly. Check the terminal for details, then retry.")

with right:
    st.subheader("2. Review and edit drafts")
    if st.session_state.draft_rows:
        drafts = st.session_state.draft_rows
        total_sources = sum(len(row["source_ids"]) for row in drafts)
        m1, m2, m3 = st.columns(3)
        m1.metric("Draft tickets", len(drafts))
        m2.metric("Linked reports", total_sources)
        m3.metric("Generation", st.session_state.get("generated_mode", "-"))
        st.caption("Counts describe this run only. They are not accuracy, time-savings, or impact metrics.")

        reviewed = []
        for index, row in enumerate(drafts):
            with st.expander(f"{row['category'].replace('_', ' ').title()} · {row['title']}", expanded=index == 0):
                row["title"] = st.text_input("Ticket title", row["title"], key=f"title_{index}")
                row["problem_summary"] = st.text_area("Problem summary", row["problem_summary"], key=f"summary_{index}")
                categories = [item.value for item in Category]
                row["category"] = st.selectbox("Category", categories, index=categories.index(row["category"]), key=f"category_{index}")
                st.markdown("**Linked evidence**")
                for evidence in row["evidence"]:
                    st.write(f"`{evidence['feedback_id']}` - {evidence['quote']}")
                row["acceptance_criteria"] = [line.strip() for line in st.text_area("Acceptance criteria - one per line", "\n".join(row["acceptance_criteria"]), key=f"criteria_{index}").splitlines() if line.strip()]
                row["missing_information"] = [line.strip() for line in st.text_area("Missing information - one per line", "\n".join(row["missing_information"]), key=f"missing_{index}").splitlines() if line.strip()]
                reviewed.append(st.checkbox("I reviewed this draft", key=f"reviewed_{index}"))
                st.caption("Status: draft - human review required. Export does not create a ticket in another system.")
        st.session_state.draft_rows = drafts
        if st.session_state.get("unassigned_ids"):
            st.warning("Not grouped; review manually: " + ", ".join(st.session_state.unassigned_ids))
        payload = {"tickets": drafts, "unassigned_feedback_ids": st.session_state.get("unassigned_ids", []), "status": "draft - human review required"}
        all_reviewed = len(reviewed) == len(drafts) and all(reviewed)
        if not all_reviewed:
            st.info("Review each draft above to enable export.")
        st.download_button("Download reviewed drafts as JSON", json.dumps(payload, indent=2, ensure_ascii=False), file_name="feedback_ticket_drafts.json", mime="application/json", width="stretch", disabled=not all_reviewed)
        st.download_button("Download ticket summary as CSV", csv_bytes(drafts), file_name="feedback_ticket_drafts.csv", mime="text/csv", width="stretch", disabled=not all_reviewed)
    else:
        st.info("Generate drafts to see grouped issues, source evidence, acceptance criteria, and clarification questions here.")

with st.expander("How this prototype handles evidence"):
    st.markdown("""
- Each feedback record needs a unique source ID and text.
- LLM output must match a structured schema and pass Pydantic validation.
- Every input ID must be attached to exactly one ticket or marked unassigned.
- Evidence quotes must match the original source text exactly.
- The rules baseline is labeled separately from LLM output.
- A human reviews and edits drafts before exporting them.
""")
