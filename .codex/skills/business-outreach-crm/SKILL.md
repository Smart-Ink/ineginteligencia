# Business Outreach CRM

Use this repo-local workflow whenever the user asks to save businesses, mark them as visited/contacted, store notes, update status, track product interest, list follow-ups, export customer/support lists, or route saved leads from the CRM.

## Rules

- Use `scripts/crm.py` for local tracking and reporting.
- Use `scripts/denue_lookup.py import-*` when the user wants DENUE discovery saved into the CRM.
- Keep DENUE public fields separate from internal CRM notes and history.
- Never overwrite local notes/history with DENUE re-imports.
- Prefer human-readable business ids like `BIZ-0001` in follow-up chats.
- If the user wants compact in-person routes from saved leads, use `scripts/sales_route.py crm-route`.

## Core commands

```powershell
python scripts/crm.py db init
python scripts/crm.py businesses list --status interested
python scripts/crm.py businesses show --biz-id BIZ-0001
python scripts/crm.py interactions add --biz-id BIZ-0001 --type visited --channel in_person --summary "Owner interested"
python scripts/crm.py businesses link-product --biz-id BIZ-0001 --product "Gestión 360" --relation interested --status warm
python scripts/crm.py followups due
python scripts/crm.py export customers --csv output/sample_customers.csv
python scripts/sales_route.py crm-route --status follow_up --pick 4
```

## Response shape

- Prefer `BIZ-####`, name, status, product interest, follow-up date, and latest note summary.
- For updates, confirm the business id and the fields changed.
- For lists, group by status/municipality/product when the user asks.
- For support/customers, distinguish clearly between `customer`, `support`, and `follow_up` states.
