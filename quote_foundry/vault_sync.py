"""
Quote Foundry Vault Synchronizer.
Runs the complete synthesis pipeline: Generation -> Lexical Check -> AI Critic -> Deduplication -> Master Google Sheet & Local SQLite.
"""

import sys
import json
from pathlib import Path
from typing import List, Dict, Any, Optional

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from quote_foundry.generator import QuoteGenerator
from quote_foundry.critic import QuoteCritic, passes_lexical_filter
from quote_foundry.deduplicator import QuoteDeduplicator
from core.master_library import MasterQuoteLibrary
from database.db import get_connection, get_all_quote_texts, save_quote, log_event


class VaultSync:
    """
    Coordinates quote creation, editorial review, and cloud synchronization.
    """

    def __init__(self):
        self.generator = QuoteGenerator()
        self.critic = QuoteCritic()
        self.master_lib = MasterQuoteLibrary()

    def load_existing_quote_texts(self) -> List[str]:
        """Loads all existing quotes from Google Sheet and local SQLite for deduplication."""
        existing_texts: List[str] = []

        # 1. From Google Sheet
        try:
            sheet_quotes = self.master_lib.fetch_all_quotes()
            for sq in sheet_quotes:
                t = sq.get("Quote", "").strip()
                if t:
                    existing_texts.append(t)
        except Exception as e:
            log_event("WARNING", "vault_sync", f"Could not fetch from Google Sheet: {e}")

        # 2. From Local SQLite
        try:
            local_texts = get_all_quote_texts()
            for t in local_texts:
                if t and t not in existing_texts:
                    existing_texts.append(t)
        except Exception as e:
            log_event("WARNING", "vault_sync", f"Could not fetch from SQLite: {e}")

        return existing_texts

    def craft_and_curate(
        self,
        category: str = "Discipline & Execution",
        count: int = 10,
        min_critic_score: int = 8
    ) -> List[Dict[str, Any]]:
        """
        Runs the full pipeline:
        1. Generate candidates via LLM
        2. Lexical & banned-pattern filter
        3. Ruthless AI Critic evaluation
        4. Deduplication against existing corpus + intra-batch
        """
        log_event("INFO", "vault_sync", f"Starting craft run: {count} quotes for category '{category}'")

        # 1. Generate candidate pool (request slightly more to account for critic filtering)
        raw_candidates = self.generator.generate_batch(category=category, count=max(count, 10))
        if not raw_candidates:
            log_event("ERROR", "vault_sync", "No candidates produced by generator.")
            return []

        # 2. Lexical check
        lexical_passed: List[Dict[str, Any]] = []
        for cand in raw_candidates:
            q_text = cand.get("quote", "").strip()
            ok, reason = passes_lexical_filter(q_text)
            if ok:
                lexical_passed.append(cand)
            else:
                log_event("DEBUG", "vault_sync", f"Rejected by lexical check: '{q_text}' ({reason})")

        # 3. AI Critic evaluation
        critic_approved: List[Dict[str, Any]] = []
        for item in lexical_passed:
            eval_res = self.critic.evaluate_quote(item["quote"])
            item["critic_score"] = eval_res["score"]
            item["critic_feedback"] = eval_res["reason"]
            if eval_res["score"] >= min_critic_score and eval_res.get("approved", True):
                critic_approved.append(item)
            else:
                log_event("DEBUG", "vault_sync", f"Rejected by critic (Score {eval_res['score']}): '{item['quote']}'")

        # 4. Deduplication
        existing_texts = self.load_existing_quote_texts()
        dedup = QuoteDeduplicator(existing_texts)
        final_quotes = dedup.filter_batch(critic_approved)

        log_event("INFO", "vault_sync", f"Curation complete: {len(final_quotes)} approved of {len(raw_candidates)} generated.")
        return final_quotes[:count]

    def sync_to_vault(self, approved_quotes: List[Dict[str, Any]]) -> int:
        """
        Syncs approved quotes to:
        1. Google Sheet in Google Drive (Master Library)
        2. Local SQLite DB
        3. Backup JSON file
        """
        if not approved_quotes:
            return 0

        # 1. Google Sheet
        appended_count = self.master_lib.append_quotes(approved_quotes)

        # 2. SQLite local database
        try:
            import uuid
            for q in approved_quotes:
                qid = str(uuid.uuid4())[:8]
                save_quote(
                    quote_id=qid,
                    text=q.get("quote", "").strip(),
                    author=q.get("author", "Words"),
                    category=q.get("category", "Mindset"),
                    source="quote_foundry"
                )
            log_event("INFO", "vault_sync", f"Saved {len(approved_quotes)} quotes to local SQLite.")
        except Exception as e:
            log_event("WARNING", "vault_sync", f"SQLite save error: {e}")

        # 3. Local JSON backup
        backup_path = BASE_DIR / "data/foundry_quotes_archive.json"
        existing_archive = []
        if backup_path.exists():
            try:
                with open(backup_path, "r", encoding="utf-8") as f:
                    existing_archive = json.load(f)
            except Exception:
                existing_archive = []

        existing_archive.extend(approved_quotes)
        with open(backup_path, "w", encoding="utf-8") as f:
            json.dump(existing_archive, f, indent=2, ensure_ascii=False)

        return appended_count
