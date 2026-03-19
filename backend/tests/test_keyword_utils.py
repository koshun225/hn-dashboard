"""Tests for hn_dashboard.core.keyword_utils."""

import pytest

from hn_dashboard.core.keyword_utils import (
    STOPWORDS,
    escape_like,
    is_valid_keyword,
    normalize_keyword,
)


class TestStopwords:
    def test_is_frozenset(self):
        assert isinstance(STOPWORDS, frozenset)

    def test_contains_common_english_words(self):
        common = {"the", "a", "an", "and", "or", "in", "is", "it", "of", "to"}
        assert common.issubset(STOPWORDS)

    def test_contains_hn_specific_words(self):
        hn_words = {"show", "ask", "tell", "hn"}
        assert hn_words.issubset(STOPWORDS)

    def test_all_lowercase(self):
        for word in STOPWORDS:
            assert word == word.lower(), f"Stopword '{word}' is not lowercase"

    def test_non_empty(self):
        assert len(STOPWORDS) >= 20


class TestEscapeLike:
    def test_no_special_chars(self):
        assert escape_like("python") == "python"

    def test_escape_percent(self):
        assert escape_like("100%") == r"100\%"

    def test_escape_underscore(self):
        assert escape_like("some_thing") == r"some\_thing"

    def test_escape_backslash(self):
        assert escape_like(r"back\slash") == r"back\\slash"

    def test_escape_order_backslash_first(self):
        # If backslash is not escaped first, a pre-existing backslash
        # before % would be double-escaped incorrectly.
        result = escape_like(r"\%")
        # backslash → \\, then % → \%  =>  \\\%
        assert result == r"\\\%"

    def test_escape_all_specials(self):
        result = escape_like(r"a%b_c\d")
        assert result == r"a\%b\_c\\d"

    def test_empty_string(self):
        assert escape_like("") == ""

    def test_multiple_percent(self):
        assert escape_like("%%") == r"\%\%"

    def test_multiple_underscore(self):
        assert escape_like("__init__") == r"\_\_init\_\_"


class TestNormalizeKeyword:
    def test_lowercase(self):
        assert normalize_keyword("Python") == "python"

    def test_strip_leading_trailing_spaces(self):
        assert normalize_keyword("  rust  ") == "rust"

    def test_strip_and_lowercase(self):
        assert normalize_keyword("  FastAPI  ") == "fastapi"

    def test_empty_string(self):
        assert normalize_keyword("") == ""

    def test_already_normalized(self):
        assert normalize_keyword("golang") == "golang"

    def test_preserves_internal_spaces(self):
        assert normalize_keyword("  machine learning  ") == "machine learning"

    def test_all_uppercase(self):
        assert normalize_keyword("AI") == "ai"


class TestIsValidKeyword:
    def test_valid_simple(self):
        assert is_valid_keyword("python") is True

    def test_valid_with_spaces(self):
        assert is_valid_keyword("machine learning") is True

    def test_valid_numbers(self):
        assert is_valid_keyword("gpt4") is True

    def test_valid_hyphen(self):
        assert is_valid_keyword("open-source") is True

    def test_valid_exactly_100_chars(self):
        assert is_valid_keyword("a" * 100) is True

    def test_invalid_empty_string(self):
        assert is_valid_keyword("") is False

    def test_invalid_over_100_chars(self):
        assert is_valid_keyword("a" * 101) is False

    def test_invalid_control_char_null(self):
        assert is_valid_keyword("hello\x00world") is False

    def test_invalid_control_char_newline(self):
        assert is_valid_keyword("hello\nworld") is False

    def test_invalid_control_char_tab(self):
        assert is_valid_keyword("hello\tworld") is False

    def test_invalid_control_char_0x1f(self):
        assert is_valid_keyword("hello\x1fworld") is False

    def test_valid_char_0x20_space(self):
        # 0x20 is space, which is NOT a control char (range is 0x00-0x1F)
        assert is_valid_keyword("hello world") is True

    def test_invalid_whitespace_only_after_normalize(self):
        # A string of spaces normalizes to empty -> invalid
        assert is_valid_keyword("   ") is False

    def test_valid_unicode(self):
        assert is_valid_keyword("Rust lang") is True
