import importlib.util
import json
import subprocess
import sys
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


    def test_checkpoint_resume_appends_without_duplicates_and_truncates_uncommitted_tail(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.jsonl"
            output = root / "candidates.jsonl"
            checkpoint = root / "checkpoint.json"
            first = self.sample()
            second = self.sample()
            second["word"] = "samples"
            source.write_text(
                json.dumps(first) + "\\n" + json.dumps(second) + "\\n",
                encoding="utf-8",
            )
            first_candidate = module.make_candidate(first, "enwiktionary")
            committed = json.dumps(first_candidate, ensure_ascii=False, separators=(",", ":")) + "\\n"
            output.write_text(committed + '{"uncommitted":true}\\n', encoding="utf-8")
            config = {
                "edition": "enwiktionary",
                "wanted_words": [],
                "limit": 0,
                "source": module._source_identity(source),
            }
            checkpoint.write_text(json.dumps({
                "checkpoint_version": 1,
                "config": config,
                "scanned_rows": 1,
                "candidate_records": 1,
                "output_bytes": len(committed.encode("utf-8")),
                "completed": False,
            }), encoding="utf-8")
            result = subprocess.run([
                sys.executable, str(MODULE_PATH),
                "--input", str(source), "--output", str(output),
                "--checkpoint", str(checkpoint), "--resume",
                "--checkpoint-every", "1",
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            state = json.loads(checkpoint.read_text(encoding="utf-8"))
            self.assertEqual([row["headword"] for row in rows], ["sample", "samples"])
            self.assertEqual(state["scanned_rows"], 2)
            self.assertEqual(state["candidate_records"], 2)
            self.assertTrue(state["completed"])
            self.assertIn('"completed": true', result.stdout)


if __name__ == "__main__":
    unittest.main()
