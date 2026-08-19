import sqlite3
import tempfile
import unittest
from pathlib import Path

from db import get_encounter_by_id, initialize, save_encounter
from knowledge import expand_synonyms, get_conditions, load_knowledge
from triage import assess, detect_red_flags, diagnose_from_text, knowledge_info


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

    def test_free_text_symptoms_can_trigger_diagnosis(self):
        diagnosis = diagnose_from_text("cough sore throat runny nose")
        self.assertIsNotNone(diagnosis)
        self.assertIn("respiratory", diagnosis["condition"].lower())

    def test_diagnosis_includes_care_measures(self):
        diagnosis = diagnose_from_text("fever headache body aches")
        self.assertIsNotNone(diagnosis)
        self.assertTrue(len(diagnosis["care_measures"]) > 20)

    def test_synonym_expansion(self):
        expanded = expand_synonyms("can't breathe and high fever")
        self.assertIn("difficulty breathing", expanded)

    def test_synonym_triggers_diagnosis(self):
        diagnosis = diagnose_from_text("can't breathe and coughing")
        self.assertIsNotNone(diagnosis)
        self.assertEqual(diagnosis["urgency"], "EMERGENCY")

    def test_malaria_diagnosis(self):
        diagnosis = diagnose_from_text("fever chills sweating headache body ache")
        self.assertIsNotNone(diagnosis)
        self.assertIn("malaria", diagnosis["condition"].lower())

    def test_who_danger_sign_emergency(self):
        diagnosis = diagnose_from_text("child is lethargic and not responding")
        self.assertEqual(diagnosis["urgency"], "EMERGENCY")

    def test_knowledge_base_loaded(self):
        info = knowledge_info()
        self.assertGreater(info["condition_count"], 20)
        self.assertGreater(info["danger_sign_count"], 10)

    def test_detect_red_flags_from_synonym(self):
        flags = detect_red_flags("patient passed out")
        self.assertIn("unconscious", flags)

    def test_result_includes_description(self):
        result = assess({}, [], free_text="fever cough sore throat")
        self.assertIsNotNone(result.description)
        self.assertIsNotNone(result.condition)

    def test_snake_bite_emergency(self):
        diagnosis = diagnose_from_text("snake bite on leg with swelling")
        self.assertEqual(diagnosis["urgency"], "EMERGENCY")

    def test_pregnancy_complication(self):
        diagnosis = diagnose_from_text("pregnant woman with bleeding and abdominal pain")
        self.assertEqual(diagnosis["urgency"], "EMERGENCY")


class DBTests(unittest.TestCase):
    def test_save_encounter_records_facility_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db = Path(tmpdir) / "test.db"
            initialize(db)
            encounter_id = save_encounter(db, {
                "patient_name": "Test Patient",
                "facility_name": "Kitale Health Centre",
                "recorded_by": "Nurse Achieng",
                "age": 19,
                "pregnant": 0,
                "height_cm": "165.5",
                "weight_kg": "62.5",
                "temperature": "36.8",
                "pulse": "88",
                "systolic": "110",
                "oxygen": "99",
                "symptoms": "none",
                "symptoms_text": "none",
                "likely_condition": "",
                "diagnosis_description": "",
                "care_measures": "",
                "matched_terms": "",
                "triage_level": "ROUTINE",
                "action": "Observe",
                "reasons": "",
                "notes": ""
            })
            row = get_encounter_by_id(db, encounter_id)
            self.assertEqual(row["facility_name"], "Kitale Health Centre")
            self.assertEqual(row["recorded_by"], "Nurse Achieng")
            self.assertEqual(row["patient_reference"], "Test Patient")
            self.assertEqual(row["height_cm"], "165.5")
            self.assertEqual(row["weight_kg"], "62.5")


class KnowledgeTests(unittest.TestCase):
    def test_knowledge_json_valid(self):
        kb = load_knowledge()
        self.assertIn("conditions", kb)
        self.assertIn("danger_signs", kb)
        self.assertIn("sources", kb)

    def test_all_conditions_have_required_fields(self):
        for entry in get_conditions():
            self.assertIn("id", entry)
            self.assertIn("keywords", entry)
            self.assertIn("condition", entry)
            self.assertIn("description", entry)
            self.assertIn("care_measures", entry)
            self.assertIn("urgency", entry)


if __name__ == "__main__":
    unittest.main()
