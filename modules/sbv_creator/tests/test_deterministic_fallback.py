import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.deterministic_fallback import build_fallback_manifest
from src.sbv_json_creator import create_manifest, parse_sbv


def sample_cues(count=75):
    return [
        {"start": float(i), "end": float(i + 1),
         "text": "मनुष्य को अपने जीवन में सत्य और धर्म का पालन करना चाहिए।"}
        for i in range(count)
    ]


class DeterministicFallbackTests(unittest.TestCase):
    def test_fallback_builds_only_50_to_180_second_verbatim_shorts(self):
        manifest, report = build_fallback_manifest(sample_cues(), count=10)
        self.assertGreaterEqual(len(manifest["shorts"]), 1)
        self.assertLessEqual(len(manifest["shorts"]), 10)
        self.assertTrue(report["human_semantic_review_required"])
        for short in manifest["shorts"]:
            self.assertGreaterEqual(short["end_seconds"] - short["start_seconds"], 50)
            self.assertLessEqual(short["end_seconds"] - short["start_seconds"], 180)
            self.assertTrue(short["subtitles"])
            self.assertEqual(short["subtitles"][0]["text"], sample_cues()[int(short["start_seconds"])]["text"])

    def test_ai_missing_automatically_switches_to_fallback(self):
        lines = []
        for i in range(75):
            lines.extend([
                f"0:{i // 60:02d}:{i % 60:02d}.000,0:{(i + 1) // 60:02d}:{(i + 1) % 60:02d}.000",
                "मनुष्य को अपने जीवन में सत्य और धर्म का पालन करना चाहिए।",
                "",
            ])
        with tempfile.TemporaryDirectory() as folder:
            sbv = Path(folder) / "source.sbv"
            output = Path(folder) / "shorts_manifest.json"
            report = Path(folder) / "sbv_review_report.json"
            sbv.write_text("\n".join(lines), encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                with patch("src.sbv_json_creator.Path", Path):
                    old = Path.cwd()
                    try:
                        os.chdir(folder)
                        result = create_manifest(str(sbv), str(output), count=10)
                    finally:
                        os.chdir(old)
            self.assertTrue(output.exists())
            self.assertTrue(report.exists())
            saved = json.loads(output.read_text(encoding="utf-8"))
            status = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(saved, result)
            self.assertTrue(status["fallback_used"])
            self.assertTrue(status["human_semantic_review_required"])
            self.assertIn("OPENAI_API_KEY", status["ai_failure"])

    def test_fallback_refuses_to_guess_without_sentence_punctuation(self):
        cues = [{"start": 0.0, "end": 70.0, "text": "मनुष्य को सत्य और धर्म का पालन करना चाहिए"}]
        with self.assertRaisesRegex(RuntimeError, "No sentence-ending punctuation"):
            build_fallback_manifest(cues)


if __name__ == "__main__":
    unittest.main()
