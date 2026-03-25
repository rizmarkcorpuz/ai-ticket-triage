"""
Central configuration for ai-ticket-triage.
Override individual values via environment variables or .env where needed;
this file provides sensible defaults.
"""

import os

CONFIG: dict = {
    # Airtable
    "AIRTABLE_BASE_ID": os.getenv("AIRTABLE_BASE_ID", "appXXXXXXXXXXXXXX"),
    "AIRTABLE_TABLE_NAME": os.getenv("AIRTABLE_TABLE_NAME", "Support Tickets"),

    # Gmail — standard query for unread messages in the primary inbox
    "GMAIL_QUERY": "is:unread in:inbox",

    # OpenAI
    "OPENAI_MODEL": "gpt-4o-mini",

    # Processing limits
    "MAX_EMAILS": 20,

    # Only create Airtable tickets when the model confidence exceeds this value
    "CONFIDENCE_THRESHOLD": 0.75,
}
