import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "ingest_vocabulary.py"
spec = importlib.util.spec_from_file_location("ingest_vocabulary", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class IngestionTests(unittest.TestCase):
    def test_normalization_uses_nfkc_casefold_and_whitespace(self):
        self.assertEqual(module.norm("  ＨＥＬＬＯ   World "), "hello world")

    def test_ids_are_stable_and_opaque(self):
        first = module.stable_id("entry", "en", "default", "example")
        second = module.stable_id("entry", "en", "default", "EXAMPLE")
        self.assertEqual(first, second)
        self.assertNotIn("example", first)

    def test_record_has_all_twenty_groups_and_no_fabricated_pronunciation(self):
        row = {
            "headword": "sample", "part_of_speech": "noun",
            "definition": "A short source-backed definition for a test entry.",
            "fa_translation": "نمونه", "source_id": "src-test",
            "source_type": "dictionary", "source_title": "Test dictionary",
            "source_url": "https://example.org/sample", "source_publisher": "Test"
        }
        record = module.make_record(row, "en", "2026-12-24T00:00:00Z")
        self.assertEqual(len(record["vocabulary_dossier"]["groups"]), 20)
        self.assertTrue(all(g["status"] == "not_researched" for g in record["vocabulary_dossier"]["groups"]))
        self.assertNotIn("pronunciations", record["details"])
        self.assertEqual(record["primary"]["senses"][0]["countability"], "unknown")
        self.assertEqual(record["lifecycle_status"], "draft")


if __name__ == "__main__":
    unittest.main()
