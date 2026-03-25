# ai-ticket-triage

![Python](https://img.shields.io/badge/python-3.11%2B-blue?style=flat-square)
![OpenAI](https://img.shields.io/badge/OpenAI-gpt--4o--mini-412991?style=flat-square&logo=openai)
![Airtable](https://img.shields.io/badge/Airtable-integration-18BFFF?style=flat-square&logo=airtable)
![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)

A Python script that reads unread support emails via the Gmail API, classifies them with OpenAI, and creates tagged tickets in Airtable — complete with a confidence score and suggested assignee.

---

## Overview

1. Connects to Gmail using OAuth 2.0 and fetches up to 20 unread inbox messages.
2. Sends each email (subject + body) to `gpt-4o-mini` with a structured classification prompt.
3. Parses the JSON response: `category`, `confidence`, `summary`, `suggested_assignee`.
4. If confidence ≥ 0.75, creates a record in an Airtable base with all metadata.
5. Prints a formatted summary table to stdout.

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.11+ | Tested on 3.11 and 3.12 |
| Google Cloud project | With Gmail API enabled and OAuth 2.0 credentials |
| OpenAI API key | Billing-enabled account |
| Airtable base | With a table containing the expected fields (see below) |

### Airtable table fields

Create a table with these fields (exact names):

| Field name | Type |
|---|---|
| Subject | Single line text |
| From | Single line text |
| Date | Single line text |
| Category | Single select |
| Confidence | Number |
| Summary | Long text |
| Suggested Assignee | Single line text |
| Gmail Message ID | Single line text |

---

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/rizmarkcorpuz/ai-ticket-triage.git
cd ai-ticket-triage
```

### 2. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and fill in all values:

```env
OPENAI_API_KEY=sk-...
AIRTABLE_TOKEN=pat...
AIRTABLE_BASE_ID=appXXXXXXXXXXXXXX
AIRTABLE_TABLE_NAME=Support Tickets
GMAIL_CREDENTIALS_PATH=credentials.json
```

### 4. Set up Gmail OAuth credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → APIs & Services → Credentials.
2. Create an **OAuth 2.0 Client ID** (Desktop app type).
3. Download the JSON and save it as `credentials.json` in the project root (or the path you set in `.env`).
4. Enable the **Gmail API** for your project.
5. On first run, a browser window will open for consent. A `token.json` file is saved automatically for subsequent runs.

---

## Usage

**Normal run** (classifies and writes to Airtable):

```bash
python triage.py
```

**Dry run** (classifies only — nothing is written to Airtable):

```bash
python triage.py --dry-run
```

### Example output

```
[triage] Fetching up to 20 unread emails…
[triage] Found 5 email(s).

Subject                                              Category     Conf    Status
-----------------------------------------------------------------------------------------------
API returning 500 errors on all endpoints            urgent        97%    CREATED
Double charge on my invoice this month               billing       95%    CREATED
How do I paginate results in the v2 API?             technical     91%    CREATED
Would love a dark mode option in the dashboard       general       88%    DRY-RUN (would create ticket)
Hi, just checking in on my onboarding call           general       62%    SKIP (low confidence)

[triage] Done. 5 email(s) processed.
```

---

## Customizing the Classification Prompt

The system prompt lives in `prompts/classify_ticket.txt`. Edit it to:

- **Add or rename categories** — update the bullet list and the examples section.
- **Change the assignee roster** — edit the `suggested_assignee` rule and examples.
- **Tighten or loosen the output format** — the prompt enforces strict JSON; adjust the schema comment to match any new fields.
- **Update `config.py`** — if you change `CONFIDENCE_THRESHOLD` or `MAX_EMAILS`, do it in `config.py` (or override via environment variables).

After editing the prompt, run `python triage.py --dry-run` to verify classifications before they hit Airtable.

---

## Project Structure

```
ai-ticket-triage/
├── triage.py                  # Main entry point
├── config.py                  # Configuration dict
├── prompts/
│   └── classify_ticket.txt    # OpenAI system prompt
├── requirements.txt
├── .env.example
└── README.md
```

---

## License

MIT
