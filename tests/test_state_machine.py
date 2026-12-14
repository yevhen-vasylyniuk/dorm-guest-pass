"""Машина станів GuestPass: діаграма й таблиця станів і подій з ЛР №3."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from guest_passes import CLOSING_TIME, END_OF_VISIT_DATE, TRANSITIONS, NotAllowed, next_state

STATES = ["Issued", "CheckedIn", "CheckedOut", "Cancelled", "Expired"]
EVENTS = ["checkIn", "checkOut", "cancel", CLOSING_TIME, END_OF_VISIT_DATE]


class StateMachineTest(unittest.TestCase):
    def test_every_arrow_of_the_diagram(self):
        self.assertEqual(next_state("Issued", "checkIn"), "CheckedIn")
        self.assertEqual(next_state("Issued", "cancel"), "Cancelled")
        self.assertEqual(next_state("Issued", END_OF_VISIT_DATE), "Expired")
        self.assertEqual(next_state("CheckedIn", CLOSING_TIME), "CheckedIn")  # F1
        self.assertEqual(next_state("CheckedIn", "checkOut"), "CheckedOut")

    def test_ignored_events_change_nothing(self):
        self.assertEqual(next_state("Issued", CLOSING_TIME), "Issued")
        self.assertEqual(next_state("CheckedIn", END_OF_VISIT_DATE), "CheckedIn")  # F4

    def test_cancelled_pass_cannot_be_checked_in(self):  # F2
        with self.assertRaises(NotAllowed):
            next_state("Cancelled", "checkIn")

    def test_pass_is_for_one_entry(self):  # F3, BR-8
        with self.assertRaises(NotAllowed):
            next_state("CheckedOut", "checkIn")

    def test_every_other_pair_is_rejected(self):
        self.assertEqual(len(TRANSITIONS), 7)  # 5 стрілок діаграми і 2 клітинки ignore
        for state in STATES:
            for event in EVENTS:
                if (state, event) not in TRANSITIONS:
                    with self.subTest(state=state, event=event), self.assertRaises(NotAllowed):
                        next_state(state, event)


if __name__ == "__main__":
    unittest.main()
