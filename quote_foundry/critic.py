import re
import os
import json
import requests
from typing import Dict, Any, Tuple
from quote_foundry.prompts import CRITIC_PROMPT
from database.db import log_event

# Explicitly banned patterns and clichés
BANNED_PATTERNS = [
    r"\bthe\s+\w+\s+you\s+\w+\s+is\s+the\b",  # Slot-filling "The X you Y is the..."
    r"\bbelieve\s+in\s+yourself\b",
    r"\bdream\s+big\b",
    r"\brise\s+and\s+grind\b",
    r"\byou('ve)?\s+got\s+this\b",
    r"\breach\s+for\s+the\s+stars\b",
    r"\blive\s+laugh\s+love\b",
    r"\bnever\s+give\s+up\b",
    r"\bevery\s+cloud\s+has\s+a\s+silver\b"
]


def passes_lexical_filter(text: str) -> Tuple[bool, str]:
    """Checks basic mechanical requirements: length and cliché regexes."""
    words = text.split()
    if len(words) < 5:
        return False, "Too short (< 5 words)"
    if len(words) > 18:
        return False, f"Too long ({len(words)} words, max 18)"

    text_lower = text.lower()
    for pattern in BANNED_PATTERNS:
        if re.search(pattern, text_lower):
            return False, f"Matches banned template/cliché pattern: {pattern}"

    return True, "Passed lexical check"


class QuoteCritic:
    """
    Evaluates quotes with deep editorial standards before approving into master database.
    """

    def __init__(self):
        self.gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    def evaluate_quote(self, quote: str) -> Dict[str, Any]:
        """
        Runs lexical check and AI critic assessment.
        Returns dict with: score (1-10), approved (bool), reason.
        """
        # 1. First run fast lexical filter
        ok, reason = passes_lexical_filter(quote)
        if not ok:
            return {"score": 3, "approved": False, "reason": reason}

        prompt = CRITIC_PROMPT.format(quote=quote)

        # 2. AI Critic evaluation using available LLM
        critic_data = None
        if self.gemini_key:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.gemini_key}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"}
                }
                r = requests.post(url, json=payload, timeout=15)
                if r.status_code == 200:
                    raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    critic_data = json.loads(raw)
            except Exception as e:
                log_event("WARNING", "quote_critic", f"Gemini critic check failed: {e}")

        elif self.openai_key:
            try:
                import openai
                client = openai.OpenAI(api_key=self.openai_key)
                res = client.chat.completions.create(
                    model="gpt-4o",
                    messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"}
                )
                critic_data = json.loads(res.choices[0].message.content)
            except Exception as e:
                log_event("WARNING", "quote_critic", f"OpenAI critic check failed: {e}")

        # If AI evaluation succeeded:
        if critic_data:
            score = critic_data.get("score", 7)
            is_cliche = critic_data.get("is_cliche", False)
            pattern_flag = critic_data.get("pattern_flag", False)
            approved = (score >= 8) and (not is_cliche) and (not pattern_flag)
            return {
                "score": score,
                "approved": approved,
                "reason": critic_data.get("feedback", "AI evaluated")
            }

        # Fallback heuristic score based on brevity and vocabulary
        word_count = len(quote.split())
        score = 8 if 6 <= word_count <= 14 else 7
        return {"score": score, "approved": True, "reason": "Lexical filter passed"}
