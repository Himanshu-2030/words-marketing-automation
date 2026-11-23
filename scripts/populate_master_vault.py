#!/usr/bin/env python3
"""
Populates the Master Google Sheet in Google Drive with 500+ curated quotes.
"""

import sys
import io
import csv
import json
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from googleapiclient.http import MediaIoBaseUpload
from core.master_library import get_drive_service, get_master_sheet_id
from config.settings import BASE_DIR

HOOKS_BY_CATEGORY = {
    "Resilience": "Read this before you quit.",
    "Mental toughness": "A quiet reminder for today.",
    "Discipline": "Discipline over everything.",
    "Mindset": "Stop scrolling. Think about this.",
    "Focus": "The truth about progress.",
    "Growth": "Your daily perspective shift."
}


def build_master_vault():
    service = get_drive_service()
    sheet_id = get_master_sheet_id()

    if not service or not sheet_id:
        print("Google Drive service not available.")
        return

    print("Gathering curated quotes...")

    rows = []
    seen = set()
    counter = 1

    # 1. Load Personal Touch Quotes (180 quotes)
    csv_path = BASE_DIR.parent / "Quotes master/output_hf_personal/quotes_personal_touch.csv"
    if csv_path.exists():
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                t = r.get("text", "").strip()
                if t and t.lower() not in seen and len(t.split()) <= 20:
                    seen.add(t.lower())
                    category = r.get("themes", "Resilience").split("|")[0].capitalize()
                    tone = r.get("tone", "Direct").capitalize()
                    hook = HOOKS_BY_CATEGORY.get(category, "A quiet reminder for today.")

                    rows.append({
                        "ID": f"wt_{counter:03d}",
                        "Quote": t,
                        "Author": "Thoughtful Tone",
                        "Category": category,
                        "Tone": tone,
                        "Hook": hook,
                        "Approved_For_Reels": "TRUE",
                        "Used_On_IG": "FALSE",
                        "Used_At": "",
                        "In_Words_App": "TRUE"
                    })
                    counter += 1

    # 2. Load Original Words Quotes (350 quotes)
    orig_path = BASE_DIR / "fallback_content/curated_quotes.json"
    if orig_path.exists():
        with open(orig_path, "r", encoding="utf-8") as f:
            items = json.load(f)
            for q in items:
                t = q.get("text", "").strip()
                if t and t.lower() not in seen and len(t.split()) <= 18:
                    seen.add(t.lower())
                    cat = q.get("category", "Mental toughness")
                    hook = HOOKS_BY_CATEGORY.get(cat, "A quiet reminder for today.")

                    rows.append({
                        "ID": f"wt_{counter:03d}",
                        "Quote": t,
                        "Author": q.get("author", "Words"),
                        "Category": cat,
                        "Tone": "Grounded",
                        "Hook": hook,
                        "Approved_For_Reels": "TRUE",
                        "Used_On_IG": "FALSE",
                        "Used_At": "",
                        "In_Words_App": "TRUE"
                    })
                    counter += 1
                if counter > 500:
                    break

    print(f"Compiled {len(rows)} Master Quotes!")

    # Write to CSV in-memory
    output = io.StringIO()
    fieldnames = [
        "ID", "Quote", "Author", "Category", "Tone", "Hook",
        "Approved_For_Reels", "Used_On_IG", "Used_At", "In_Words_App"
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

    print("Uploading to Master Google Sheet in Google Drive...")
    media = MediaIoBaseUpload(io.BytesIO(output.getvalue().encode("utf-8")), mimetype="text/csv", resumable=False)
    service.files().update(fileId=sheet_id, media_body=media).execute()

    print("\n🎉 MASTER VAULT POPULATED SUCCESSFULLY!")
    print(f"Spreadsheet Link: https://docs.google.com/spreadsheets/d/{sheet_id}/edit")
    print(f"Total Quotes Uploaded: {len(rows)}")


if __name__ == "__main__":
    build_master_vault()
