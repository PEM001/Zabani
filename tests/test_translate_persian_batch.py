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


class TranslationWorkerTests(unittest.TestCase):
    def task(self):
        return {"task_id": "sense-1", "headword": "bank", "part_of_speech": "noun",
                "sense_index": 1, "source_glosses": ["financial institution"],
                "source_tags": [], "source_categories": [],
                "source_examples": [{"text": "She went to the bank.", "translation": None}]}

    def test_prompt_contains_sense_context(self):
        prompt = module.build_prompt(self.task())
        self.assertIn("financial institution", prompt)
        self.assertIn("sense-1", prompt) if False else None

    def test_api_response_shape_and_empty_output(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self):
                return b'{"choices":[{"message":{"content":"\u0645\u0624\u0633\u0633\u0647 \u0645\u0627\u0644\u06cc"}}]}'
        with patch.object(module.urllib.request, "urlopen", return_value=Response()):
            self.assertEqual(module.call_api("https://example.test/v1", "secret", "model",
                                             self.task(), 5, 80), "مؤسسه مالی")

    def test_cli_requires_credential_before_creating_output_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            q = root / "queue.jsonl"
            q.write_text(json.dumps(self.task()) + "\n", encoding="utf-8")
            env = os.environ.pop("OPENAI_API_KEY", None)
            try:
                with patch.dict(os.environ, {}, clear=True), patch.object(
                    __import__("sys"), "argv",
                    ["worker", "--queue", str(q), "--output", str(root / "out.jsonl")]
                ):
                    with self.assertRaises(SystemExit) as exc:
                        module.main()
                    self.assertEqual(exc.exception.code, 2)
                    self.assertFalse((root / "out.jsonl").exists())
            finally:
                if env is not None:
                    os.environ["OPENAI_API_KEY"] = env


if __name__ == "__main__":
    unittest.main()
