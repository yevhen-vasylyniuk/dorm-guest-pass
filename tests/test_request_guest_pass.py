"""UC1 Request Guest Pass: основний сценарій, розширення і бізнес-правила."""
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import db
from guest_passes import InvalidData, NotAllowed, NotResident, get_guest_pass, request_guest_pass

NOON = datetime(2026, 12, 14, 12, 0)


class RequestGuestPassTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        db.create(self.path)
        self.db = self.open()

    def open(self):
        connection = db.connect(self.path)
        self.addCleanup(connection.close)
        return connection

    def request(self, connection=None, resident_id=1, name="Олег Гість", phone="+380000000010",
                document_number="001234567", visit_date="2026-12-15", now=NOON):
        return request_guest_pass(connection or self.db, resident_id, name, phone,
                                  document_number, visit_date, now)

    def count(self, table):
        return self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def test_pass_and_sms_are_stored(self):
        issued = self.request()
        self.assertEqual(issued["status"], "Issued")
        self.assertRegex(issued["passCode"], r"^[0-9]{6}$")
        self.assertEqual(get_guest_pass(self.open(), issued["id"]), issued)  # нове з'єднання з базою
        sms = self.db.execute("SELECT * FROM sms_outbox").fetchone()
        self.assertEqual(sms["phone"], "+380000000010")
        self.assertIn(issued["passCode"], sms["message"])
        self.assertIsNone(sms["sent_at"])

    def test_1a_wrong_field_is_named(self):
        for field, wrong in [("name", {"name": "  "}), ("phone", {"phone": "12345"}),
                             ("documentNumber", {"document_number": None})]:
            with self.subTest(field=field), self.assertRaises(InvalidData) as refusal:
                self.request(**wrong)
            self.assertEqual(refusal.exception.details["field"], field)
        self.assertEqual(self.count("guest_passes"), 0)

    def test_2a_date_outside_the_allowed_days(self):
        for visit_date in ["2026-12-13", "2026-12-22", "", "завтра"]:
            with self.subTest(visit_date=visit_date), self.assertRaises(InvalidData) as refusal:
                self.request(visit_date=visit_date)
            self.assertEqual(refusal.exception.details["allowedDates"],
                             {"from": "2026-12-14", "to": "2026-12-21"})
        self.assertEqual(self.count("guest_passes"), 0)

    def test_first_and_last_allowed_day(self):
        self.request(visit_date="2026-12-14")
        self.request(visit_date="2026-12-21")
        self.assertEqual(self.count("guest_passes"), 2)

    def test_2a_today_only_before_22(self):  # F5
        self.request(visit_date="2026-12-14", now=datetime(2026, 12, 14, 21, 59))
        with self.assertRaises(InvalidData):
            self.request(visit_date="2026-12-14", now=datetime(2026, 12, 14, 22, 0))

    def test_3a_third_active_pass_is_refused(self):
        first, second = self.request(), self.request(visit_date="2026-12-16")
        with self.assertRaises(NotAllowed) as refusal:
            self.request(document_number="009999999")
        self.assertEqual(refusal.exception.details["activePasses"], [first, second])
        self.assertEqual(self.count("guest_passes"), 2)
        self.assertEqual(self.count("guests"), 1)
        self.assertEqual(self.count("sms_outbox"), 2)

    def test_two_requests_at_the_same_moment(self):  # BR-1
        self.request()
        start, results = threading.Barrier(2), []

        def resident():
            connection = db.connect(self.path)
            start.wait()
            try:
                results.append(self.request(connection)["status"])
            except NotAllowed:
                results.append("refused")
            finally:
                connection.close()

        threads = [threading.Thread(target=resident) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(results), ["Issued", "refused"])
        self.assertEqual(self.count("guest_passes"), 2)

    def test_unused_passes_expire_and_free_the_limit(self):  # BR-4
        old = [self.request()["id"], self.request()["id"]]
        self.request(visit_date="2026-12-17", now=datetime(2026, 12, 16, 12, 0))
        self.assertEqual([get_guest_pass(self.db, i)["status"] for i in old], ["Expired", "Expired"])

    def test_guest_who_is_still_inside_does_not_expire(self):  # F4
        inside = self.request()["id"]
        self.db.execute("UPDATE guest_passes SET status = 'CheckedIn',"
                        " checked_in_at = '2026-12-15T18:00:00', checked_in_by = 1 WHERE id = ?", (inside,))
        self.request(visit_date="2026-12-17", now=datetime(2026, 12, 16, 12, 0))
        self.assertEqual(get_guest_pass(self.db, inside)["status"], "CheckedIn")

    def test_known_guest_is_updated_not_duplicated(self):  # крок 4
        self.request()
        self.request(resident_id=2, name="Олег Новий", document_number="001 234 567")
        self.assertEqual(self.count("guests"), 1)
        self.assertEqual(self.db.execute("SELECT name FROM guests").fetchone()["name"], "Олег Новий")

    def test_only_a_resident_with_a_room(self):  # передумова
        for resident_id in (3, 99):
            with self.subTest(resident_id=resident_id), self.assertRaises(NotResident):
                self.request(resident_id=resident_id)

    def test_database_guards_its_own_rules(self):  # ERD, ЛР №2
        self.request()
        for change in ["guest_id = 99", "status = 'Lost'", "status = 'CheckedIn'"]:
            with self.subTest(change=change), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(f"UPDATE guest_passes SET {change}")


if __name__ == "__main__":
    unittest.main()
