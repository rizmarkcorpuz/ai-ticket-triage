#!/usr/bin/env python3
"""
ai-ticket-triage: Reads unread support emails via Gmail API,
classifies them with OpenAI, and creates tagged tickets in Airtable.
"""

import argparse
import base64
import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from openai import OpenAI

from config import CONFIG

# Gmail API scope — read-only is sufficient
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def get_gmail_service(credentials_path: str):
    """Authenticate with Gmail API and return a service object."""
    token_path = Path(credentials_path).parent / "token.json"
    creds = None

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as exc:
                print(f"[auth] Token refresh failed: {exc}. Re-authenticating.")
                creds = None

        if not creds:
            if not Path(credentials_path).exists():
                sys.exit(
                    f"[error] Gmail credentials file not found: {credentials_path}\n"
                    "Download it from Google Cloud Console and set GMAIL_CREDENTIALS_PATH in .env"
                )
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
            creds = flow.run_local_server(port=0)

        token_path.write_text(creds.to_json())

    return build("gmail", "v1", credentials=creds)


# ---------------------------------------------------------------------------
# Gmail helpers
# ---------------------------------------------------------------------------

def fetch_unread_emails(service, query: str, max_results: int) -> list[dict]:
    """Return a list of parsed email dicts from Gmail."""
    results = (
        service.users()
        .messages()
        .list(userId="me", q=query, maxResults=max_results)
        .execute()
    )
    messages = results.get("messages", [])
    emails = []

    for msg_ref in messages:
        try:
            msg = (
                service.users()
                .messages()
                .get(userId="me", id=msg_ref["id"], format="full")
                .execute()
            )
            headers = {h["name"]: h["value"] for h in msg["payload"]["headers"]}
            body = _extract_body(msg["payload"])
            emails.append(
                {
                    "id": msg_ref["id"],
                    "subject": headers.get("Subject", "(no subject)"),
                    "from": headers.get("From", ""),
                    "date": headers.get("Date", ""),
                    "body": body[:2000],  # truncate to keep prompt size manageable
                }
            )
        except Exception as exc:
            print(f"[gmail] Could not fetch message {msg_ref['id']}: {exc}")

    return emails


def _extract_body(payload: dict) -> str:
    """Recursively extract plain-text body from a Gmail message payload."""
    if payload.get("mimeType") == "text/plain":
        data = payload.get("body", {}).get("data", "")
        return base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")

    for part in payload.get("parts", []):
        text = _extract_body(part)
        if text:
            return text

    return ""


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

def classify_email(client: OpenAI, email: dict, system_prompt: str) -> dict | None:
    """Send email to OpenAI for classification. Returns parsed JSON or None."""
    user_message = (
        f"Subject: {email['subject']}\n"
        f"From: {email['from']}\n"
        f"Date: {email['date']}\n\n"
        f"{email['body']}"
    )

    try:
        response = client.chat.completions.create(
            model=CONFIG["OPENAI_MODEL"],
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        raw = response.choices[0].message.content
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"[openai] JSON parse error for email '{email['subject']}': {exc}")
    except Exception as exc:
        print(f"[openai] API error for email '{email['subject']}': {exc}")

    return None


# ---------------------------------------------------------------------------
# Airtable
# ---------------------------------------------------------------------------

def create_airtable_ticket(classification: dict, email: dict, token: str) -> bool:
    """POST a new record to Airtable. Returns True on success."""
    url = (
        f"https://api.airtable.com/v0/"
        f"{CONFIG['AIRTABLE_BASE_ID']}/{CONFIG['AIRTABLE_TABLE_NAME']}"
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    record = {
        "fields": {
            "Subject": email["subject"],
            "From": email["from"],
            "Date": email["date"],
            "Category": classification.get("category", "general"),
            "Confidence": classification.get("confidence", 0.0),
            "Summary": classification.get("summary", ""),
            "Suggested Assignee": classification.get("suggested_assignee", ""),
            "Gmail Message ID": email["id"],
        }
    }

    try:
        resp = requests.post(url, headers=headers, json=record, timeout=10)
        resp.raise_for_status()
        return True
    except requests.HTTPError as exc:
        print(f"[airtable] HTTP error: {exc} — {resp.text}")
    except Exception as exc:
        print(f"[airtable] Request failed: {exc}")

    return False


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Triage unread support emails using OpenAI and log them to Airtable."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Classify emails but do NOT write to Airtable.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    load_dotenv()

    openai_key = os.getenv("OPENAI_API_KEY")
    airtable_token = os.getenv("AIRTABLE_TOKEN")
    credentials_path = os.getenv("GMAIL_CREDENTIALS_PATH", "credentials.json")

    if not openai_key:
        sys.exit("[error] OPENAI_API_KEY not set in environment / .env")
    if not airtable_token and not args.dry_run:
        sys.exit("[error] AIRTABLE_TOKEN not set in environment / .env")

    # Load classification prompt
    prompt_path = Path(__file__).parent / "prompts" / "classify_ticket.txt"
    if not prompt_path.exists():
        sys.exit(f"[error] Prompt file not found: {prompt_path}")
    system_prompt = prompt_path.read_text(encoding="utf-8").strip()

    client = OpenAI(api_key=openai_key)
    gmail_service = get_gmail_service(credentials_path)

    print(f"[triage] Fetching up to {CONFIG['MAX_EMAILS']} unread emails…")
    emails = fetch_unread_emails(gmail_service, CONFIG["GMAIL_QUERY"], CONFIG["MAX_EMAILS"])
    print(f"[triage] Found {len(emails)} email(s).\n")

    results = []
    for email in emails:
        classification = classify_email(client, email, system_prompt)
        if not classification:
            continue

        confidence = classification.get("confidence", 0.0)
        category = classification.get("category", "general")
        summary = classification.get("summary", "")

        status = "SKIP (low confidence)"
        if confidence >= CONFIG["CONFIDENCE_THRESHOLD"]:
            if args.dry_run:
                status = "DRY-RUN (would create ticket)"
            else:
                success = create_airtable_ticket(classification, email, airtable_token)
                status = "CREATED" if success else "FAILED"

        results.append(
            {
                "subject": email["subject"][:50],
                "category": category,
                "confidence": f"{confidence:.0%}",
                "status": status,
                "summary": summary,
            }
        )

    # Print summary table
    print(f"{'Subject':<52} {'Category':<12} {'Conf':>6}  {'Status'}")
    print("-" * 95)
    for r in results:
        print(
            f"{r['subject']:<52} {r['category']:<12} {r['confidence']:>6}  {r['status']}"
        )
    print(f"\n[triage] Done. {len(results)} email(s) processed.")


if __name__ == "__main__":
    main()
