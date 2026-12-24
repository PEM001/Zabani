import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "validate_persian_translations.py"
spec = importlib.util.spec_from_file_location("validate_persian_translations", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def queue_item():
    return {"task_id": "t-1", "headword": "run", "sense_index": 1,
            "source_glosses": ["move quickly"], "translation": None,
            "translation_status": "needs_translation", "review_status": "not_started",
            "canonical_promotion": "blocked"}


class TranslationValidationTests(unittest.TestCase):
    def valid(self):
        return {"task_id": "t-1", "translation": "سریع حرکت کردن",
                "translation_status": "pending_review", "review_status": "pending_review",
                "translator": "translator-1", "reviewer": None}

    def test_valid_translation_is_accepted_for_review(self):
        self.assertEqual(module.validate_submission(self.valid(), queue_item()), [])

    def test_approval_requires_reviewer_and_matching_statuses(self):
        row = self.valid()
        row.update(translation_status="approved", review_status="approved")
        self.assertIn("approval_requires_reviewer",
                      module.validate_submission(row, queue_item()))
        row["reviewer"] = "reviewer-1"
        self.assertEqual(module.validate_submission(row, queue_item()), [])

    def test_rejects_missing_persian_and_source_gloss_copy(self):
        row = self.valid()
        row["translation"] = "move quickly"
        errors = module.validate_submission(row, queue_item())
        self.assertIn("translation_has_no_persian_script", errors)
        self.assertIn("translation_copies_source_gloss", errors)

    def test_cli_writes_report_and_keeps_canonical_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "queue.jsonl").write_text(json.dumps(queue_item()) + "\n", encoding="utf-8")
            (root / "submissions.jsonl").write_text(json.dumps(self.valid(), ensure_ascii=False) + "\n", encoding="utf-8")
            result = subprocess.run([
                sys.executable, str(MODULE_PATH), "--queue", str(root / "queue.jsonl"),
                "--submissions", str(root / "submissions.jsonl"), "--output", str(root / "out.jsonl"),
                "--report", str(root / "report.json")
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            item = json.loads((root / "out.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(item["canonical_promotion"], "blocked")
            report = json.loads((root / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["accepted_submissions"], 1)
            self.assertEqual(report["canonical_records_created"], 0)


if __name__ == "__main__":
    unittest.main()
