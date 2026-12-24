import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "prepare_wiktextract_review.py"
spec = importlib.util.spec_from_file_location("prepare_wiktextract_review", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def candidate(word="run", pos="verb", etymology_number=1, gloss="Move quickly"):
    return {
        "record_type": "wiktextract_lexical_candidate",
        "headword": word,
        "normalized_headword": module.norm(word),
        "language_code": "en",
        "part_of_speech": pos,
        "wiktionary_pos": pos,
        "source_edition": "enwiktionary",
        "etymology_number": etymology_number,
        "source_page": "https://en.wiktionary.org/wiki/run",
        "source_dataset": "Wiktionary via Wiktextract / Kaikki.org",
        "source_dataset_url": "https://kaikki.org/dictionary/rawdata.html",
        "source_license": "CC BY-SA 4.0",
        "attribution_notice": "Attribution required",
        "source_revision": 123,
        "senses": [{"glosses": [gloss], "tags": [], "examples": [{"text": "They run."}]}],
        "pronunciations": [{"ipa": "/rʌn/"}],
        "forms": [{"form": "ran", "tags": ["past"]}],
        "relations": {"synonyms": ["race"]},
        "etymology": "Test etymology",
    }


class ReviewPreparationTests(unittest.TestCase):
    def test_merges_same_lexical_identity_and_deduplicates_senses(self):
        one, two = candidate(), candidate()
        two["source_revision"] = 124
        group = module.make_group([one, two])
        self.assertEqual(group["metrics"]["source_rows_merged"], 2)
        self.assertEqual(group["metrics"]["distinct_senses"], 1)
        self.assertEqual(len(group["translation_tasks"]), 1)
        self.assertIsNone(group["translation_tasks"][0]["persian_translation"])
        self.assertEqual(group["canonical_promotion"], "blocked")

    def test_does_not_merge_pos_or_etymology(self):
        rows = [candidate(), candidate(pos="noun"), candidate(etymology_number=2)]
        keys = {module.lexical_key(row) for row in rows}
        self.assertEqual(len(keys), 3)

    def test_priority_is_not_frequency(self):
        group = module.make_group([candidate()])
        self.assertEqual(group["metrics"]["score_kind"], "editorial_triage_heuristic_not_frequency")
        self.assertIn("evidence_coverage_score", group["metrics"])

    def test_cli_writes_grouped_review_and_summary(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output, summary = root / "in.jsonl", root / "out.jsonl", root / "summary.json"
            source.write_text(json.dumps(candidate()) + "\\n" + json.dumps(candidate()) + "\\n", encoding="utf-8")
            import subprocess, sys
            result = subprocess.run([sys.executable, str(MODULE_PATH), "--input", str(source),
                                     "--output", str(output), "--summary", str(summary)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["metrics"]["source_rows_merged"], 2)
            self.assertEqual(json.loads(summary.read_text(encoding="utf-8"))["canonical_records_created"], 0)


if __name__ == "__main__":
    unittest.main()
