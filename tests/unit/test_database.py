import json
import tempfile
import unittest
from pathlib import Path

from app.database.connection import (
    count_inquiries,
    initialize_database,
    list_inquiries,
    save_inquiry,
)


class InquiryDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_directory.name) / "test.db"
        initialize_database(self.database_path)

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_save_and_list_inquiry(self):
        inquiry_id = save_inquiry(
            "I need a CRM.",
            json.dumps({"requested_service": {"value": "CRM solution"}}),
            self.database_path,
        )

        inquiries = list_inquiries(database_path=self.database_path)

        self.assertEqual(inquiry_id, 1)
        self.assertEqual(count_inquiries(self.database_path), 1)
        self.assertEqual(inquiries[0]["id"], 1)
        self.assertEqual(inquiries[0]["original_message"], "I need a CRM.")
        self.assertEqual(
            json.loads(inquiries[0]["extraction"])["requested_service"]["value"],
            "CRM solution",
        )

    def test_records_survive_new_connection(self):
        save_inquiry("Hello", "{}", self.database_path)

        inquiries = list_inquiries(database_path=self.database_path)

        self.assertEqual(len(inquiries), 1)


if __name__ == "__main__":
    unittest.main()
