# Open-PO report automation (proof of concept)

Rule-based (no AI in the workflow): SAP export -> 11 data checks -> pivot -> manager release -> email draft.
All data is synthetic.

## Run it (Python 3.10+)
    pip install openpyxl
    python pipeline.py demo-data
    python pipeline.py prepare
    python pipeline.py release --user manager@example.com
    python pipeline.py verify-log

Results appear in `out\`. Open the `.eml` file in classic Outlook or another mail program.

## Dummy data (no real SAP data needed)
    python3 make_dummy_data.py            # 135 realistic PO lines, 12 fictional vendors, dated today
    python3 pipeline.py prepare           # all 11 checks pass
    python3 make_dummy_data.py --broken   # duplicate line, wrong value, USD line, 3 lines cut off
    python3 pipeline.py prepare           # C04, C07, C08, C09, C10 fail, run stops
Run `make_dummy_data.py` again on the day you demo, because check C03 wants today's extract.
`dummy_po_dataset_preview.xlsx` shows both versions in Excel, with the planted errors in red.

## Show a control working
    python pipeline.py demo-data --scenario duplicate
    python pipeline.py prepare        # stops, no email possible
Other scenarios: missing, truncated, value, stale.

## Files
- `pipeline.py`, `config.json`: the working pipeline (tested)
- `GOVERNANCE.md`: IT role, RACI, control list, limits
- `sap/`, `powerquery/`, `powerautomate/`: templates for the real tools (NOT tested; adapt and test them)
- `simulation.html`: clickable demo of the same workflow
