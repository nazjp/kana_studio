"""Phonetic transliteration engine: romaji / English-like text -> kana.

This module is intentionally kept free of any Django imports so it can be
unit-tested and reused on its own. The public entry point is
``transliterate()``.

Strategy (see the ``transliterate`` docstring):

    1. Caller-supplied overrides (in the app these come from PhraseOverride).
    2. Built-in special phrases (things romaji rules can't get right, e.g.
       "tokyo" -> とうきょう).
    3. Generic, token-by-token fallback:
         - known English words go through a small phonetic dictionary,
         - otherwise try romaji rules,
         - if romaji leaves ASCII behind, use English phonetic patterns
           (e.g. ``nascar`` -> ナスカー).

Everything is produced first as hiragana, then converted to katakana with a
simple Unicode offset, so the two outputs always stay in sync.
"""

from __future__ import annotations

import re
import string
from typing import Dict, Optional, Tuple

# Unicode gap between a hiragana code point and its katakana counterpart.
_KANA_OFFSET = 0x60


def hira_to_kata(text: str) -> str:
    """Convert hiragana characters to katakana, leaving anything else as-is."""
    return "".join(
        chr(ord(ch) + _KANA_OFFSET) if "\u3041" <= ch <= "\u3096" else ch
        for ch in text
    )


def kata_to_hira(text: str) -> str:
    """Convert katakana characters to hiragana, leaving anything else as-is."""
    return "".join(
        chr(ord(ch) - _KANA_OFFSET) if "\u30a1" <= ch <= "\u30f6" else ch
        for ch in text
    )


# ---------------------------------------------------------------------------
# Romaji -> hiragana table.
#
# The matcher below tries the longest key first (3 chars, then 2, then 1), so
# digraphs like "kya" win over "ky" + "a". Every entry is unique.
# ---------------------------------------------------------------------------
ROMAJI: Dict[str, str] = {
    # bare vowels
    "a": "あ", "i": "い", "u": "う", "e": "え", "o": "お",
    # k / g
    "ka": "か", "ki": "き", "ku": "く", "ke": "け", "ko": "こ",
    "ga": "が", "gi": "ぎ", "gu": "ぐ", "ge": "げ", "go": "ご",
    # s / z (note shi/ji live below with the other digraph-ish sounds)
    "sa": "さ", "si": "し", "su": "す", "se": "せ", "so": "そ",
    "za": "ざ", "zi": "じ", "zu": "ず", "ze": "ぜ", "zo": "ぞ",
    # t / d
    "ta": "た", "ti": "てぃ", "tu": "とぅ", "te": "て", "to": "と",
    "da": "だ", "di": "でぃ", "du": "どぅ", "de": "で", "do": "ど",
    # n
    "na": "な", "ni": "に", "nu": "ぬ", "ne": "ね", "no": "の",
    # h / b / p
    "ha": "は", "hi": "ひ", "hu": "ふ", "he": "へ", "ho": "ほ",
    "ba": "ば", "bi": "び", "bu": "ぶ", "be": "べ", "bo": "ぼ",
    "pa": "ぱ", "pi": "ぴ", "pu": "ぷ", "pe": "ぺ", "po": "ぽ",
    # m
    "ma": "ま", "mi": "み", "mu": "む", "me": "め", "mo": "も",
    # y
    "ya": "や", "yu": "ゆ", "yo": "よ",
    # r
    "ra": "ら", "ri": "り", "ru": "る", "re": "れ", "ro": "ろ",
    # w + standalone n
    "wa": "わ", "wo": "を", "wi": "うぃ", "we": "うぇ",
    "n": "ん",
    # sounds that need an explicit spelling
    "shi": "し", "ji": "じ", "chi": "ち", "tsu": "つ", "fu": "ふ",
    # sh / ch / j digraphs
    "sha": "しゃ", "shu": "しゅ", "sho": "しょ", "she": "しぇ",
    "cha": "ちゃ", "chu": "ちゅ", "cho": "ちょ", "che": "ちぇ",
    "ja": "じゃ", "ju": "じゅ", "jo": "じょ", "je": "じぇ",
    # alternate ("kunrei"-ish) spellings people often type
    "sya": "しゃ", "syu": "しゅ", "syo": "しょ",
    "tya": "ちゃ", "tyu": "ちゅ", "tyo": "ちょ",
    "jya": "じゃ", "jyu": "じゅ", "jyo": "じょ",
    # y-digraphs
    "kya": "きゃ", "kyu": "きゅ", "kyo": "きょ",
    "gya": "ぎゃ", "gyu": "ぎゅ", "gyo": "ぎょ",
    "nya": "にゃ", "nyu": "にゅ", "nyo": "にょ",
    "hya": "ひゃ", "hyu": "ひゅ", "hyo": "ひょ",
    "bya": "びゃ", "byu": "びゅ", "byo": "びょ",
    "pya": "ぴゃ", "pyu": "ぴゅ", "pyo": "ぴょ",
    "mya": "みゃ", "myu": "みゅ", "myo": "みょ",
    "rya": "りゃ", "ryu": "りゅ", "ryo": "りょ",
    # foreign / extended sounds
    "fa": "ふぁ", "fi": "ふぃ", "fe": "ふぇ", "fo": "ふぉ",
    "va": "ゔぁ", "vi": "ゔぃ", "vu": "ゔ", "ve": "ゔぇ", "vo": "ゔぉ",
}

_VOWELS = "aeiou"


def romaji_to_hiragana(text: str) -> str:
    """Convert a romaji string to hiragana using greedy longest-match.

    Handles the two rules that trip beginners up:

    * doubled consonants ("kk", "tt", "tch"...) become a small tsu っ, and
    * a bare "n" before a consonant / end-of-string becomes ん.

    Unknown characters (spaces, punctuation, digits) pass straight through.
    """
    text = text.lower()
    out = []
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]

        # "n" that is NOT the start of a na/ni/.../nya syllable -> ん
        if ch == "n":
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt == "'":               # explicit boundary, e.g. "hon'a"
                out.append("ん")
                i += 2
                continue
            if nxt == "" or (nxt not in _VOWELS and nxt != "y"):
                out.append("ん")
                i += 1
                continue

        # doubled consonant -> small tsu (skip vowels and "n")
        if ch not in _VOWELS and ch != "n":
            if text[i + 1 : i + 2] == ch:            # kk, tt, pp, ss...
                out.append("っ")
                i += 1
                continue
            if ch == "t" and text[i + 1 : i + 3] == "ch":  # "matcha"
                out.append("っ")
                i += 1
                continue

        # greedy longest match: 3 chars, then 2, then 1
        matched = False
        for length in (3, 2, 1):
            chunk = text[i : i + length]
            if chunk in ROMAJI:
                out.append(ROMAJI[chunk])
                i += length
                matched = True
                break

        if not matched:
            out.append(text[i])   # pass through punctuation / unknown
            i += 1

    return "".join(out)


# ---------------------------------------------------------------------------
# English-like fallback for spellings romaji rules cannot fully consume.
#
# When ``romaji_to_hiragana`` leaves ASCII letters behind (e.g. "nascar" ->
# "なscあr"), we re-run the token through these phonetic patterns instead.
# ---------------------------------------------------------------------------

# Consonant + vowel pairs for English spellings (c before a/o/u sounds like k).
_ENGLISH_CV: Dict[str, str] = {}
for _cons, _row in {
    "b": ["バ", "ベ", "ビ", "ボ", "ブ"],
    "c": ["カ", "セ", "シ", "コ", "ク"],
    "d": ["ダ", "デ", "ディ", "ド", "ドゥ"],
    "f": ["ファ", "フェ", "フィ", "フォ", "フ"],
    "g": ["ガ", "ジェ", "ジ", "ゴ", "グ"],
    "h": ["ハ", "ヘ", "ヒ", "ホ", "フ"],
    "j": ["ジャ", "ジェ", "ジ", "ジョ", "ジュ"],
    "k": ["カ", "ケ", "キ", "コ", "ク"],
    "l": ["ラ", "レ", "リ", "ロ", "ル"],
    "m": ["マ", "メ", "ミ", "モ", "ム"],
    "n": ["ナ", "ネ", "ニ", "ノ", "ヌ"],
    "p": ["パ", "ペ", "ピ", "ポ", "プ"],
    "r": ["ラ", "レ", "リ", "ロ", "ル"],
    "s": ["サ", "セ", "シ", "ソ", "ス"],
    "t": ["タ", "テ", "ティ", "ト", "トゥ"],
    "v": ["ヴァ", "ヴェ", "ヴィ", "ヴォ", "ヴ"],
    "w": ["ワ", "ウェ", "ウィ", "ウォ", "ウ"],
    "x": ["クス", "クス", "クス", "クス", "クス"],
    "y": ["ヤ", "イェ", "イ", "ヨ", "ユ"],
    "z": ["ザ", "ゼ", "ジ", "ゾ", "ズ"],
}.items():
    for _vowel, _kana in zip("aeiou", _row):
        _ENGLISH_CV[_cons + _vowel] = _kana

# Remove the separate soft-c/soft-g override block — already encoded above.

# Build the greedy pattern table (longest keys win via sort order).
_ENGLISH_PHONETIC: Dict[str, str] = {
    # vowel digraphs & r-coloured spellings
    "eigh": "エイ",
    "ough": "オー",
    "augh": "オー",
    "tion": "ション",
    "sion": "ジョン",
    "ious": "イアス",
    "eous": "イオス",
    "ous": "アス",
    "iew": "ユー",
    "ear": "イア",
    "eer": "イア",
    "air": "エア",
    "are": "エア",
    "ore": "オア",
    "ire": "イア",
    "ure": "ウア",
    "oo": "ウー",
    "ee": "イー",
    "ea": "イー",
    "ai": "エイ",
    "ay": "エイ",
    "oi": "オイ",
    "oy": "オイ",
    "ou": "アウ",
    "ow": "オウ",
    "ue": "ユー",
    "ui": "ウイ",
    "ie": "イー",
    "ei": "エイ",
    "au": "オー",
    "aw": "オー",
    "ar": "アー",
    "er": "アー",
    "or": "オー",
    "ir": "アー",
    "ur": "アー",
    # consonant clusters (longer first)
    "christ": "クリスト",
    "chri": "クリ",
    "gree": "グリー",
    "spri": "スプリ",
    "stri": "ストリ",
    "scri": "スクリ",
    "dri": "ドライ",
    "pho": "フォ",
    "phone": "フォン",
    "tru": "トラ",
    "pt": "プト",
    "uck": "ック",
    "ing": "イング",
    "ool": "ール",
    "one": "オン",
    "ive": "イブ",
    "ass": "アス",
    "lent": "レント",
    "nch": "ンチ",
    "scr": "スクリ",
    "spl": "スプラ",
    "spr": "スプ",
    "str": "ストラ",
    "squ": "スク",
    "sch": "スク",
    "shr": "シュ",
    "thr": "スラー",
    "tch": "ッチ",
    "dge": "ッジ",
    "ph": "フ",
    "sh": "シュ",
    "ch": "チ",
    "th": "ス",
    "wh": "ウ",
    "kn": "ン",
    "gn": "ン",
    "wr": "ル",
    "dg": "ジ",
    "ck": "ック",
    "ng": "ング",
    "qu": "ク",
    "gh": "",
    "ps": "ス",
    "rh": "ル",
    "gr": "グ",
    "gl": "グ",
    "cr": "ク",
    "cl": "ク",
    "br": "ブ",
    "bl": "ブ",
    "dr": "ド",
    "fl": "フ",
    "fr": "フ",
    "pr": "プ",
    "pl": "プ",
    "tr": "ト",
    "st": "ス",
    "sp": "ス",
    "sc": "ス",
    "sk": "ス",
    "sl": "ス",
    "sm": "ス",
    "sn": "ス",
    "sw": "ス",
    # lone vowels
    "a": "ア",
    "e": "エ",
    "i": "イ",
    "o": "オ",
    "u": "ア",
    "y": "イ",
}

# Cluster + vowel combos: "sca" -> スカ, "sta" -> スタ, etc.
for _cluster, _second in {
    "sc": "c",
    "sk": "k",
    "st": "t",
    "sp": "p",
    "sl": "l",
    "sm": "m",
    "sn": "n",
    "sw": "w",
}.items():
    for _vowel in "aeiou":
        _ENGLISH_PHONETIC[_cluster + _vowel] = "ス" + _ENGLISH_CV[_second + _vowel]

# Clusters ending in l/r: "blu" -> ブル, "gre" -> グレ, etc.
_LR_VOWEL_KANA = {"a": "ラ", "e": "レ", "i": "リ", "o": "ロ", "u": "ル"}
_FIRST_CONS_KANA = {
    "b": "ブ",
    "c": "ク",
    "d": "ド",
    "f": "フ",
    "g": "グ",
    "p": "プ",
    "t": "ト",
}
for _cluster in ("gr", "gl", "cr", "cl", "br", "bl", "dr", "fr", "fl", "pr", "pl", "tr"):
    if _cluster[1] in "lr":
        for _vowel in "aeiou":
            _ENGLISH_PHONETIC[_cluster + _vowel] = (
                _FIRST_CONS_KANA[_cluster[0]] + _LR_VOWEL_KANA[_vowel]
            )

# Consonant + "ool" (pool, cool, tool, ...).
for _cons in "bcdfgklmpstvw":
    _ENGLISH_PHONETIC[_cons + "ool"] = _ENGLISH_CV.get(_cons + "u", "") + "ール"

# Word-final consonant after a vowel letter (car -> カー, not カル).
_FINAL_R_VOWEL = "ー"
_FINAL_CONSONANTS: Dict[str, str] = {
    "l": "ル",
    "m": "ム",
    "n": "ン",
    "d": "ド",
    "t": "ト",
    "k": "ク",
    "c": "ック",
    "g": "グ",
    "b": "ブ",
    "p": "プ",
    "s": "ス",
    "f": "フ",
    "x": "クス",
    "z": "ズ",
    "v": "ヴ",
}


# Whole-word English suffix shortcuts (checked before the letter-by-letter pass).
# -ild: the "i" is /aɪ/ (mild -> マイルド). -old: long "o" (cold -> コールド).
_ILD_PREFIX = {"m": "マ", "w": "ワ", "ch": "チャ"}
_OLD_SINGLE = "bcdfghkmprstw"  # consonants that form {C}old -> {C}ールド

# Composable ending patterns for words not in ENGLISH_WORDS.
_IGHT_PREFIX = {
    "n": "ナイ",
    "l": "ライ",
    "r": "ライ",
    "f": "ファイ",
    "s": "サイ",
    "t": "タイ",
    "m": "マイ",
    "w": "ワイ",
    "b": "バイ",
    "h": "ハイ",
    "k": "ナイ",  # knight shares the silent-k pattern via dictionary
    "p": "パイ",
    "d": "ダイ",
    "c": "カイ",
}
_LENT_PREFIX = {"si": "サイ", "ta": "タ", "vi": "バイオ", "eq": "イコ"}
_NCH_PREFIX = {"bra": "ブラ", "ben": "ベン", "fre": "フレ", "pin": "ピン"}
_ARK_PREFIX = {
    "b": "バ",
    "p": "パ",
    "d": "ダ",
    "l": "ラ",
    "m": "マ",
    "h": "ハ",
    "s": "サ",
    "st": "スタ",
    "c": "カ",
    "n": "ナ",
    "t": "タ",
    "y": "ヤ",
    "sp": "スパ",
}
_OUGHT_PREFIX = {"th": "ソ", "b": "ボ", "f": "フォ", "c": "コ", "w": "ウ"}


def _english_suffix_word(text: str) -> str | None:
    """Return katakana for whole words with common English endings, else None."""
    if len(text) < 3:
        return None

    if text.endswith("ild") and len(text) >= 4:
        prefix = text[:-3]
        if prefix in _ILD_PREFIX:
            return _ILD_PREFIX[prefix] + "イルド"
        if prefix == "chil":
            return "チャイルド"

    if text.endswith("old") and len(text) >= 4:
        prefix = text[:-3]
        if len(prefix) == 1 and prefix in _OLD_SINGLE:
            head = _ENGLISH_CV.get(prefix + "o")
            if head:
                return head + "ールド"

    if text.endswith("ight") and len(text) > 5:
        prefix = text[:-5]
        head = _IGHT_PREFIX.get(prefix)
        if head:
            return head + "ト"

    if text.endswith("lent") and len(text) > 4:
        prefix = text[:-4]
        head = _LENT_PREFIX.get(prefix)
        if head:
            return head + "レント"

    if text.endswith("nch") and len(text) > 3:
        prefix = text[:-3]
        head = _NCH_PREFIX.get(prefix)
        if head:
            return head + "ンチ"

    if text.endswith("ark") and len(text) > 3:
        prefix = text[:-3]
        head = _ARK_PREFIX.get(prefix)
        if head:
            return head + "ーク"

    if text.endswith("ught"):
        prefix = text[:-4]
        head = _OUGHT_PREFIX.get(prefix)
        if head:
            return head + "ート"

    return None


def english_to_katakana(text: str) -> str:
    """Approximate English spelling as katakana.

    Used as a fallback when :func:`romaji_to_hiragana` leaves ASCII letters
    behind — a sign the input is English-like rather than Japanese romaji.
    """
    text = text.lower()
    suffix_word = _english_suffix_word(text)
    if suffix_word is not None:
        return suffix_word

    out: list[str] = []
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]

        if not ch.isalpha():
            out.append(ch)
            i += 1
            continue

        # Doubled consonant -> ッ (pizza, coffee, ...).
        if ch not in _VOWELS and text[i + 1 : i + 2] == ch:
            out.append("ッ")
            i += 1
            continue

        # Final "r" after a vowel letter lengthens the vowel (car, star, nascar).
        if ch == "r" and i == n - 1 and i > 0 and text[i - 1] in _VOWELS:
            out.append(_FINAL_R_VOWEL)
            i += 1
            continue

        # Silent trailing "e" (blue -> ブルー, name -> ネーム handled elsewhere).
        if ch == "e" and i == n - 1 and i > 0 and text[i - 1] in "uoy":
            out.append("ー")
            i += 1
            continue

        # Word-final "ve" (drive -> ドライブ).
        if text[i : i + 2] == "ve" and i + 2 == n:
            out.append("ブ")
            i += 2
            continue

        # Other trailing consonants at end of word.
        if i == n - 1 and ch in _FINAL_CONSONANTS:
            out.append(_FINAL_CONSONANTS[ch])
            i += 1
            continue

        matched = False
        for length in (6, 5, 4, 3, 2, 1):
            chunk = text[i : i + length]
            if chunk in _ENGLISH_PHONETIC:
                out.append(_ENGLISH_PHONETIC[chunk])
                i += length
                matched = True
                break
            if length == 2 and chunk in _ENGLISH_CV:
                out.append(_ENGLISH_CV[chunk])
                i += 2
                matched = True
                break

        if not matched:
            # Stranded consonant (e.g. nazcar -> na-z-car): use the u-row
            # syllable rather than leaving ASCII behind.
            if ch not in _VOWELS:
                default = _ENGLISH_CV.get(ch + "u")
                if default:
                    out.append(default)
                    i += 1
                    continue
            out.append(ch)
            i += 1

    return "".join(out)


def _has_leftover_latin(text: str) -> bool:
    """True when ASCII letters remain after romaji conversion."""
    return any("a" <= ch.lower() <= "z" for ch in text)


def _likely_english_spelling(text: str) -> bool:
    """True when the spelling uses patterns romaji rules cannot represent.

    Romaji only allows ``l`` before vowels (la/le/li/lo/lu). English uses ``l``
    before consonants and at word end (mild, help, film, ...).
    """
    text = text.lower()
    if re.search(r"l(?![aeiouy])", text):
        return True
    return _has_leftover_latin(romaji_to_hiragana(text))


# ---------------------------------------------------------------------------
# Built-in knowledge that plain romaji rules cannot produce.
# ---------------------------------------------------------------------------

# Full-phrase specials. Keyed by the lowercased, stripped input.
SPECIAL_PHRASES: Dict[str, Tuple[str, str]] = {
    "tokyo": ("とうきょう", "トウキョウ"),
    "kyoto": ("きょうと", "キョウト"),
    "osaka": ("おおさか", "オオサカ"),
}

# Small English word -> katakana dictionary. Values are the natural katakana
# spelling; the hiragana form is derived automatically. This is deliberately
# tiny and heuristic — it is a study aid, not a pronunciation model.
ENGLISH_WORDS: Dict[str, str] = {
    "my": "マイ",
    "name": "ネム",
    "is": "イス",
    "wendi": "ウェンディ",
    "i": "アイ",
    "you": "ユー",
    "we": "ウィー",
    "he": "ヒー",
    "she": "シー",
    "the": "ザ",
    "a": "ア",
    "and": "アンド",
    "hello": "ハロー",
    "world": "ワールド",
    "cat": "キャット",
    "dog": "ドッグ",
    "love": "ラブ",
    "good": "グッド",
    "morning": "モーニング",
    "coffee": "コーヒー",
    "computer": "コンピューター",
    "japan": "ジャパン",
    "student": "スチューデント",
    "teacher": "ティーチャー",
    # Tricky English spellings (silent letters, digraphs, irregular vowels).
    "silent": "サイレント",
    "day": "デイ",
    "branch": "ブランチ",
    "bark": "バーク",
    "inch": "インチ",
    "night": "ナイト",
    "light": "ライト",
    "right": "ライト",
    "fight": "ファイト",
    "sight": "サイト",
    "knight": "ナイト",
    "eight": "エイト",
    "weight": "ウェイト",
    "height": "ハイト",
    "thought": "ソート",
    "through": "スルー",
    "enough": "イナフ",
    "knife": "ナイフ",
    "write": "ライト",
    "queue": "キュー",
    "bench": "ベンチ",
    "lunch": "ランチ",
    "catch": "キャッチ",
    "watch": "ウォッチ",
    "match": "マッチ",
    "speech": "スピーチ",
    "stretch": "ストレッチ",
    "strength": "ストレングス",
    "psychology": "サイコロジー",
    "phone": "フォン",
    "photo": "フォト",
    "laugh": "ラフ",
    "cough": "コフ",
    "rough": "ラフ",
    "tough": "タフ",
    "though": "ドー",
    "borough": "バラ",
    "island": "アイランド",
    "castle": "キャッスル",
    "answer": "アンサー",
    "sword": "ソード",
    "wrist": "リスト",
    "wrong": "ロング",
    "wreck": "レック",
    "wrestle": "レスル",
    "wound": "ウンド",
    "hour": "アワー",
    "honest": "オネスト",
    "ghost": "ゴースト",
    "guest": "ゲスト",
    "guard": "ガード",
    "guide": "ガイド",
    "guitar": "ギター",
    "build": "ビルド",
    "field": "フィールド",
    "friend": "フレンド",
    "heart": "ハート",
    "earth": "アース",
    "learn": "ラーン",
    "early": "アーリー",
    "search": "サーチ",
    "pear": "ペア",
    "bear": "ベア",
    "wear": "ウェア",
    "tear": "ティア",
    "bread": "ブレッド",
    "break": "ブレイク",
    "great": "グレート",
    "dream": "ドリーム",
    "cream": "クリーム",
    "team": "チーム",
    "people": "ピープル",
    "little": "リトル",
    "table": "テーブル",
    "able": "エイブル",
    "apple": "アップル",
    "purple": "パープル",
    "circle": "サークル",
    "double": "ダブル",
    "trouble": "トラブル",
    "couple": "カップル",
    "simple": "シンプル",
    "example": "イグザンプル",
    "language": "ランゲージ",
    "change": "チェンジ",
    "strange": "ストレンジ",
    "orange": "オレンジ",
    "village": "ヴィレッジ",
    "bridge": "ブリッジ",
    "fridge": "フリッジ",
    "judge": "ジャッジ",
    "edge": "エッジ",
    "knowledge": "ナレッジ",
    "college": "カレッジ",
    "voyage": "ボイジ",
    "boy": "ボーイ",
    "toy": "トイ",
    "joy": "ジョイ",
    "coin": "コイン",
    "point": "ポイント",
    "join": "ジョイン",
    "noise": "ノイズ",
    "voice": "ボイス",
    "choice": "チョイス",
}

_PUNCT = set(string.punctuation)


def _clean(token: str) -> str:
    """Lowercase a token and strip surrounding punctuation for lookups."""
    return token.strip(string.punctuation).lower()


def _convert_token(token: str) -> Tuple[str, bool]:
    """Convert a single whitespace-delimited token.

    Returns ``(hiragana, used_english_rules)``.
    """
    cleaned = _clean(token)
    if not cleaned:
        return token, False

    if cleaned in ENGLISH_WORDS:
        return kata_to_hira(ENGLISH_WORDS[cleaned]), True
    if cleaned in SPECIAL_PHRASES:
        return SPECIAL_PHRASES[cleaned][0], True

    lower = token.lower()
    match = re.match(r"^([^a-z]*)([a-z]+)([^a-z]*)$", lower)
    if match:
        prefix, core, suffix = match.groups()
    else:
        prefix, core, suffix = "", cleaned, ""

    if _likely_english_spelling(core):
        kata = english_to_katakana(core)
        return prefix + kata_to_hira(kata) + suffix, True

    romaji_result = romaji_to_hiragana(lower)
    if _has_leftover_latin(romaji_result):
        kata = english_to_katakana(core)
        return prefix + kata_to_hira(kata) + suffix, True

    return romaji_result, False


def transliterate(
    text: str,
    overrides: Optional[Dict[str, Tuple[str, str]]] = None,
) -> Dict[str, str]:
    """Transliterate ``text`` into hiragana and katakana.

    Resolution order:

    1. ``overrides`` — a ``{lowercased_source: (hiragana, katakana)}`` mapping
       supplied by the caller (the views build this from ``PhraseOverride``).
    2. :data:`SPECIAL_PHRASES` — built-in whole-phrase corrections.
    3. Token-by-token fallback: :data:`ENGLISH_WORDS` first, then
       :func:`romaji_to_hiragana`, with an English phonetic fallback when romaji
       leaves ASCII letters behind (e.g. ``nascar`` -> ナスカー).

    Returns a dict with ``hiragana``, ``katakana`` and ``source_type`` keys.
    ``source_type`` is one of ``override`` / ``english_like`` / ``romaji`` /
    ``unknown``.
    """
    raw = (text or "").strip()
    if not raw:
        return {"hiragana": "", "katakana": "", "source_type": "unknown"}

    key = raw.lower()

    # 1. caller overrides
    if overrides and key in overrides:
        hira, kata = overrides[key]
        return {"hiragana": hira, "katakana": kata, "source_type": "override"}

    # 2. built-in whole-phrase specials
    if key in SPECIAL_PHRASES:
        hira, kata = SPECIAL_PHRASES[key]
        return {"hiragana": hira, "katakana": kata, "source_type": "english_like"}

    # 3. token-by-token fallback
    hira_parts = []
    used_english = False
    for token in raw.split():
        hira, is_english = _convert_token(token)
        hira_parts.append(hira)
        used_english = used_english or is_english

    hiragana = "".join(hira_parts)
    katakana = hira_to_kata(hiragana)
    source_type = "english_like" if used_english else "romaji"
    return {"hiragana": hiragana, "katakana": katakana, "source_type": source_type}
