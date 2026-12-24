import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "import_wiktextract.py"
spec = importlib.util.spec_from_file_location("import_wiktextract", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class WiktextractAdapterTests(unittest.TestCase):
    def sample(self):
        return {
            "word": "sample", "lang": "English", "lang_code": "en", "pos": "noun",
            "senses": [{"glosses": ["A representative part"], "tags": ["countable"],
                        "examples": [{"text": "This is a sample."}]}],
            "sounds": [{"ipa": "/ˈsɑːm.pəl/", "tags": ["US"]}],
            "forms": [{"form": "samples", "tags": ["plural"]}],
            "synonyms": [{"word": "specimen"}],
            "etymology_text": "Test etymology."
        }

    def test_extracts_source_fields_and_keeps_translation_unreviewed(self):
        item = module.make_candidate(self.sample(), "enwiktionary")
        self.assertEqual(item["headword"], "sample")
        self.assertEqual(item["senses"][0]["glosses"], ["A representative part"])
        self.assertEqual(item["pronunciations"][0]["ipa"], "/ˈsɑːm.pəl/")
        self.assertEqual(item["forms"][0]["form"], "samples")
        self.assertEqual(item["relations"]["synonyms"], ["specimen"])
        self.assertEqual(item["persian_translation_status"], "missing_requires_translation_and_review")
        self.assertIn("CC BY-SA 4.0", item["source_license"])

    def test_rejects_non_english_and_missing_gloss(self):
        self.assertIsNone(module.make_candidate({"word": "bonjour", "lang_code": "fr", "pos": "noun"}, "en"))
        row = self.sample()
        row["senses"] = [{"glosses": []}]
        self.assertIsNone(module.make_candidate(row, "en"))

    def test_streams_jsonl(self):
        with tempfile.TemporaryDirectory() as temp:
            src = Path(temp) / "in.jsonl"
            src.write_text(json.dumps(self.sample()) + "\n", encoding="utf-8")
            rows = list(module.iter_rows(src))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["word"], "sample")


if __name__ == "__main__":
    unittest.main()
