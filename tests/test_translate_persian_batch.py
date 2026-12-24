import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "translate_persian_batch.py"
spec = importlib.util.spec_from_file_location("translate_persian_batch", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


# Recovery coverage: an interrupted final JSONL line must never poison the next resume.\nclass TranslationWorkerTests(unittest.TestCase):
    def task(self, task_id="sense-1"):
        return {"task_id": task_id, "headword": "bank", "part_of_speech": "noun",
                "sense_index": 1, "source_glosses": ["financial institution"],
                "source_tags": [], "source_categories": [],
                "source_examples": [{"text": "She went to the bank.", "translation": None}]}

    def test_prompt_contains_sense_context(self):
        self.assertIn("financial institution", module.build_prompt(self.task()))

    def test_api_response_shape(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"choices":[{"message":{"content":"\u0645\u0624\u0633\u0633\u0647 \u0645\u0627\u0644\u06cc"}}]}'
        with patch.object(module.urllib.request, "urlopen", return_value=Response()):
            self.assertEqual(module.call_api("https://example.test/v1", "secret", "model",
                                             self.task(), 5, 80), "مؤسسه مالی")

    def test_repair_jsonl_tail_truncates_only_incomplete_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "drafts.jsonl"
            path.write_bytes(b'{"task_id":"ok"}\n{"task_id":"partial"')
            module.repair_jsonl_tail(path)
            self.assertEqual(path.read_bytes(), b'{"task_id":"ok"}\n')
            module.repair_jsonl_tail(path)
            self.assertEqual(path.read_bytes(), b'{"task_id":"ok"}\n')

    def test_repair_jsonl_tail_handles_file_without_complete_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "drafts.jsonl"
            path.write_bytes(b'{"partial":')
            module.repair_jsonl_tail(path)
            self.assertEqual(path.read_bytes(), b'')

    def test_disk_index_detects_duplicate_queue_and_output_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            q, out = root / "queue.jsonl", root / "out.jsonl"
            q.write_text(json.dumps(self.task()) + "\n" + json.dumps(self.task()) + "\n", encoding="utf-8")
            import sqlite3
            with sqlite3.connect(root / "test.sqlite3") as db:
                with self.assertRaisesRegex(ValueError, "duplicate task_id"):
                    module.load_database(db, q, out)

    def test_resume_indexes_existing_output_and_rejects_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            q, out = root / "queue.jsonl", root / "out.jsonl"
            q.write_text(json.dumps(self.task()) + "\n" + json.dumps(self.task("sense-2")) + "\n", encoding="utf-8")
            out.write_text(json.dumps({"task_id": "sense-1"}) + "\n", encoding="utf-8")
            import sqlite3
            with sqlite3.connect(root / "test.sqlite3") as db:
                self.assertEqual(module.load_database(db, q, out), (2, 1))
            out.write_text(json.dumps({"task_id": "not-in-queue"}) + "\n", encoding="utf-8")
            with sqlite3.connect(root / "test2.sqlite3") as db:
                with self.assertRaisesRegex(ValueError, "unknown task_id"):
                    module.load_database(db, q, out)

    def test_cli_requires_credential_before_creating_output_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            q = root / "queue.jsonl"
            q.write_text(json.dumps(self.task()) + "\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True), patch.object(
                __import__("sys"), "argv",
                ["worker", "--queue", str(q), "--output", str(root / "out.jsonl")]
            ):
                with self.assertRaises(SystemExit) as exc:
                    module.main()
                self.assertEqual(exc.exception.code, 2)
                self.assertFalse((root / "out.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
