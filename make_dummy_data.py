"""Make realistic dummy SAP purchase order data for the pipeline (all fictional).

  python3 make_dummy_data.py            # clean data, every check passes
  python3 make_dummy_data.py --broken   # planted errors, several checks fail

Writes data/sap_export.csv and data/control_totals.json, dated today,
in the exact layout pipeline.py expects (like an ME2N export saved as CSV).
Run it again on any day you demo, because check C03 wants today's extract.
"""
import argparse, csv, datetime as dt, json, random
from pathlib import Path

COLUMNS = ["PO_Number", "PO_Item", "Vendor_ID", "Vendor_Name", "Plant",
           "Delivery_Date", "Open_Qty", "Net_Price", "Currency", "Open_Value"]

# Fictional suppliers: (vendor id, name, typical unit price range in EUR, qty range)
VENDORS = [
    ("V100231", "Nordwerk Bearings GmbH",     (4.20, 85.00),    (20, 600)),
    ("V100245", "Castellan Foundry BV",       (35.00, 640.00),  (5, 120)),
    ("V100259", "Polymara Plastics Srl",      (0.35, 12.50),    (200, 5000)),
    ("V100262", "Tri-Lock Fasteners Ltd",     (0.08, 2.40),     (500, 20000)),
    ("V100278", "Voltaris Electronics AB",    (1.90, 240.00),   (10, 1500)),
    ("V100283", "Kartonia Packaging SA",      (0.45, 6.80),     (300, 8000)),
    ("V100297", "Hydrawell Pumps GmbH",       (180.00, 2950.00), (1, 25)),
    ("V100304", "Sentrix Sensors Oy",         (12.00, 310.00),  (5, 400)),
    ("V100318", "Lumenfield Lighting NV",     (6.50, 95.00),    (10, 600)),
    ("V100326", "Steelcrest Profiles Sp. z o.o.", (8.00, 160.00), (20, 900)),
    ("V100331", "Glidepath Lubricants SAS",   (3.10, 48.00),    (10, 500)),
    ("V100349", "Opticore Cables AG",         (0.90, 22.00),    (100, 4000)),
]
PLANTS = ["1000", "1100", "2000"]  # e.g. main plant, assembly site, warehouse


def amount(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def build_rows(rng, today, n_pos=60):
    rows = []
    po = 4500012400
    for _ in range(n_pos):
        po += rng.randrange(1, 9)  # PO numbers are increasing but not continuous
        vid, name, (pmin, pmax), (qmin, qmax) = rng.choice(VENDORS)
        plant = rng.choice(PLANTS)
        base_due = today + dt.timedelta(days=rng.randrange(-60, 45))
        for item in range(1, rng.choice([1, 1, 2, 2, 3, 4]) + 1):
            price = rng.randrange(int(pmin * 100), int(pmax * 100) + 1)
            qty = rng.randrange(qmin, qmax + 1)
            if qty > 100:
                qty = round(qty, -1) or 10  # buyers order in round numbers
            due = base_due + dt.timedelta(days=rng.choice([0, 0, 7, 14]))
            rows.append([str(po), str(item * 10), vid, name, plant, due.isoformat(),
                         str(qty), amount(price), "EUR", amount(qty * price)])
    return rows


def control_for(rows, today):
    total = sum(int(r[9].replace(".", "")) for r in rows)
    return {"extract_date": today.isoformat(), "row_count": len(rows),
            "total_open_value": amount(total)}


def break_rows(rows, control):
    """Plant errors that real SAP exports do have. Returns notes on what was planted."""
    notes = []
    # 1. A line exported twice (C07 duplicate, and C04 row count, C10 total)
    rows.insert(15, list(rows[14]))
    notes.append(f"PO {rows[14][0]} item {rows[14][1]} appears twice")
    # 2. Value does not equal qty x price, e.g. a manual price change (C08, C10)
    r = rows[30]
    r[9] = amount(int(r[9].replace(".", "")) + 125000)
    notes.append(f"PO {r[0]} item {r[1]} open value is 1,250.00 too high")
    # 3. One line in a foreign currency (C09)
    rows[42][8] = "USD"
    notes.append(f"PO {rows[42][0]} item {rows[42][1]} is in USD, not EUR")
    # 4. The last 3 lines were cut off when the file was saved (C04, C10)
    del rows[-3:]
    notes.append("last 3 lines of the export are missing")
    return notes


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--broken", action="store_true", help="plant errors so the checks fail")
    p.add_argument("--out", default=str(Path(__file__).resolve().parent / "data"), help="target folder")
    a = p.parse_args()

    today = dt.date.today()
    rows = build_rows(random.Random(2026), today)
    control = control_for(rows, today)  # what SAP says it exported
    notes = break_rows(rows, control) if a.broken else []

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "sap_export.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(COLUMNS)
        w.writerows(rows)
    (out / "control_totals.json").write_text(json.dumps(control, indent=2), encoding="utf-8")

    print(f"{'Broken' if a.broken else 'Clean'} dummy export written: {len(rows)} lines, "
          f"{len({r[0] for r in rows})} purchase orders, {len({r[2] for r in rows})} vendors.")
    print(f"SAP control totals: {control['row_count']} lines, EUR {control['total_open_value']}")
    for n in notes:
        print(f"  planted: {n}")
    print("Next: python3 pipeline.py prepare")


if __name__ == "__main__":
    main()
