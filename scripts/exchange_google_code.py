#!/usr/bin/env python3
"""
Exchanges Google OAuth Authorization Code for a permanent Refresh Token.
"""

import sys
import requests
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import BASE_DIR

CLIENT_ID = "167708707432-2i80f7dcgb4u8edkf2r16rt28hu4j2j3.apps.googleusercontent.com"
CLIENT_SECRET = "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"
REDIRECT_URI = "http://localhost"


def exchange_code(code_or_url: str):
    code = code_or_url.strip()
    if "code=" in code:
        # Extract code from URL query string
        import urllib.parse
        parsed = urllib.parse.urlparse(code)
        params = urllib.parse.parse_qs(parsed.query)
        if "code" in params:
            code = params["code"][0]
        else:
            code = code.split("code=")[1].split("&")[0]

    url = "https://oauth2.googleapis.com/token"
    payload = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI
    }

    resp = requests.post(url, data=payload)
    data = resp.json()

    if "refresh_token" in data:
        refresh_token = data["refresh_token"]
        print("SUCCESS! Got permanent refresh token:")
        print(refresh_token)

        # Update .env
        env_file = BASE_DIR / ".env"
        with open(env_file, "r") as f:
            lines = f.readlines()

        # Remove existing gdrive oauth lines if present
        new_lines = [l for l in lines if not any(k in l for k in ["GOOGLE_DRIVE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_SECRET", "GOOGLE_DRIVE_REFRESH_TOKEN"])]
        new_lines.append(f"\nGOOGLE_DRIVE_CLIENT_ID={CLIENT_ID}\n")
        new_lines.append(f"GOOGLE_DRIVE_CLIENT_SECRET={CLIENT_SECRET}\n")
        new_lines.append(f"GOOGLE_DRIVE_REFRESH_TOKEN={refresh_token}\n")

        with open(env_file, "w") as f:
            f.writelines(new_lines)
        print("Updated .env with permanent Google Drive OAuth credentials!")
        return refresh_token
    else:
        print("Failed to exchange code:", data)
        return None


if __name__ == "__main__":
    if len(sys.argv) > 1:
        exchange_code(sys.argv[1])
    else:
        print("Usage: python scripts/exchange_google_code.py <code_or_url>")
