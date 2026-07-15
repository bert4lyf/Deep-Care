import unittest
from triage import assess


class TriageTests(unittest.TestCase):
    def test_red_flag_is_emergency(self):
        result = assess({}, ["difficulty_breathing"])
        self.assertEqual(result.level, "EMERGENCY")

    def test_low_oxygen_is_emergency(self):
        result = assess({"oxygen": "88"}, [])
        self.assertEqual(result.level, "EMERGENCY")

    def test_normal_observations_are_routine(self):
        result = assess({"temperature": "36.7", "pulse": "72", "systolic": "120", "oxygen": "98"}, [])
        self.assertEqual(result.level, "ROUTINE")
