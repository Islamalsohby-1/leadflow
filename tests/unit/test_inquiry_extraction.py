import unittest

from app.core.exceptions import InvalidInquiryInputError
from app.models.inquiry import Provenance
from app.services.extraction_service import extract_inquiry


class InquiryExtractionTests(unittest.TestCase):
    def test_complete_inquiry(self):
        result = extract_inquiry(
            "My name is Ahmed Hassan. I run NileTech, an e-commerce company in Cairo. "
            "I need an AI chatbot for customer support. Our budget is $500 monthly. "
            "We need it urgently."
        )

        self.assertEqual(result.customer_name.value, "Ahmed Hassan")
        self.assertEqual(result.company.value, "NileTech")
        self.assertEqual(result.location.value, "Cairo")
        self.assertEqual(result.industry.value, "e-commerce")
        self.assertEqual(result.requested_service.value, "AI chatbot")
        self.assertEqual(result.budget.value.minimum, 500)
        self.assertEqual(result.budget.value.currency, "USD")
        self.assertEqual(result.urgency.value, "high")

    def test_incomplete_inquiry_has_unknown_fields(self):
        result = extract_inquiry(
            "Hello, I'm looking for a CRM solution for my sales team. Can you send me pricing?"
        )

        self.assertEqual(result.requested_service.value, "CRM solution")
        self.assertEqual(result.customer_name.provenance, Provenance.UNKNOWN)
        self.assertEqual(result.location.provenance, Provenance.UNKNOWN)
        self.assertEqual(result.budget.provenance, Provenance.UNKNOWN)

    def test_ambiguous_budget_is_preserved(self):
        result = extract_inquiry(
            "We need automation for our company. Around 20 employees. "
            "Not sure about the budget yet. Contact me next month."
        )

        self.assertIn("budget", result.ambiguous)
        self.assertTrue(result.budget.value.uncertain)
        self.assertEqual(result.urgency.value, "low")

    def test_messy_inquiry_extracts_phone_and_location(self):
        result = extract_inquiry(
            "hi im mohamed from alexandria need chatbot for my shop budget maybe 200-300 dollars call me 01012345678 asap"
        )

        self.assertEqual(result.customer_name.value, "Mohamed")
        self.assertEqual(result.location.value, "Alexandria")
        self.assertEqual(result.phones, ("01012345678",))
        self.assertEqual(result.urgency.value, "high")

    def test_invalid_email_is_reported_and_not_accepted(self):
        result = extract_inquiry("My email is name@example, and I need a CRM.")

        self.assertEqual(result.email.provenance, Provenance.UNKNOWN)
        self.assertTrue(result.issues)

    def test_multiple_phone_numbers_are_returned(self):
        result = extract_inquiry("Call 01012345678 or +20 11 1234 5678.")

        self.assertGreaterEqual(len(result.phones), 2)

    def test_unexpected_input_type_raises_custom_exception(self):
        with self.assertRaises(InvalidInquiryInputError):
            extract_inquiry(["not", "text"])


if __name__ == "__main__":
    unittest.main()
