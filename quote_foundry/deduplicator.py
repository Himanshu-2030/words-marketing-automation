"""
Quote Deduplication Engine for Words and Thoughtful Tone.
Guarantees zero repetition, zero near-duplicates, and varied rhetorical openers.
"""

import re
import difflib
from typing import List, Dict, Any, Tuple, Set


def normalize_text(text: str) -> str:
    """Lowercases, removes punctuation and redundant whitespace."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    return " ".join(text.split())


def get_token_set(text: str) -> Set[str]:
    """Extracts significant tokens (excluding trivial stop words)."""
    stop_words = {
        "a", "an", "the", "and", "or", "but", "if", "because", "as", "what",
        "which", "this", "that", "these", "those", "is", "are", "was", "were",
        "be", "been", "being", "have", "has", "had", "do", "does", "did",
        "to", "at", "in", "for", "on", "by", "about", "with", "from", "it"
    }
    tokens = normalize_text(text).split()
    return {w for w in tokens if w not in stop_words and len(w) > 2}


def jaccard_similarity(text1: str, text2: str) -> float:
    """Calculates word-token Jaccard similarity between two texts."""
    set1 = get_token_set(text1)
    set2 = get_token_set(text2)
    if not set1 or not set2:
        return 0.0
    intersection = len(set1.intersection(set2))
    union = len(set1.union(set2))
    return intersection / union if union > 0 else 0.0


def sequence_similarity(text1: str, text2: str) -> float:
    """Calculates character sequence similarity ratio."""
    n1 = normalize_text(text1)
    n2 = normalize_text(text2)
    return difflib.SequenceMatcher(None, n1, n2).ratio()


def get_opener(text: str, n_words: int = 3) -> str:
    """Extracts first n normalized words as an opener signature."""
    words = normalize_text(text).split()
    return " ".join(words[:n_words]) if len(words) >= n_words else " ".join(words)


class QuoteDeduplicator:
    """
    Evaluates quotes against an existing corpus to prevent:
    1. Exact duplicates.
    2. Fuzzy/near duplicates (Levenshtein similarity > 0.65).
    3. Conceptual overlaps (Jaccard token similarity > 0.60).
    4. Opener clustering (too many quotes starting with the same 3 words).
    """

    def __init__(self, existing_quotes: List[str] = None):
        self.existing_corpus: List[str] = existing_quotes or []
        self._normalized_corpus: List[str] = [normalize_text(q) for q in self.existing_corpus if q]

    def add_existing(self, quotes: List[str]):
        """Adds quotes to the reference corpus."""
        for q in quotes:
            if q and q not in self.existing_corpus:
                self.existing_corpus.append(q)
                self._normalized_corpus.append(normalize_text(q))

    def check_candidate(self, candidate: str, threshold_seq: float = 0.65, threshold_jaccard: float = 0.60) -> Tuple[bool, str]:
        """
        Checks a candidate quote against the corpus.
        Returns: (is_duplicate: bool, reason: str)
        """
        norm_cand = normalize_text(candidate)
        if not norm_cand:
            return True, "Empty text"

        # 1. Exact match check
        if norm_cand in self._normalized_corpus:
            return True, "Exact match with existing quote"

        cand_tokens = get_token_set(candidate)

        # 2. Fuzzy and conceptual similarity checks
        for orig, norm_orig in zip(self.existing_corpus, self._normalized_corpus):
            # Fast check: sequence similarity
            seq_sim = difflib.SequenceMatcher(None, norm_cand, norm_orig).ratio()
            if seq_sim >= threshold_seq:
                return True, f"High sequence similarity ({int(seq_sim * 100)}%) with: '{orig}'"

            # Deep check: token overlap
            orig_tokens = get_token_set(orig)
            if cand_tokens and orig_tokens:
                intersection = len(cand_tokens.intersection(orig_tokens))
                union = len(cand_tokens.union(orig_tokens))
                jaccard = intersection / union if union > 0 else 0
                if jaccard >= threshold_jaccard:
                    return True, f"High conceptual overlap ({int(jaccard * 100)}%) with: '{orig}'"

        return False, "Unique"

    def filter_batch(self, candidate_batch: List[Dict[str, Any]], max_opener_repeats: int = 2) -> List[Dict[str, Any]]:
        """
        Filters a batch of candidates, discarding duplicates against both the corpus
        and intra-batch duplicates. Also enforces opener diversity.
        """
        unique_batch: List[Dict[str, Any]] = []
        batch_corpus = list(self.existing_corpus)
        opener_counts: Dict[str, int] = {}

        # Count openers in corpus
        for q in batch_corpus:
            op = get_opener(q)
            opener_counts[op] = opener_counts.get(op, 0) + 1

        for item in candidate_batch:
            quote_text = item.get("quote", "").strip()
            if not quote_text:
                continue

            # Check against running corpus
            is_dup, reason = self.check_candidate(quote_text)
            if is_dup:
                continue

            # Check opener clustering
            opener = get_opener(quote_text)
            if opener_counts.get(opener, 0) >= max_opener_repeats:
                continue

            # Accepted
            opener_counts[opener] = opener_counts.get(opener, 0) + 1
            batch_corpus.append(quote_text)
            self._normalized_corpus.append(normalize_text(quote_text))
            self.existing_corpus.append(quote_text)
            unique_batch.append(item)

        return unique_batch
