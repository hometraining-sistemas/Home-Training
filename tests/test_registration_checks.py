import unittest
from datetime import date

from lib.registration_checks import multiple_blocks

DAY = date(2026, 11, 13)


def entry(session, **changes):
    return dict(day=DAY, identity='juan', session_id=session, block='Bloque ' + session,
                name='Juan Pérez', **changes)


class MultipleBlocksTests(unittest.TestCase):
    def test_two_blocks_in_same_pasted_text(self):
        result = multiple_blocks([], [entry('A'), entry('B')])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['blocks'], ['Bloque A', 'Bloque B'])

    def test_previous_import_is_compared_with_new_list(self):
        self.assertEqual(len(multiple_blocks([entry('A')], [entry('B')])), 1)

    def test_repeated_list_still_warns_if_both_bookings_already_exist(self):
        self.assertEqual(len(multiple_blocks([entry('A'), entry('B')], [entry('B')])), 1)

    def test_same_block_repeated_is_not_a_multiple_booking(self):
        self.assertEqual(multiple_blocks([entry('A')], [entry('A'), entry('A')]), [])

    def test_different_days_are_separate(self):
        other = {**entry('B'), 'day': date(2026, 11, 14)}
        self.assertEqual(multiple_blocks([entry('A')], [other]), [])

    def test_cancelled_and_unrelated_people_are_ignored(self):
        self.assertEqual(multiple_blocks([entry('A', status='cancelled')], [entry('B')]), [])
        self.assertEqual(multiple_blocks([entry('A'), entry('B')], [{**entry('C'), 'identity': 'ana'}]), [])
