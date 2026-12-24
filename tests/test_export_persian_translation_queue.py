import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "export_persian_translation_queue.py"
spec = importlib.util.spec_from_file_location("export_persian_translation_queue", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def package():
    sense = {"glosses": ["move quickly"], "tags": ["intransitive"], "categories": [],
             "examples": [{"text": "They run."}]}
    return {
        "record_type": "wiktextract_grouped_review_package",
        "candidate_id": "abc123", "headword": "run", "normalized_headword": "run",
        "part_of_speech": "verb", "source_edition": "enwiktionary",
        "source_pages": ["https://en.wiktionary.org/wiki/run"],
        "source_records": [{"source_license": "CC BY-SA 4.0"}],
        "source_license_review": "required_before_redistribution_or_canonical_promotion",
        "senses": [sense],
        "translation_tasks": [{"task_id": "task-1", "sense_index": 1,
                               "source_glosses": ["move quickly"], "source_tags": ["intransitive"],
                               "persian_translation": None, "status": "needs_translation"}],
        "metrics": {"evidence_coverage_score": 5},
    }

class TranslationQueueTests(unittest.TestCase):
    def test_task_is_sense_linked_and_untranslated(self):
        task = module.make_tasks(package())[0]
        self.assertEqual(task["source_glosses"], ["move quickly"])
        self.assertEqual(task["source_examples"][0]["text"], "They run.")
        self.assertIsNone(task["translation"])
        self.assertEqual(task["translation_status"], "needs_translation")
        self.assertEqual(task["canonical_promotion"], "blocked")

    def test_cli_exports_jsonl_tsv_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "in.jsonl"
            src.write_text(json.dumps(package(), ensure_ascii=False) + "\n", encoding="utf-8")
            cmd = [sys.executable, str(MODULE_PATH), "--input", str(src),
                   "--jsonl", str(root / "tasks.jsonl"), "--tsv", str(root / "tasks.tsv"),
                   "--manifest", str(root / "manifest.json"), "--tasks-per-batch", "1"]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["translation_tasks_exported"], 1)
            row = json.loads((root / "tasks.jsonl").read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(row["batch_number"], 1)
            self.assertIsNone(row["translation"])
            self.assertIn("source_examples", (root / "tasks.tsv").read_text(encoding="utf-8"))

    def test_rejects_mismatched_sense_and_task_counts(self):
        value = package()
        value["translation_tasks"] = []
        with self.assertRaises(ValueError):
            module.make_tasks(value)

if __name__ == "__main__":
    unittest.main()
