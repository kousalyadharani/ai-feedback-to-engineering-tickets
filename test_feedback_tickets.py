import unittest
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from feedback_tickets import (
    Category,
    EvidenceQuote,
    TicketBundle,
    TicketDraft,
    classify,
    generate_tickets,
    validate_bundle_against_sources,
    validate_feedback,
)
from evaluate_feedback import score


class FeedbackTicketTests(unittest.TestCase):
    def test_rules_group_feedback_and_preserve_source_text(self):
        rows = [
            {"id": "A", "text": "The invoice has a duplicate charge"},
            {"id": "B", "text": "I see a duplicate invoice charge"},
            {"id": "C", "text": "The save button is confusing"},
        ]
        bundle = generate_tickets(rows, mode="rules")
        billing = next(ticket for ticket in bundle.tickets if ticket.category == Category.BILLING)
        self.assertEqual(billing.source_ids, ["A", "B"])
        self.assertEqual([quote.quote for quote in billing.evidence], [rows[0]["text"], rows[1]["text"]])

    def test_duplicate_feedback_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_feedback([{"id": "same", "text": "one"}, {"id": "same", "text": "two"}])

    def test_overlapping_rules_abstain_to_other(self):
        self.assertEqual(classify("I cannot sign in because the page is slow"), Category.OTHER)

    def test_unknown_source_id_is_rejected(self):
        records = validate_feedback([{"id": "A", "text": "The invoice has a duplicate charge"}])
        bundle = TicketBundle(tickets=[TicketDraft(
            title="Investigate billing",
            problem_summary="A report mentions a billing issue.",
            category=Category.BILLING,
            source_ids=["MISSING"],
            evidence=[EvidenceQuote(feedback_id="MISSING", quote="The invoice has a duplicate charge")],
            acceptance_criteria=["Reproduce the report"],
            missing_information=[],
        )], unassigned_feedback_ids=[])
        with self.assertRaisesRegex(ValueError, "invented a feedback ID"):
            validate_bundle_against_sources(bundle, records)

    def test_non_verbatim_evidence_is_rejected(self):
        records = validate_feedback([{"id": "A", "text": "The invoice has a duplicate charge"}])
        bundle = TicketBundle(tickets=[TicketDraft(
            title="Investigate billing",
            problem_summary="A report mentions a billing issue.",
            category=Category.BILLING,
            source_ids=["A"],
            evidence=[EvidenceQuote(feedback_id="A", quote="The invoice has two duplicate charges")],
            acceptance_criteria=["Reproduce the report"],
            missing_information=[],
        )], unassigned_feedback_ids=[])
        with self.assertRaisesRegex(ValueError, "not verbatim"):
            validate_bundle_against_sources(bundle, records)

    def test_evaluation_metrics_match_hand_computed_example(self):
        result = score(["billing", "billing", "bug"], ["billing", "other", "bug"])
        self.assertEqual(result["accuracy"], 0.6667)
        self.assertEqual(result["macro_f1_over_gold_categories"], 0.8333)

    def test_llm_response_is_pydantic_validated_and_source_checked(self):
        rows = [{"id": "A", "text": "The invoice has a duplicate charge"}]
        response_text = json.dumps({
            "tickets": [{
                "title": "Investigate duplicate invoice charge",
                "problem_summary": "The report describes a possible duplicate invoice charge.",
                "category": "billing",
                "source_ids": ["A"],
                "evidence": [{"feedback_id": "A", "quote": rows[0]["text"]}],
                "acceptance_criteria": ["Confirm the charge appears once in the invoice."],
                "missing_information": [],
            }],
            "unassigned_feedback_ids": [],
        })
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}), patch("openai.OpenAI") as mock_openai:
            mock_openai.return_value.responses.create.return_value = SimpleNamespace(output_text=response_text)
            bundle = generate_tickets(rows, mode="llm")
        self.assertEqual(bundle.tickets[0].source_ids, ["A"])
        self.assertEqual(bundle.tickets[0].evidence[0].quote, rows[0]["text"])

    def test_streamlit_rules_workflow_requires_review_before_exports(self):
        app_path = Path(__file__).with_name("streamlit_app.py")
        app = AppTest.from_file(str(app_path)).run(timeout=30)
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.radio[0].value, "Rules baseline")

        app.button[0].click().run(timeout=30)
        self.assertEqual(len(app.exception), 0)
        self.assertEqual([(item.label, item.value) for item in app.metric], [
            ("Draft tickets", "6"),
            ("Linked reports", "6"),
            ("Generation", "Rules baseline"),
        ])

        exports = app.get("download_button")
        self.assertEqual(len(exports), 2)
        self.assertTrue(all(item.disabled for item in exports))

        for checkbox in app.checkbox:
            checkbox.set_value(True)
        app.run(timeout=30)
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(all(not item.disabled for item in app.get("download_button")))


if __name__ == "__main__":
    unittest.main()
