import json
import uuid
import random
import requests
from typing import Dict, Any, Optional
from config.settings import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
    LLM_PROVIDER,
    LLM_MODEL,
    FALLBACK_QUOTES_PATH,
    APP_NAME,
    APP_TAGLINE
)
from config.prompts import (
    SYSTEM_INSTRUCTION,
    QUOTE_GENERATION_PROMPT,
    CATEGORIES
)
from core.deduplicator import is_duplicate
from core.master_library import MasterQuoteLibrary
from database.db import save_quote, log_event


def clean_json_response(raw_text: str) -> Dict[str, Any]:
    """Strips markdown backticks and loads JSON safely."""
    text = raw_text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return json.loads(text.strip())


def generate_with_gemini(category: str) -> Optional[Dict[str, Any]]:
    """Generates structured motivational content using the free Gemini API."""
    if not GEMINI_API_KEY:
        return None

    # Using Gemini 1.5/2.0 API with structured JSON output
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{LLM_MODEL}:generateContent?key={GEMINI_API_KEY}"
    prompt = QUOTE_GENERATION_PROMPT.format(category=category)

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
        "systemInstruction": {
            "parts": [
                {"text": SYSTEM_INSTRUCTION}
            ]
        },
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.8,
            "maxOutputTokens": 800
        }
    }

    headers = {"Content-Type": "application/json"}
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=20)
        if response.status_code == 200:
            data = response.json()
            candidate = data.get("candidates", [])[0]
            raw_text = candidate.get("content", {}).get("parts", [])[0].get("text", "")
            return clean_json_response(raw_text)
        else:
            log_event("WARNING", "content_generator", f"Gemini API returned status {response.status_code}: {response.text}")
    except Exception as e:
        log_event("ERROR", "content_generator", f"Gemini API generation failed: {str(e)}")

    return None


def generate_with_groq(category: str) -> Optional[Dict[str, Any]]:
    """Generates structured content using Groq's fast free tier."""
    if not GROQ_API_KEY:
        return None

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    prompt = QUOTE_GENERATION_PROMPT.format(category=category)

    payload = {
        "model": "llama-3.1-8b-instant",
        "messages": [
            {"role": "system", "content": SYSTEM_INSTRUCTION},
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.8,
        "max_tokens": 800
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        if response.status_code == 200:
            data = response.json()
            raw_text = data["choices"][0]["message"]["content"]
            return clean_json_response(raw_text)
        else:
            log_event("WARNING", "content_generator", f"Groq API returned status {response.status_code}: {response.text}")
    except Exception as e:
        log_event("ERROR", "content_generator", f"Groq API generation failed: {str(e)}")

    return None


def get_fallback_content(category: Optional[str] = None) -> Dict[str, Any]:
    """
    Pulls a curated quote from the offline 1,000-quote library when API keys are not provided
    or when APIs are unreachable. Ensures 100% uninterrupted continuity.
    """
    if not FALLBACK_QUOTES_PATH.exists():
        raise FileNotFoundError(f"Fallback quotes file not found at {FALLBACK_QUOTES_PATH}")

    with open(FALLBACK_QUOTES_PATH, "r", encoding="utf-8") as f:
        quotes = json.load(f)

    # Filter by category if requested, or sample across the entire library
    matched = [q for q in quotes if category and category.lower() in q.get("category", "").lower()]
    pool = matched if matched else quotes
    selected = random.choice(pool)

    quote_text = selected.get("text", "").strip()
    quote_category = selected.get("category", "Mental toughness")

    hooks = [
        "A quiet reminder for today.",
        "Read this before you doubt yourself.",
        "Stop scrolling. Think about this.",
        "Save this for the hard days.",
        "Discipline over everything.",
        "The truth about progress.",
        "Your daily mindset shift."
    ]

    captions = [
        f"You don't need endless motivation — you need consistency. Remind yourself daily with {APP_NAME}.\n\nSave this post whenever you need grounding.",
        f"Real growth is quiet. It happens in the decisions nobody else sees.\n\nKeep high-impact wisdom right on your home screen with {APP_NAME}.",
        f"Perspective changes everything. When things feel overwhelming, focus on the single next move.\n\nStay focused with daily affirmations on {APP_NAME}."
    ]

    cta = f"{APP_NAME} — {APP_TAGLINE} Link in bio to download."
    hashtags = [
        "#discipline", "#stoicism", "#mindsetshift", "#mentalstrength",
        "#wordsapp", "#dailywisdom", "#focus", "#consistency", "#reelsmotivation"
    ]

    return {
        "quote": quote_text,
        "author": selected.get("author", "Anonymous"),
        "category": quote_category,
        "hook": random.choice(hooks),
        "caption": random.choice(captions),
        "cta": cta,
        "hashtags": hashtags,
        "source": "curated_fallback"
    }


def generate_post_content(category: Optional[str] = None, max_attempts: int = 4) -> Dict[str, Any]:
    """
    Main entry point for generating content.
    1. First checks the Master Google Sheet in Google Drive for curated, approved quotes.
    2. Falls back to configured LLM (Gemini/Groq) or local fallback queue.
    """
    # Priority 1: Check Master Google Sheet in Google Drive
    try:
        master_lib = MasterQuoteLibrary()
        master_quote = master_lib.get_next_quote_for_reel()
        if master_quote:
            quote_text = master_quote["quote"]
            quote_id = master_quote["id"]
            quote_category = master_quote.get("category", "Discipline")
            hook = master_quote.get("hook", "A quiet reminder for today.")

            captions = [
                f"You don't need endless motivation — you need consistency. Remind yourself daily with {APP_NAME}.\n\nSave this post whenever you need grounding.",
                f"Real growth is quiet. It happens in the decisions nobody else sees.\n\nKeep high-impact wisdom right on your home screen with {APP_NAME}.",
                f"Perspective changes everything. When things feel overwhelming, focus on the single next move.\n\nStay focused with daily affirmations on {APP_NAME}."
            ]

            cta = f"{APP_NAME} — {APP_TAGLINE} Link in bio to download."
            hashtags = [
                "#discipline", "#stoicism", "#mindsetshift", "#mentalstrength",
                "#wordsapp", "#dailywisdom", "#focus", "#consistency", "#wordsofficialapp"
            ]

            content = {
                "id": quote_id,
                "quote": quote_text,
                "author": master_quote.get("author", "Thoughtful Tone"),
                "category": quote_category,
                "hook": hook,
                "caption": random.choice(captions),
                "cta": cta,
                "hashtags": hashtags,
                "source": "google_drive_master_vault"
            }

            save_quote(
                quote_id=quote_id,
                text=quote_text,
                author=content["author"],
                category=quote_category,
                source="google_drive_master_vault"
            )
            log_event("INFO", "content_generator", f"Loaded quote {quote_id} from Master Google Drive Vault: '{quote_text[:40]}...'")
            return content
    except Exception as e:
        log_event("WARNING", "content_generator", f"Could not pull from Master Google Sheet: {e}. Falling back to pipeline.")

    if not category:
        category = random.choice(CATEGORIES)

    content = None
    source = "curated_fallback"

    for attempt in range(max_attempts):
        if LLM_PROVIDER == "gemini" and GEMINI_API_KEY:
            content = generate_with_gemini(category)
            if content:
                source = f"gemini_{LLM_MODEL}"
        elif LLM_PROVIDER == "groq" and GROQ_API_KEY:
            content = generate_with_groq(category)
            if content:
                source = "groq_llama3"

        if not content:
            # Fallback directly
            content = get_fallback_content(category)
            source = "curated_fallback"

        quote_text = content.get("quote", "").strip()
        if not quote_text or len(quote_text.split()) < 4 or len(quote_text.split()) > 25:
            # Bad length, try again
            content = None
            continue

        # Duplicate check against DB
        dup, sim, match = is_duplicate(quote_text)
        if not dup:
            break
        else:
            log_event("INFO", "content_generator", f"Duplicate detected ({sim*100:.1f}% similar to '{match}'). Retrying...")
            content = None

    if not content:
        # Ultimate fallback
        content = get_fallback_content(category)
        source = "curated_fallback"

    quote_id = f"quote_{uuid.uuid4().hex[:12]}"
    content["id"] = quote_id
    content["source"] = source

    # Save to quotes database
    save_quote(
        quote_id=quote_id,
        text=content["quote"],
        author=content.get("author", "Anonymous"),
        category=content.get("category", category),
        source=source
    )

    return content
