import unittest
import urllib.error
from unittest.mock import patch

from scripture_web_sources import (
    _has_section_marker,
    _resolve_chapter_url,
    _section_kind,
    fetch_shiv_puran_online,
)
import live_scheduler as live


class ShivaPuranaOnlineSourceTests(unittest.TestCase):
    def test_hindi_pancham_khand_maps_to_yuddha(self):
        self.assertEqual(
            _section_kind("रुद्र संहिता — पंचम खंड / युद्धखण्ड"),
            "yuddha",
        )

    def test_english_yuddha_khand_maps_to_yuddha(self):
        self.assertEqual(
            _section_kind("Rudra Samhita (5), Yuddha Khanda"),
            "yuddha",
        )

    def test_numeric_hindi_rudra_khanda_five_is_preserved_as_yuddha(self):
        self.assertEqual(
            _section_kind("रुद्र संहिता खंड 5 अध्याय 36"),
            "yuddha",
        )

    def test_english_rudra_sanhita_khand_five_is_recognized(self):
        self.assertEqual(
            _section_kind("Rudra Sanhita | Khand 5 | Adhyay 38"),
            "yuddha",
        )


    def test_indexed_shiva_purana_samhitas_are_recognized(self):
        cases = {
            "Viśveśvarasaṃhitā": "vishveshvara",
            "Rudrasaṃhitā (1): Sṛṣṭikhaṇḍa": "srishti",
            "Rudrasaṃhitā (2): Satīkhaṇḍa": "sati",
            "Rudrasaṃhitā (3): Pārvatīkhaṇḍa": "parvati",
            "Rudrasaṃhitā (4): Kumārakhaṇḍa": "kumara",
            "Rudrasaṃhitā (5): Yuddhakhaṇḍa": "yuddha",
            "Śatarudrasaṃhitā": "shatarudra",
            "Koṭirudrasaṃhitā": "kotirudra",
            "Umāsaṃhitā": "uma",
            "Kailāsasaṃhitā": "kailasa",
            "Vāyavīyasaṃhitā (1): Pūrvabhāga": "vayaviya_purva",
            "Vāyavīyasaṃhitā (2): Uttarabhāga": "vayaviya_uttara",
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(_section_kind(label), expected)

    def test_shatrudra_and_sanhita_spelling_variants_are_recognized(self):
        self.assertEqual(
            _section_kind("Shatrudra Sanhita | Adhyay 2"),
            "shatarudra",
        )
        self.assertEqual(
            _section_kind("Shatarudra Samhita | Adhyay 2"),
            "shatarudra",
        )
        self.assertTrue(
            _has_section_marker("Śatarudrasaṃhitā", "shatarudra")
        )
        self.assertTrue(
            _has_section_marker("Shatarudra Samhita", "shatarudra")
        )
        self.assertTrue(
            _has_section_marker("Shatarudra Sanhita", "shatarudra")
        )

    def test_resolve_shatrudra_sanhita_chapter(self):
        index = """
        <a href="/shatarudra">Book 3 - Shatarudrasamhita</a>
        <a href="/shatarudra-chapter2">Chapter 2</a>
        """
        url, section = _resolve_chapter_url(index, "shatarudra", 2)
        self.assertEqual(url, "https://www.wisdomlib.org/shatarudra-chapter2")
        self.assertIn("Shatarudra", section)

    def test_rudra_samhita_without_khand_is_not_guessed(self):
        self.assertIsNone(_section_kind("Rudra Samhita"))

    def test_resolve_chapter_inside_selected_section(self):
        index = """
        <a href="/book1">Book 1 - Visvesvarasamhita</a>
        <a href="/book1-chapter17">Chapter 17</a>
        <a href="/book25">Book 2.5 - Rudrasaṃhitā (5): Yuddhakhaṇḍa</a>
        <a href="/yuddha-chapter16">Chapter 16</a>
        <a href="/yuddha-chapter17">Chapter 17</a>
        <a href="/yuddha-chapter18">Chapter 18</a>
        <a href="/book3">Book 3 - Shatarudrasamhita</a>
        <a href="/book3-chapter17">Chapter 17</a>
        """
        url, section = _resolve_chapter_url(index, "yuddha", 17)
        self.assertEqual(
            url,
            "https://www.wisdomlib.org/yuddha-chapter17",
        )
        self.assertIn("Yuddha", section)

    def test_resolve_chapter_with_title_in_index_link(self):
        index = """
        <a href="/book25">Section 2.5 - Rudra-saṃhitā (5): Yuddha-khaṇḍa</a>
        <a href="/chapter37">Chapter 37 - Śaṅkhacūḍa fights with the full contingent</a>
        <a href="/chapter38">Chapter 38 - Kālī fights</a>
        <a href="/chapter39">Chapter 39 - The annihilation of the army</a>
        <a href="/book3">Section 3 - Śatarudra-saṃhitā</a>
        """
        url, section = _resolve_chapter_url(index, "yuddha", 38)
        self.assertEqual(url, "https://www.wisdomlib.org/chapter38")
        self.assertIn("Yuddha", section)
    def test_retrieval_validates_section_and_chapter_and_uses_linked_translation(self):
        index = """
        <a href="/book25">Book 2.5 - Rudrasamhita (5): Yuddhakhand</a>
        <a href="/chapter17">Chapter 17</a>
        <a href="/book3">Book 3 - Shatarudrasamhita</a>
        """
        sanskrit = """
        <p>The Shiva-purana Book 2.5 Chapter 17 (Sanskrit text)</p>
        <h1>Chapter 17</h1>
        <p>parent: <a href="/book25">Book 2.5 - Rudrasamhita (5): Yuddhakhand</a></p>
        <a href="/english17">English text for this chapter is available</a>
        <p>sanatkumara uvaca | || 1 ||</p>
        <p>jaladhara uvaca | || 2 ||</p>
        <p>vishnur uvaca | || 3 ||</p>
        """
        english = """
        <h1>Chapter 17 - The fight between Vishnu and Jalandhara</h1>
        <p>Sanatkumara narrates the battle and the events that follow.</p>
        <p>Vishnu arrives to help the gods. Jalandhara challenges him.</p>
        <p>The two warriors fight, and a boon is later requested.</p>
        <h2>Footnotes and references:</h2>
        <p>End notes.</p>
        """
        # Keep the linked translation long enough to be a useful AI research source.
        english = english.replace(
            "<h2>Footnotes and references:</h2>",
            "<p>" + ("The chapter narrates the events in sequence. " * 45) + "</p>"
            "<h2>Footnotes and references:</h2>",
        )
        with patch(
            "scripture_web_sources._get",
            side_effect=[index, sanskrit, english],
        ):
            result = fetch_shiv_puran_online(
                chapter=17,
                khanda_name="रुद्र संहिता — पंचम खंड",
                title="अध्याय 17 — विष्णु और जलंधर का युद्ध",
            )
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["chapter"], 17)
        self.assertEqual(result["sanskrit_verse_count"], 3)
        self.assertIn("Yuddha", result["section_title"])
        self.assertIn("fight between Vishnu and Jalandhara", result["source_title"])
        self.assertTrue(result["source_url"].endswith("/chapter17"))
        self.assertTrue(result["translation_url"].endswith("/english17"))
        self.assertIn("chapter narrates", result["source_text"].lower())
        self.assertIn("Verified Sanskrit text:", result["source_text"])
        self.assertIn("sanatkumara uvaca", result["source_text"].lower())

    def test_http_403_uses_verified_english_chapter_fallback(self):
        sanskrit_index = """
        <a href="/book25">Book 2.5 - Rudrasamhita (5): Yuddhakhand</a>
        <a href="/sanskrit38">Chapter 38</a>
        """
        english_index = """
        <a href="/english-book25">Section 2.5 - Rudra-samhita (5): Yuddha-khanda</a>
        <a href="/english38">Chapter 38</a>
        <a href="/book3">Section 3 - Shatarudrasamhita</a>
        """
        english_chapter = """
        <h1>Chapter 38 - Kali fights</h1>
        <p>parent: <a href="/english-book25">Section 2.5 - Rudra-samhita (5): Yuddha-khanda</a></p>
        <p>Kali fought the forces of Shankhachuda in the great battle.</p>
        <p>The chapter describes the events and the progress of the battle.</p>
        """ + ("The account continues with the sequence of events. " * 20)
        blocked = urllib.error.HTTPError("https://example.test/sanskrit38", 403, "Forbidden", {}, None)
        with patch(
            "scripture_web_sources._get",
            side_effect=[sanskrit_index, blocked, english_index, english_chapter],
        ):
            result = fetch_shiv_puran_online(
                chapter=38,
                khanda_name="Rudra Sanhita | Khand 5",
                title="Adhyay 38",
            )
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["chapter"], 38)
        self.assertEqual(result["sanskrit_verse_count"], 0)
        self.assertIn("Kali fights", result["source_title"])
        self.assertTrue(result["source_url"].endswith("/english38"))
        self.assertIn("Verified English chapter text", result["source_text"])
        self.assertIn("Shankhachuda", result["source_text"])

    @patch("live_scheduler.fetch_shiv_puran_online")
    def test_episode_reference_uses_exact_user_chapter_reference(self, fetch_online):
        prasang = "भगवान शिव द्वारा शंखचूर्ण का वध"
        chapter_reference = "रुद्र संहिता, खंड 5, अध्याय 36"
        fetch_online.return_value = {
            "status": "matched",
            "source_text": "Verified Sanskrit text and linked chapter translation.",
            "source_title": "Chapter 36",
        }

        result = live.fetch_shiv_puran_reference(prasang, chapter_reference)

        fetch_online.assert_called_once_with(
            chapter=None,
            khanda_name=chapter_reference,
            title=chapter_reference,
        )
        self.assertEqual(result["user_prasang"], prasang)
        self.assertEqual(result["user_chapter_reference"], chapter_reference)

    def test_short_episode_reference_and_full_pasted_text_are_classified(self):
        self.assertTrue(live.is_shiv_puran_reference("भगवान शिव द्वारा शंखचूर्ण का वध"))
        self.assertFalse(live.is_shiv_puran_reference("शिव पुराण का विस्तृत प्रवचन " * 50))

    def test_missing_chapter_number_fails(self):
        with self.assertRaises(ValueError):
            fetch_shiv_puran_online(
                chapter=None,
                khanda_name="रुद्र संहिता — पंचम खंड",
                title="जलंधर कथा",
            )


if __name__ == "__main__":
    unittest.main()
