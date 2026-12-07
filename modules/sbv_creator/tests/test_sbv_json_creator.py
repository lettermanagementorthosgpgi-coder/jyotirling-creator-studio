import unittest
from unittest.mock import patch
from src.sbv_json_creator import parse_sbv, make_batches, make_candidate_windows, _subtitles, _candidate, _select, PROVIDERS, _generate_with_fallback

class SBVTests(unittest.TestCase):
    def test_parse_multiline_and_ms(self):
        cues=parse_sbv("0:00:00.000,0:00:02.500\nपहली पंक्ति\nदूसरी पंक्ति\n\n0:00:03.000,0:00:04.000\nअगला\n")
        self.assertEqual(len(cues),2); self.assertEqual(cues[0]["text"],"पहली पंक्ति\nदूसरी पंक्ति"); self.assertEqual(cues[0]["end"],2.5)
    def test_invalid_timestamp(self):
        with self.assertRaises(ValueError): parse_sbv("गलत समय\nपाठ\n")
    def test_overlapping_cues_are_trimmed_without_losing_text(self):
        cues=parse_sbv("0:00:00.000,0:00:03.000\nपहला वाक्य\n\n0:00:02.500,0:00:04.000\nदूसरा वाक्य\n")
        self.assertEqual(len(cues),2)
        self.assertEqual(cues[0]["end"],2.5)
        self.assertEqual(cues[1]["start"],2.5)
        self.assertEqual(cues[0]["text"],"पहला वाक्य")
        self.assertEqual(cues[1]["text"],"दूसरा वाक्य")

    def test_same_start_overlap_is_rejected_as_unsafe(self):
        with self.assertRaisesRegex(ValueError,"Cannot safely normalize"):
            parse_sbv("0:00:00.000,0:00:03.000\nएक\n\n0:00:00.000,0:00:04.000\nदो\n")
    def test_batches_keep_every_cue(self):
        cues=[{"start":i*10.0,"end":i*10.0+2,"text":str(i)} for i in range(80)]
        batches=make_batches(cues,100); self.assertEqual(sum(map(len,batches)),80); self.assertEqual([c for b in batches for c in b],cues)
    def test_openai_is_primary_and_cloudflare_is_fallback(self):
        self.assertEqual(PROVIDERS, ("openai", "cloudflare"))

    def test_cloudflare_is_used_immediately_when_openai_fails(self):
        with patch("src.sbv_json_creator.generate", side_effect=[RuntimeError("OpenAI rate limit"), ("{\\\"ok\\\":true}", "cloudflare-model", {},)] ) as mocked:
            result = _generate_with_fallback("openai", "test prompt")
        self.assertEqual(result[0], "{\\\"ok\\\":true}")
        self.assertEqual(result[3], "cloudflare")
        self.assertEqual(mocked.call_args_list[0].args[0], "openai")
        self.assertEqual(mocked.call_args_list[1].args[0], "cloudflare")

    def test_ten_minute_batches_reduce_request_count(self):
        cues=[{"start":i*10.0,"end":i*10.0+2,"text":str(i)} for i in range(540)]
        batches=make_batches(cues,600)
        self.assertEqual(len(batches),9)
        self.assertEqual(sum(map(len,batches)),len(cues))


    def test_candidate_windows_overlap_and_preserve_all_cues(self):
        cues=[{"start":i*10.0,"end":i*10.0+2,"text":str(i)} for i in range(80)]
        windows=make_candidate_windows(cues,window_seconds=360,step_seconds=180)
        self.assertGreater(len(windows),2)
        self.assertEqual({id(c) for w in windows for c in w},{id(c) for c in cues})
        self.assertTrue(any(w[0]["start"] <= 170 and w[-1]["end"] >= 352 for w in windows))

    def test_candidate_windows_reject_invalid_step(self):
        cues=[{"start":0.0,"end":2.0,"text":"एक"}]
        with self.assertRaises(ValueError):
            make_candidate_windows(cues,window_seconds=180,step_seconds=240)

    def test_subtitles_are_verbatim_and_relative(self):
        cues=[{"start":10.0,"end":12.0,"text":"नमस्ते"},{"start":12.0,"end":16.0,"text":"भगवान शिव"}]
        out=_subtitles(cues,11,15); self.assertEqual(out[0]["start_seconds"],0); self.assertEqual(out[0]["end_seconds"],1); self.assertEqual(out[1]["text"],"भगवान शिव")
    def test_selection_rejects_duplicate_titles_and_overlaps(self):
        candidates=[
            {"start_seconds":0,"end_seconds":15,"title":"एक ही शीर्षक","quality_score":9,"provider":"openai"},
            {"start_seconds":20,"end_seconds":35,"title":"एक ही शीर्षक","quality_score":9,"provider":"openai"},
            {"start_seconds":10,"end_seconds":25,"title":"दूसरा शीर्षक","quality_score":9,"provider":"openai"},
        ]
        selected=_select(candidates,10)
        self.assertEqual(len(selected),1)
        self.assertEqual(selected[0]["title"],"एक ही शीर्षक")

    def test_candidate_duration_guard(self):
        cues=[{"start":10.0,"end":70.0,"text":"विचार"}]
        item={"start_seconds":10,"end_seconds":70,"title":"शीर्षक","description":"विवरण","reason":"पूर्ण",
              "scores":{"hook":1.0,"audience_relevance":1.0,"discussion_potential":0.75,
                        "accurate_knowledge":1.5,"practical_usefulness":1.5,"new_perspective":1.0,
                        "complete_thought":1.0,"clarity":0.75,"creativity":0.75,"duration_fit":0.5}}
        self.assertIsNotNone(_candidate(item,cues,"openai",50,180))
        item["end_seconds"]=40
        self.assertIsNone(_candidate(item,cues,"openai",50,180))
        item["end_seconds"]=70; item["scores"]["complete_thought"]=0.5
        self.assertIsNone(_candidate(item,cues,"openai",50,180))

if __name__=="__main__": unittest.main()
