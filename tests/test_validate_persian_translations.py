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


def queue_item(task_id="sense-1"):
    return {"task_id": task_id, "source_glosses": ["financial institution"], "headword": "bank"}


class TranslationValidatorTests(unittest.TestCase):
    def valid(self, task_id="sense-1"):
        return {"task_id": task_id, "translation": "مؤسسه مالی",
                "translation_status": "pending_review", "review_status": "pending_review",
                "translator": "human:test", "reviewer": None}

    def test_rejects_verbatim_gloss_and_requires_review_metadata(self):
        errors = module.validate_submission(
            {"task_id": "sense-1", "translation": "financial institution",
             "translation_status": "draft", "translator": "human:test"},
            queue_item()
        )
        self.assertIn("translation_has_no_persian_script", errors)
        self.assertIn("translation_copies_source_gloss", errors)

    def test_disk_backed_cli_writes_report_and_keeps_canonical_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "queue.jsonl").write_text(
                json.dumps(queue_item()) + "\n" + json.dumps(queue_item("sense-2")) + "\n",
                encoding="utf-8")
            (root / "submissions.jsonl").write_text(
                json.dumps(self.valid(), ensure_ascii=False) + "\n", encoding="utf-8")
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
            self.assertEqual(report["unsubmitted_tasks"], 1)
            self.assertEqual(report["canonical_records_created"], 0)
            self.assertIn("disk_backed", report["processing"])

    def test_rejects_duplicate_queue_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "queue.jsonl").write_text(
                json.dumps(queue_item()) + "\n" + json.dumps(queue_item()) + "\n", encoding="utf-8")
            (root / "submissions.jsonl").write_text("", encoding="utf-8")
            result = subprocess.run([
                sys.executable, str(MODULE_PATH), "--queue", str(root / "queue.jsonl"),
                "--submissions", str(root / "submissions.jsonl"), "--output", str(root / "out.jsonl"),
                "--report", str(root / "report.json")
            ], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("duplicate task_id", result.stderr)


if __name__ == "__main__":
    unittest.main()
