"""Keyword utility functions for the HN Dashboard backend.

Provides stopword filtering, LIKE-pattern escaping, normalization,
and validation for search keywords.
"""

STOPWORDS: frozenset[str] = frozenset(
    {
        # Articles and determiners
        "a",
        "an",
        "the",
        # Conjunctions
        "and",
        "but",
        "or",
        "nor",
        "for",
        "yet",
        "so",
        # Prepositions
        "at",
        "by",
        "in",
        "of",
        "on",
        "to",
        "up",
        "as",
        "into",
        "from",
        "with",
        "about",
        "against",
        "between",
        "through",
        "during",
        "before",
        "after",
        "above",
        "below",
        "out",
        "off",
        "over",
        "under",
        "again",
        "then",
        "once",
        # Pronouns
        "i",
        "me",
        "my",
        "we",
        "our",
        "you",
        "your",
        "he",
        "him",
        "his",
        "she",
        "her",
        "it",
        "its",
        "they",
        "them",
        "their",
        "this",
        "that",
        "these",
        "those",
        "who",
        "which",
        "what",
        # Auxiliary and common verbs
        "is",
        "am",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "have",
        "has",
        "had",
        "do",
        "does",
        "did",
        "will",
        "would",
        "could",
        "should",
        "may",
        "might",
        "shall",
        "can",
        "need",
        "dare",
        "get",
        "got",
        "go",
        "make",
        "use",
        "used",
        # Common adverbs / adjectives
        "not",
        "no",
        "only",
        "just",
        "also",
        "very",
        "more",
        "most",
        "some",
        "any",
        "all",
        "each",
        "few",
        "many",
        "much",
        "other",
        "such",
        "own",
        "same",
        "than",
        "too",
        "how",
        "when",
        "where",
        "why",
        "both",
        "here",
        "there",
        "if",
        "while",
        "although",
        "because",
        "since",
        "unless",
        "until",
        "though",
        # HN-specific words
        "show",
        "ask",
        "tell",
        "hn",
        "news",
        "hacker",
        "post",
        "comment",
        "comments",
        "thread",
        "launch",
        "new",
        "old",
        "job",
        "jobs",
        "hiring",
        "freelancer",
        "seeking",
    }
)


def escape_like(keyword: str) -> str:
    """Escape LIKE pattern special characters for SQLite queries.

    Processes characters in a strict order to avoid double-escaping:
    backslash first, then percent, then underscore.

    Args:
        keyword: The raw keyword string to escape.

    Returns:
        The keyword with ``\\``, ``%``, and ``_`` escaped using a
        backslash prefix.
    """
    keyword = keyword.replace("\\", "\\\\")
    keyword = keyword.replace("%", "\\%")
    keyword = keyword.replace("_", "\\_")
    return keyword


def normalize_keyword(keyword: str) -> str:
    """Strip whitespace and lowercase a keyword.

    Args:
        keyword: The raw keyword string.

    Returns:
        The keyword stripped of leading/trailing whitespace and
        converted to lowercase.
    """
    return keyword.strip().lower()


def is_valid_keyword(keyword: str) -> bool:
    """Validate a keyword before use in search queries.

    A keyword is considered invalid if any of the following hold:

    * It is empty (or becomes empty after normalization).
    * It exceeds 100 characters.
    * It contains ASCII control characters (code points 0x00–0x1F).

    Args:
        keyword: The keyword to validate.

    Returns:
        ``True`` if the keyword is valid, ``False`` otherwise.
    """
    normalized = normalize_keyword(keyword)
    if not normalized:
        return False
    if len(normalized) > 100:
        return False
    # Reject any ASCII control character (0x00 through 0x1F inclusive)
    if any(ord(ch) <= 0x1F for ch in normalized):
        return False
    return True
