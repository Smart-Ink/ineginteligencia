# DENUE + SQLite CRM for Chihuahua

This repo is a local-first business discovery and tracking toolkit for Chihuahua, Chihuahua, Mexico.

It has two layers:

- `denue_tool/`: public business discovery using the official INEGI DENUE API
- `crm_tool/`: a lightweight local CRM in SQLite for visits, calls, product interest, follow-ups, customers, and support

The route planner still exists as a secondary tool. You can route live DENUE candidates or saved CRM leads with Google Maps links.

## What The DENUE Tool Does

`scripts/denue_lookup.py` wraps the official DENUE endpoints:

- `consulta/buscar`
  proximity search around coordinates
- `consulta/nombre`
  search by establishment or business/legal name
- `consulta/buscarEntidad`
  broad category or keyword search inside a state/entity
- `consulta/ficha`
  detail lookup by DENUE establishment id

Default entity is Chihuahua (`08`) unless you override it.

If DENUE proximity fails because of INEGI protocol issues, the repo falls back to `buscarEntidad` plus municipality and client-side distance filtering. It still stays on official DENUE data only.

## What The Local CRM Does

`scripts/crm.py` stores local business state in SQLite:

- discovered businesses imported from DENUE
- manually created businesses
- calls, visits, WhatsApp, demos, sales, support, and notes
- product links such as offered, interested, quoted, purchased, or support
- tags like `hot`, `route-centro`, `priority`, or `lead_temperature`
- follow-up dates and status summaries
- customer and support tracking

The CRM database is local-first and defaults to:

```text
data/chihuahua_crm.sqlite3
```

## Token Setup

Copy `.env.example` to `.env` and set:

```powershell
Copy-Item .env.example .env
$env:INEGI_DENUE_TOKEN="tu_token_real"
```

The repo reads `INEGI_DENUE_TOKEN` from environment or local `.env`. It does not hardcode the token.

## Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Initialize The Database

```powershell
python scripts/crm.py db init
```

This creates the schema and seeds example products:

- Gestión 360
- ChefIA — Plan Esencial
- ChefIA — Plan Anual
- NomIA
- NovaMind
- Smart Ink Automation
- DronShots CUU

## DENUE Search Commands

```powershell
python scripts/denue_lookup.py search --query "ferreteria" --municipality "Chihuahua" --only-with-phone --limit 25
python scripts/denue_lookup.py name --query "Farmacia Guadalajara" --entity 08 --limit 10
python scripts/denue_lookup.py nearby --query "veterinaria" --lat 28.6353 --lon -106.0889 --radius-m 3000 --only-with-phone
python scripts/denue_lookup.py detail --id 1234567890
```

## Import DENUE Results Into The CRM

```powershell
python scripts/denue_lookup.py import-search --query "ferreteria" --municipality "Chihuahua" --limit 50
python scripts/denue_lookup.py import-search --query "veterinaria" --municipality "Chihuahua" --product "Gestión 360" --relation offered --status discovered
python scripts/denue_lookup.py import-search --query "restaurante" --municipality "Chihuahua" --product CHEFIA-ESENCIAL --relation offered --status discovered
python scripts/denue_lookup.py import-search --query "manufactura" --municipality "Chihuahua" --product NOMIA --relation offered --status discovered
python scripts/denue_lookup.py import-name --query "Farmacia Guadalajara"
python scripts/denue_lookup.py import-nearby --query "papeleria" --lat 28.6353 --lon -106.0889 --radius-km 3 --tag centro
```

Import behavior:

- deduplicates primarily by `denue_id`
- falls back to name+phone+municipality, then name+address+municipality
- updates only DENUE-managed public fields when incoming DENUE values are non-empty
- never overwrites local notes, interactions, tags, follow-up state, customer state, or product history

## CRM Commands

### Businesses

```powershell
python scripts/crm.py businesses list
python scripts/crm.py businesses list --status interested --municipality "Chihuahua"
python scripts/crm.py businesses list --product "Gestión 360" --relation interested --tag hot
python scripts/crm.py businesses list --product CHEFIA-ESENCIAL --relation interested --municipality "Chihuahua"
python scripts/crm.py businesses list --product NOMIA --relation offered --municipality "Chihuahua"
python scripts/crm.py businesses show --biz-id BIZ-0001
python scripts/crm.py businesses add --name "Papeleria Centro" --municipality "Chihuahua" --phone "614..."
python scripts/crm.py businesses update --biz-id BIZ-0001 --status follow_up --follow-up-needed --follow-up-date 2026-04-22
```

### Interactions

```powershell
python scripts/crm.py interactions add --biz-id BIZ-0001 --type visited --channel in_person --summary "Owner interested in Gestión 360" --next-follow-up-date 2026-04-22
python scripts/crm.py interactions history --biz-id BIZ-0001
```

Interaction side effects:

- `visited` updates visit counters and contact summaries
- `sale` sets `current_status=customer` and `is_customer=1`
- `support` sets `support_status=requested` when missing
- a `next_follow_up_date` marks the business as needing follow-up

### Products And Tags

```powershell
python scripts/crm.py products list
python scripts/crm.py businesses link-product --biz-id BIZ-0001 --product "Gestión 360" --relation interested --status warm --interest-level high
python scripts/crm.py businesses link-product --biz-id BIZ-0002 --product CHEFIA-ESENCIAL --relation interested --status hot --interest-level high
python scripts/crm.py businesses link-product --biz-id BIZ-0003 --product NOMIA --relation demo_requested --status interested --interest-level high
python scripts/crm.py businesses add-tag --biz-id BIZ-0001 --tag hot --tag-type lead_temperature
```

Product filters and links accept either the product name or the product code. If your shell makes accents awkward, use codes like `G360`, `CHEFIA-ESENCIAL`, `CHEFIA-ANUAL`, `NOMIA`, or `NOVA`.

### Follow-Ups And Reporting

```powershell
python scripts/crm.py followups due
python scripts/crm.py export customers --csv output/sample_customers.csv
python scripts/crm.py export support --csv output/sample_support.csv
python scripts/crm.py export quoted --csv output/sample_quoted.csv
python scripts/crm.py export visited --since 2026-04-01 --csv output/sample_visited.csv
python scripts/crm.py export businesses --status follow_up --product "Gestión 360" --json output/sample_businesses.json
python scripts/crm.py export businesses --product CHEFIA-ESENCIAL --csv output/sample_followups.csv
python scripts/crm.py export businesses --product NOMIA --csv output/sample_businesses.json
```

## Route Planning

The route planner remains available in `scripts/sales_route.py`.

### Route live DENUE candidates

```powershell
python scripts/sales_route.py route --query "papeleria" --municipality "Chihuahua" --app gestion_360 --pick 4
python scripts/sales_route.py route --query "restaurante" --municipality "Chihuahua" --app auto --pick 4
python scripts/sales_route.py route --query "restaurante" --municipality "Chihuahua" --app chefia --pick 4
python scripts/sales_route.py route --query "manufactura" --municipality "Chihuahua" --app auto --pick 4
python scripts/sales_route.py route --query "comercio al por mayor" --municipality "Chihuahua" --app nomia --pick 4
```

### Route saved CRM leads

```powershell
python scripts/sales_route.py crm-route --status follow_up --municipality "Chihuahua" --pick 4
python scripts/sales_route.py crm-route --product "Gestión 360" --relation interested --follow-up-needed --pick 5
python scripts/sales_route.py crm-route --product CHEFIA-ESENCIAL --relation interested --follow-up-needed --pick 5
python scripts/sales_route.py crm-route --product NOMIA --relation offered --pick 5
```

Google Maps links are built with universal URLs:

- per business: `maps/search`
- per route: `maps/dir`

They are browser/app launch links, not a full routing API. Distance spans are approximate and based on coordinates, not live traffic.

For restaurant leads, `--app auto` now prioritizes ChefIA before Gestión 360 when the business looks like a real restaurant operation with inventory and staffing pain.

For manufacturing, wholesale, payroll, and HR-heavy leads, `--app auto` now prioritizes NomIA before generic operations apps.

## Smart Ink Field Workflow Example

1. Search ferreterias in Chihuahua:

```powershell
python scripts/denue_lookup.py search --query "ferreteria" --municipality "Chihuahua" --only-with-phone --limit 20
```

2. Import them into the CRM:

```powershell
python scripts/denue_lookup.py import-search --query "ferreteria" --municipality "Chihuahua" --limit 20 --product "Gestión 360" --relation offered --status discovered
```

3. Mark one as visited:

```powershell
python scripts/crm.py interactions add --biz-id BIZ-0001 --type visited --channel in_person --summary "Owner asked for demo" --next-follow-up-date 2026-04-22 --outcome interested
```

4. Link product interest:

```powershell
python scripts/crm.py businesses link-product --biz-id BIZ-0001 --product "Gestión 360" --relation interested --status hot --interest-level high
```

5. Tag the lead:

```powershell
python scripts/crm.py businesses add-tag --biz-id BIZ-0001 --tag hot --tag-type lead_temperature
```

6. Export follow-up list:

```powershell
python scripts/crm.py export businesses --status follow_up --csv output/sample_followups.csv
```

7. Export customers for retention or support:

```powershell
python scripts/crm.py export customers --csv output/sample_customers.csv
python scripts/crm.py export support --csv output/sample_support.csv
```

8. Run a restaurant workflow with ChefIA:

```powershell
python scripts/denue_lookup.py import-search --query "restaurante" --municipality "Chihuahua" --limit 20 --product CHEFIA-ESENCIAL --relation offered --status discovered
python scripts/sales_route.py route --query "restaurante" --municipality "Chihuahua" --app auto --pick 4
```

9. Run a payroll / RH workflow with NomIA:

```powershell
python scripts/denue_lookup.py import-search --query "manufactura" --municipality "Chihuahua" --limit 20 --product NOMIA --relation offered --status discovered
python scripts/sales_route.py route --query "manufactura" --municipality "Chihuahua" --app auto --pick 4
```

## How To Ask Codex In Future Chats

Use requests like:

- "Give me the phone numbers for ferreterias in Chihuahua capital."
- "Find veterinarias in Chihuahua and add them as prospects for Gestión 360."
- "Find restaurants in Chihuahua and tell me if ChefIA fits better than Gestión 360."
- "Find manufacturers or wholesale businesses in Chihuahua and tell me if NomIA fits."
- "Mark BIZ-0001 as visited and schedule follow-up next week."
- "Show businesses we talked to but have not followed up with."
- "List all businesses interested in NovaMind."
- "Export businesses that already bought Gestión 360."
- "Show salons grouped by status."
- "Find businesses tagged as hot leads."
- "Build a compact route from our follow-up leads in Chihuahua."

## Skills

Canonical repo-local skills live in:

- `.codex/skills/denue-phone-lookup/`
- `.codex/skills/business-outreach-crm/`

Use the DENUE skill for public discovery and phone lookups.
Use the CRM skill for visit tracking, status updates, notes, customer/support exports, and follow-up work.

## Limitations

- DENUE is the source of truth for public fields only. Missing phone/email/website values are never fabricated.
- Nearby fallback uses approximate distance filtering when DENUE proximity fails.
- The CRM is intentionally CLI-only for now. There is no web UI in this iteration.
- Route distances are approximate and Google Maps URLs are launch links, not exact traffic engine results.
