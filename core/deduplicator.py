import re
import difflib
from typing import List, Tuple
from database.db import get_all_quote_texts


def clean_text(text: str) -> str:
    """Normalizes text by lowercasing, stripping punctuation and extra whitespace."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_duplicate(candidate_text: str, similarity_threshold: float = 0.85) -> Tuple[bool, float, str]:
    """
    Checks if a candidate quote is a duplicate of any existing quote in the database.
    Returns: (is_duplicate, max_similarity, matched_quote)
    """
    cleaned_candidate = clean_text(candidate_text)
    if not cleaned_candidate:
        return True, 1.0, ""

    existing_quotes = get_all_quote_texts()
    max_sim = 0.0
    best_match = ""

    for existing in existing_quotes:
        cleaned_existing = clean_text(existing)
        if cleaned_candidate == cleaned_existing:
            return True, 1.0, existing

        # Sequence matcher for fuzzy similarity
        sim = difflib.SequenceMatcher(None, cleaned_candidate, cleaned_existing).ratio()
        if sim > max_sim:
            max_sim = sim
            best_match = existing

        if max_sim >= similarity_threshold:
            return True, max_sim, best_match

    return False, max_sim, best_match
