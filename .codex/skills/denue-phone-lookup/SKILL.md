# DENUE Phone Lookup

Use this repo-local workflow whenever the user asks for public business phone numbers, public business lists, named business lookup, nearby business search, or DENUE-based discovery in Chihuahua.

## Rules

- Use `scripts/denue_lookup.py` first for public discovery.
- Use the official DENUE API only; do not scrape the DENUE map UI.
- Default searches to Chihuahua (`08`) unless the user specifies another entity.
- Never invent missing phone numbers, emails, or websites.
- If the user asks to keep or track businesses after discovery, switch to the CRM workflow in `.codex/skills/business-outreach-crm/`.
- When results are large, offer CSV or JSON export.

## Commands

```powershell
python scripts/denue_lookup.py search --query "<giro>" --municipality "Chihuahua" --only-with-phone --limit 25
python scripts/denue_lookup.py name --query "<nombre>" --entity 08 --limit 10
python scripts/denue_lookup.py nearby --query "<giro>" --lat <lat> --lon <lon> --radius-km 3 --only-with-phone
python scripts/denue_lookup.py detail --id <denue_id>
```

## Response shape

- Return establishment name, phone, activity, municipality/locality, address, website/email if present, and DENUE id.
- If a phone is missing, say `unavailable in DENUE`.
- Mention when nearby results are approximate because DENUE proximity fallback used client-side distance filtering.
