import os
import json
import requests
from typing import List, Dict, Any, Optional
from quote_foundry.prompts import FOUNDRY_SYSTEM_PROMPT, CRAFTING_BATCH_PROMPT
from database.db import log_event


def clean_json_list(raw_text: str) -> List[Dict[str, Any]]:
    """Strips markdown and parses JSON array safely."""
    text = raw_text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    data = json.loads(text.strip())
    if isinstance(data, dict) and "quotes" in data:
        return data["quotes"]
    if isinstance(data, list):
        return data
    return []


class QuoteGenerator:
    """
    Multi-model AI Quote Generator.
    Supports Anthropic (Claude), OpenAI (GPT-4o), Google (Gemini), and Groq.
    """

    def __init__(self):
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.groq_key = os.getenv("GROQ_API_KEY", "").strip()

    def generate_batch(self, category: str = "Discipline & Focus", count: int = 10) -> List[Dict[str, Any]]:
        """
        Attempts generation with best available AI provider.
        """
        prompt = CRAFTING_BATCH_PROMPT.format(category=category, count=count)

        # 1. Try Anthropic Claude if key exists (Highest literary quality)
        if self.anthropic_key:
            try:
                import anthropic
                client = anthropic.Anthropic(api_key=self.anthropic_key)
                response = client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=2000,
                    system=FOUNDRY_SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": prompt}]
                )
                raw = response.content[0].text
                quotes = clean_json_list(raw)
                if quotes:
                    log_event("INFO", "quote_foundry", f"Generated {len(quotes)} quotes via Claude 3.5 Sonnet.")
                    return quotes
            except Exception as e:
                log_event("WARNING", "quote_foundry", f"Claude generation failed: {e}")

        # 2. Try OpenAI GPT-4o if key exists
        if self.openai_key:
            try:
                import openai
                client = openai.OpenAI(api_key=self.openai_key)
                response = client.chat.completions.create(
                    model="gpt-4o",
                    messages=[
                        {"role": "system", "content": FOUNDRY_SYSTEM_PROMPT},
                        {"role": "user", "content": prompt}
                    ],
                    response_format={"type": "json_object"}
                )
                raw = response.choices[0].message.content
                quotes = clean_json_list(raw)
                if quotes:
                    log_event("INFO", "quote_foundry", f"Generated {len(quotes)} quotes via GPT-4o.")
                    return quotes
            except Exception as e:
                log_event("WARNING", "quote_foundry", f"OpenAI generation failed: {e}")

        # 3. Try Google Gemini (Free API)
        if self.gemini_key:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.gemini_key}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "systemInstruction": {"parts": [{"text": FOUNDRY_SYSTEM_PROMPT}]},
                    "generationConfig": {"responseMimeType": "application/json"}
                }
                r = requests.post(url, json=payload, timeout=30)
                if r.status_code == 200:
                    raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    quotes = clean_json_list(raw)
                    if quotes:
                        log_event("INFO", "quote_foundry", f"Generated {len(quotes)} quotes via Gemini 1.5 Flash.")
                        return quotes
            except Exception as e:
                log_event("WARNING", "quote_foundry", f"Gemini generation failed: {e}")

        # 4. Try Groq (Free high-speed Llama 3.3 70B)
        if self.groq_key:
            try:
                headers = {
                    "Authorization": f"Bearer {self.groq_key}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {"role": "system", "content": FOUNDRY_SYSTEM_PROMPT},
                        {"role": "user", "content": prompt}
                    ],
                    "response_format": {"type": "json_object"}
                }
                r = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload, timeout=20)
                if r.status_code == 200:
                    raw = r.json()["choices"][0]["message"]["content"]
                    quotes = clean_json_list(raw)
                    if quotes:
                        log_event("INFO", "quote_foundry", f"Generated {len(quotes)} quotes via Groq Llama 3.3.")
                        return quotes
            except Exception as e:
                log_event("WARNING", "quote_foundry", f"Groq generation failed: {e}")

        # 5. Fallback curated seed pool (Strictly adhering to the 6 architectures, 0 clichés)
        log_event("WARNING", "quote_foundry", "No active LLM API key detected. Using de-novo architectural aphorism bank.")
        return self._fallback_architectural_pool(category, count)

    def _fallback_architectural_pool(self, category: str, count: int) -> List[Dict[str, Any]]:
        """
        Original, hand-crafted aphorisms strictly embodying the 6 brand architectures.
        100% free of templates, copyright-safe, and under 18 words.
        """
        pool = [
            # The Paradox
            {"quote": "You can be completely exhausted and still be unbreakable. They are not opposites.", "category": category, "tone": "Direct", "architecture": "The Paradox", "hook": "Read this if you're tired."},
            {"quote": "True freedom feels heavy at first because there is nobody left to blame.", "category": category, "tone": "Grounded", "architecture": "The Paradox", "hook": "The quiet truth about freedom."},
            {"quote": "The heavier the burden you carry willingly, the lighter everyday panic becomes.", "category": category, "tone": "Stoic", "architecture": "The Paradox", "hook": "Why weight builds peace."},
            {"quote": "Silence is not empty. It is simply full of answers you refuse to hear.", "category": category, "tone": "Thoughtful", "architecture": "The Paradox", "hook": "Listen to the silence."},

            # The Mirror
            {"quote": "You are not waiting for clarity. You are waiting for certainty, and certainty never arrives.", "category": category, "tone": "Direct", "architecture": "The Mirror", "hook": "Stop waiting for clarity."},
            {"quote": "You do not lack discipline. You simply made comfort your highest priority.", "category": category, "tone": "Direct", "architecture": "The Mirror", "hook": "An uncomfortable mirror."},
            {"quote": "Overthinking is just fear disguised as high intellectual preparation.", "category": category, "tone": "Bold", "architecture": "The Mirror", "hook": "Why you overthink."},
            {"quote": "You protect your excuses because losing them would mean confronting your actual potential.", "category": category, "tone": "Direct", "architecture": "The Mirror", "hook": "The real reason you hesitate."},

            # The Cold Fact
            {"quote": "Time heals nothing. It only measures whether you did the work or didn't.", "category": category, "tone": "Cold", "architecture": "The Cold Fact", "hook": "Time heals nothing."},
            {"quote": "Nobody is coming to save your year. The calendar is entirely indifferent.", "category": category, "tone": "Direct", "architecture": "The Cold Fact", "hook": "A quiet reminder."},
            {"quote": "The gap between intention and execution is where self-respect quietly bleeds out.", "category": category, "tone": "Grounded", "architecture": "The Cold Fact", "hook": "Where confidence is lost."},
            {"quote": "Doubt is cheap. Everyone has it. Mastery is doing the hour anyway.", "category": category, "tone": "Bold", "architecture": "The Cold Fact", "hook": "Doubt is cheap."},

            # The Micro-Action
            {"quote": "Stop renegotiating with your alarm. Win the first sixty seconds of consciousness.", "category": category, "tone": "Direct", "architecture": "The Micro-Action", "hook": "Win the first 60 seconds."},
            {"quote": "Do not seek motivation. Touch the desk, open the file, and breathe.", "category": category, "tone": "Grounded", "architecture": "The Micro-Action", "hook": "Skip the motivation."},
            {"quote": "Close the tabs. The work you fear requires ninety uninterrupted minutes, not research.", "category": category, "tone": "Direct", "architecture": "The Micro-Action", "hook": "Close the tabs."},
            {"quote": "Action cures hesitation faster than three months of philosophical journaling.", "category": category, "tone": "Bold", "architecture": "The Micro-Action", "hook": "Action over overthinking."},

            # The Solitude Axiom
            {"quote": "Stop seeking applause from people whose lives you would never want to live.", "category": category, "tone": "Steady", "architecture": "The Solitude Axiom", "hook": "Stop seeking applause."},
            {"quote": "Private standards destroy public insecurity. Decide who you are in an empty room.", "category": category, "tone": "Direct", "architecture": "The Solitude Axiom", "hook": "Private standards."},
            {"quote": "Loneliness is hunger for validation. Solitude is the harvest of self-containment.", "category": category, "tone": "Thoughtful", "architecture": "The Solitude Axiom", "hook": "Loneliness vs Solitude."},
            {"quote": "Build a life so quiet that peace is the loudest thing in it.", "category": category, "tone": "Grounded", "architecture": "The Solitude Axiom", "hook": "The quiet life."},

            # The Reframing
            {"quote": "Feeling unqualified is just your ambition outgrowing your current comfort zone.", "category": category, "tone": "Steady", "architecture": "The Reframing", "hook": "If you feel unqualified."},
            {"quote": "Fatigue is proof of expenditure, not a signal to abandon the mission.", "category": category, "tone": "Stoic", "architecture": "The Reframing", "hook": "What fatigue really means."},
            {"quote": "Resistance is not a wall. It is the compass pointing at your next threshold.", "category": category, "tone": "Bold", "architecture": "The Reframing", "hook": "The law of resistance."},
            {"quote": "Pain is simply information asking for a more disciplined response.", "category": category, "tone": "Direct", "architecture": "The Reframing", "hook": "How to handle pressure."}
        ]
        return pool[:count]

