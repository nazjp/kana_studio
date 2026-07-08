"""Tests: pure engine behaviour, the override flow, and the HTTP endpoints.

Run with:  python manage.py test
"""

from django.test import TestCase
from django.urls import reverse

from converter.models import Conversion, PhraseOverride
from converter.services import convert_text
from converter.services.transliterator import (
    hira_to_kata,
    kata_to_hira,
    romaji_to_hiragana,
    transliterate,
)


class TransliteratorTests(TestCase):
    """The pure engine — no database involved."""

    def test_target_examples(self):
        self.assertEqual(transliterate("tokyo")["katakana"], "トウキョウ")
        self.assertEqual(transliterate("tokyo")["hiragana"], "とうきょう")
        self.assertEqual(
            transliterate("my name is wendi")["katakana"], "マイネムイスウェンディ"
        )

    def test_basic_romaji(self):
        self.assertEqual(romaji_to_hiragana("sekai"), "せかい")
        self.assertEqual(romaji_to_hiragana("konnichiwa"), "こんにちわ")

    def test_small_tsu_for_doubled_consonants(self):
        self.assertEqual(romaji_to_hiragana("gakkou"), "がっこう")
        self.assertEqual(romaji_to_hiragana("matcha"), "まっちゃ")

    def test_n_before_consonant(self):
        self.assertEqual(romaji_to_hiragana("kanpai"), "かんぱい")
        self.assertEqual(romaji_to_hiragana("shinbun"), "しんぶん")

    def test_digraphs(self):
        self.assertEqual(romaji_to_hiragana("kyou"), "きょう")
        self.assertEqual(romaji_to_hiragana("shashin"), "しゃしん")

    def test_kana_roundtrip(self):
        self.assertEqual(kata_to_hira(hira_to_kata("こんにちは")), "こんにちは")

    def test_source_type_detection(self):
        self.assertEqual(transliterate("sekai")["source_type"], "romaji")
        self.assertEqual(transliterate("hello world")["source_type"], "english_like")

    def test_english_consonant_clusters(self):
        """Words with English-only clusters fall back from romaji to phonetic rules."""
        self.assertEqual(transliterate("nascar")["katakana"], "ナスカー")
        self.assertEqual(transliterate("nascar")["source_type"], "english_like")
        self.assertEqual(transliterate("school")["katakana"], "スクール")
        self.assertEqual(transliterate("star")["katakana"], "スター")
        self.assertEqual(transliterate("blue")["katakana"], "ブルー")
        self.assertEqual(transliterate("green")["katakana"], "グリーン")
        self.assertEqual(transliterate("nazcar")["katakana"], "ナズカー")
        self.assertEqual(transliterate("mildred")["katakana"], "ミルドレド")
        self.assertEqual(transliterate("mild")["katakana"], "マイルド")
        self.assertEqual(transliterate("cold")["katakana"], "コールド")
        self.assertEqual(transliterate("wild")["katakana"], "ワイルド")
        self.assertNotRegex(transliterate("mildred")["hiragana"], r"[a-z]")
        self.assertNotRegex(transliterate("mild")["hiragana"], r"[a-z]")

    def test_romaji_still_works_when_fully_convertible(self):
        self.assertEqual(transliterate("gakkou")["katakana"], "ガッコウ")
        self.assertEqual(transliterate("gakkou")["source_type"], "romaji")
        self.assertEqual(transliterate("pizza")["katakana"], "ピッザ")

    def test_english_tricky_spellings(self):
        """Silent letters, digraphs, and irregular English vowels."""
        cases = {
            "silent": "サイレント",
            "day": "デイ",
            "branch": "ブランチ",
            "bark": "バーク",
            "inch": "インチ",
            "night": "ナイト",
            "light": "ライト",
            "right": "ライト",
            "thought": "ソート",
            "through": "スルー",
            "enough": "イナフ",
            "knife": "ナイフ",
            "write": "ライト",
            "queue": "キュー",
            "strength": "ストレングス",
            "psychology": "サイコロジー",
            "match": "マッチ",
            "speech": "スピーチ",
            "island": "アイランド",
            "heart": "ハート",
            "bridge": "ブリッジ",
        }
        for word, expected in cases.items():
            with self.subTest(word=word):
                result = transliterate(word)
                self.assertEqual(result["katakana"], expected)
                self.assertNotRegex(result["hiragana"], r"[a-z]")

    def test_empty_input(self):
        self.assertEqual(transliterate("")["source_type"], "unknown")


class OverrideTests(TestCase):
    """Database overrides should win over the generic engine."""

    def test_override_takes_priority(self):
        PhraseOverride.objects.create(
            source_text="tokyo",
            hiragana_override="とうきょうタワー",
            katakana_override="トウキョウタワー",
        )
        result = convert_text("tokyo")
        self.assertEqual(result["source_type"], "override")
        self.assertEqual(result["katakana"], "トウキョウタワー")

    def test_override_derives_missing_script(self):
        # Only hiragana supplied; katakana should be derived automatically.
        PhraseOverride.objects.create(source_text="neko", hiragana_override="ねこ")
        result = convert_text("neko")
        self.assertEqual(result["katakana"], "ネコ")

    def test_inactive_override_is_ignored(self):
        PhraseOverride.objects.create(
            source_text="sekai", hiragana_override="XX", is_active=False
        )
        self.assertEqual(convert_text("sekai")["hiragana"], "せかい")


class ViewTests(TestCase):
    def test_home_get(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)

    def test_home_post_creates_conversion(self):
        response = self.client.post(reverse("home"), {"input_text": "sekai"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Conversion.objects.count(), 1)
        self.assertContains(response, "せかい")

    def test_api_convert(self):
        response = self.client.post(
            reverse("convert_api"),
            data={"text": "tokyo"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["katakana"], "トウキョウ")
        self.assertIsNotNone(body["id"])

    def test_api_requires_text(self):
        response = self.client.post(
            reverse("convert_api"), data={}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    def test_toggle_favorite(self):
        c = Conversion.objects.create(input_text="x", hiragana_text="えっくす")
        self.client.post(reverse("toggle_favorite", args=[c.pk]))
        c.refresh_from_db()
        self.assertTrue(c.is_favorite)
