"""Open-PO report automation (proof of concept, synthetic data, no AI).

  python pipeline.py demo-data [--scenario clean|duplicate|missing|truncated|value|stale]
  python pipeline.py prepare                      # validate, pivot, build Excel
  python pipeline.py release --user manager@example.com   # manager trigger, email DRAFT
  python pipeline.py verify-log                   # check the audit trail

Nothing is ever sent. 'release' writes an .eml draft that a person sends.
"""
import argparse, csv, datetime as dt, hashlib, json, random, sys
from email.message import EmailMessage
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parent
DATA, OUT = BASE / "data", BASE / "out"
EXPORT, CONTROL = DATA / "sap_export.csv", DATA / "control_totals.json"
STATE, LOG = OUT / "state.json", OUT / "audit_log.jsonl"
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))

COLUMNS = ["PO_Number", "PO_Item", "Vendor_ID", "Vendor_Name", "Plant",
           "Delivery_Date", "Open_Qty", "Net_Price", "Currency", "Open_Value"]
BUCKETS = ["Not yet due", "1-7 days late", "8-30 days late", "Over 30 days late"]
VENDORS = ["Alpha Bearings", "Beta Castings", "Cobalt Plastics", "Delta Fasteners",
           "Ember Electronics", "Falcon Packaging"]


# ---------- helpers ----------
def cents(text):
    """Money as whole cents, so totals never suffer rounding drift."""
    whole, _, frac = text.strip().partition(".")
    if not whole.isdigit() or (frac and not frac.isdigit()) or len(frac) > 2:
        raise ValueError(f"not an amount: {text!r}")
    return int(whole) * 100 + int(frac.ljust(2, "0"))


def money(c):
    return f"{c // 100:,}.{c % 100:02d}"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(event, user, **details):
    """Append-only log. Each line carries the hash of the previous one."""
    OUT.mkdir(exist_ok=True)
    prev = "0" * 64
    if LOG.exists() and LOG.read_text(encoding="utf-8").strip():
        prev = json.loads(LOG.read_text(encoding="utf-8").strip().splitlines()[-1])["hash"]
    entry = {"time": dt.datetime.now().isoformat(timespec="seconds"), "event": event,
             "user": user, "details": details, "prev": prev}
    entry["hash"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def verify_log():
    if not LOG.exists():
        sys.exit("No audit log yet.")
    prev = "0" * 64
    lines = LOG.read_text(encoding="utf-8").strip().splitlines()
    for n, line in enumerate(lines, 1):
        e = json.loads(line)
        h = e.pop("hash")
        if e["prev"] != prev or hashlib.sha256(json.dumps(e, sort_keys=True).encode()).hexdigest() != h:
            sys.exit(f"AUDIT LOG ALTERED at line {n}")
        prev = h
    print(f"Audit log intact ({len(lines)} entries).")


# ---------- 1. extract (stands in for the SAP export) ----------
def demo_data(scenario):
    DATA.mkdir(exist_ok=True)
    rng = random.Random(42)
    today = dt.date.today()
    rows = []
    for i in range(48):
        v = rng.randrange(len(VENDORS))
        qty = rng.randrange(5, 400)
        price = rng.randrange(150, 9000)
        due = today + dt.timedelta(days=rng.randrange(-45, 30))
        rows.append([str(4500001000 + i), "10", f"V{1001 + v}", VENDORS[v], rng.choice(["1000", "2000"]),
                     due.isoformat(), str(qty), f"{price // 100}.{price % 100:02d}", "EUR",
                     f"{qty * price // 100}.{qty * price % 100:02d}"])
    control = {"extract_date": today.isoformat(), "row_count": len(rows),
               "total_open_value": f"{sum(cents(r[9]) for r in rows) / 100:.2f}"}
    if scenario == "duplicate":
        rows.append(list(rows[0]))
    elif scenario == "missing":
        rows[3][3] = ""
    elif scenario == "truncated":
        rows = rows[:-5]
    elif scenario == "value":
        rows[7][9] = "999999.00"
    elif scenario == "stale":
        control["extract_date"] = (today - dt.timedelta(days=1)).isoformat()
    with EXPORT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(COLUMNS)
        w.writerows(rows)
    CONTROL.write_text(json.dumps(control, indent=2), encoding="utf-8")
    print(f"Demo export written ({scenario}): {len(rows)} rows.")


# ---------- 2. validate ----------
def validate():
    """Return (checks, rows). Any failed check stops the run."""
    checks, rows = [], []

    def check(name, ok, info=""):
        checks.append((name, bool(ok), info))
        return ok

    if not check("C01 Input files present", EXPORT.exists() and CONTROL.exists()):
        return checks, rows
    with EXPORT.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=";")
        header = next(reader, [])
        raw = [r for r in reader if r]
    if not check("C02 Column layout unchanged", header == COLUMNS):
        return checks, rows
    control = json.loads(CONTROL.read_text(encoding="utf-8"))
    check("C03 Extract is from today", control["extract_date"] == dt.date.today().isoformat(),
          control["extract_date"])
    check("C04 Row count matches SAP", len(raw) == control["row_count"],
          f"file {len(raw)}, SAP {control['row_count']}")
    bad = [n for n, r in enumerate(raw, 2) if len(r) != len(COLUMNS) or not all(x.strip() for x in r)]
    check("C05 No empty mandatory fields", not bad, f"lines {bad}" if bad else "")
    if bad:
        return checks, rows
    errors = []
    for n, r in enumerate(raw, 2):
        d = dict(zip(COLUMNS, r))
        try:
            d["due"] = dt.date.fromisoformat(d["Delivery_Date"])
            d["qty"] = int(d["Open_Qty"])
            d["price_c"], d["value_c"] = cents(d["Net_Price"]), cents(d["Open_Value"])
            assert d["qty"] > 0
            rows.append(d)
        except (ValueError, AssertionError):
            errors.append(n)
    if not check("C06 Dates and numbers valid", not errors, f"lines {errors}" if errors else ""):
        return checks, rows
    keys = [(d["PO_Number"], d["PO_Item"]) for d in rows]
    dups = sorted({k[0] for k in keys if keys.count(k) > 1})
    check("C07 No duplicate PO lines", not dups, ", ".join(dups))
    wrong = [d["PO_Number"] for d in rows if d["qty"] * d["price_c"] != d["value_c"]]
    check("C08 Value = quantity x price", not wrong, ", ".join(wrong))
    check("C09 One currency only", {d["Currency"] for d in rows} == {CFG["currency"]})
    total = sum(d["value_c"] for d in rows)
    check("C10 Total reconciles to SAP", total == cents(control["total_open_value"]),
          f"file {money(total)}, SAP {money(cents(control['total_open_value']))}")
    unknown = sorted({d["Plant"] for d in rows} - set(CFG["plants"]))
    check("C11 Plant codes are known", not unknown, ", ".join(unknown))
    return checks, rows


def bucket(due, today):
    late = (today - due).days
    return BUCKETS[0] if late <= 0 else BUCKETS[1] if late <= 7 else BUCKETS[2] if late <= 30 else BUCKETS[3]


# ---------- 3. pivot ----------
def build_excel(rows, checks, path):
    today = dt.date.today()
    head_fill, head_font = PatternFill("solid", fgColor="1F3A5F"), Font(bold=True, color="FFFFFF")
    wb = Workbook()
    ws, data, ctl = wb.active, wb.create_sheet("Data"), wb.create_sheet("Controls")
    ws.title = "Summary"

    data.append(COLUMNS + ["Bucket"])
    for d in rows:
        data.append([d["PO_Number"], d["PO_Item"], d["Vendor_ID"], d["Vendor_Name"], d["Plant"], d["due"],
                     d["qty"], d["price_c"] / 100, d["Currency"], d["value_c"] / 100, bucket(d["due"], today)])
        data.cell(data.max_row, 6).number_format = "yyyy-mm-dd"
        for col in (8, 10):
            data.cell(data.max_row, col).number_format = "#,##0.00"
    last = data.max_row

    ws.append([f"Open purchase orders by vendor ({CFG['currency']}), as of {today.isoformat()}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(["Vendor"] + BUCKETS + ["Total"])
    vendors = sorted({d["Vendor_Name"] for d in rows})
    for i, v in enumerate(vendors):
        r = 4 + i
        ws.append([v] + [f'=SUMIFS(Data!$J$2:$J${last},Data!$D$2:$D${last},$A{r},Data!$K$2:$K${last},{get_column_letter(c)}$3)'
                         for c in range(2, 6)] + [f"=SUM(B{r}:E{r})"])
    end = 3 + len(vendors)
    ws.append(["Grand total"] + [f"=SUM({get_column_letter(c)}4:{get_column_letter(c)}{end})" for c in range(2, 7)])
    for row in ws.iter_rows(min_row=4, min_col=2):
        for c in row:
            c.number_format = "#,##0.00"
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    total = sum(d["value_c"] for d in rows) / 100
    ws.append([])
    ws.append(["Check: pivot total equals data total",
               f'=IF(ROUND(F{end + 1}-{total},2)=0,"OK","ERROR")'])

    ctl.append(["Control", "Result", "Detail"])
    for name, ok, info in checks:
        ctl.append([name, "PASS" if ok else "FAIL", info])

    for sheet, hr, widths in ((ws, 3, [38, 16, 16, 16, 20, 16]), (data, 1, [14] * 11), (ctl, 1, [36, 10, 44])):
        for c in sheet[hr]:
            c.fill, c.font, c.alignment = head_fill, head_font, Alignment(wrap_text=True)
        for i, w in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(i)].width = w
        sheet.freeze_panes = sheet.cell(hr + 1, 1)
    data.column_dimensions["D"].width = 20
    wb.save(path)


def prepare():
    OUT.mkdir(exist_ok=True)
    STATE.unlink(missing_ok=True)  # an old approval-ready report must not survive a new run
    checks, rows = validate()
    for name, ok, info in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({info})" if info else ""))
    failed = [n for n, ok, _ in checks if not ok]
    if failed:
        audit("BLOCKED", CFG["preparer"], failed=failed)
        sys.exit("\nSTOPPED. No report and no email. Fix the data in SAP and export again.")
    report = OUT / f"open_po_{dt.date.today().isoformat()}.xlsx"
    build_excel(rows, checks, report)
    total = sum(d["value_c"] for d in rows)
    late = sum(d["value_c"] for d in rows if d["due"] < dt.date.today())
    STATE.write_text(json.dumps({"report": report.name, "report_sha": sha(report), "export_sha": sha(EXPORT),
                                 "date": dt.date.today().isoformat(), "preparer": CFG["preparer"],
                                 "lines": len(rows), "total": money(total), "late": money(late),
                                 "released": False}, indent=2), encoding="utf-8")
    audit("PREPARED", CFG["preparer"], report=report.name, lines=len(rows), total=money(total))
    print(f"\nREADY. {report.name} is waiting for the manager's release.")


# ---------- 4. manager trigger ----------
def release(user):
    def refuse(reason):
        audit("RELEASE_REFUSED", user, reason=reason)
        sys.exit(f"REFUSED: {reason}")

    if not STATE.exists():
        refuse("no validated report is waiting")
    s = json.loads(STATE.read_text(encoding="utf-8"))
    report = OUT / s["report"]
    if user not in CFG["approvers"]:
        refuse("user is not an authorised approver")
    if user == s["preparer"]:
        refuse("preparer cannot approve their own report (segregation of duties)")
    if s["released"]:
        refuse("this report was already released")
    if s["date"] != dt.date.today().isoformat():
        refuse("report is out of date, run prepare again")
    if not report.exists() or sha(report) != s["report_sha"] or sha(EXPORT) != s["export_sha"]:
        refuse("files changed after validation, run prepare again")

    msg = EmailMessage()
    msg["To"] = ", ".join(CFG["recipients"])
    msg["From"] = user
    msg["Subject"] = f"Open purchase orders, {s['date']}: {CFG['currency']} {s['late']} overdue"
    msg["X-Unsent"] = "1"  # opens as an editable draft in classic Outlook
    msg.set_content(
        f"Hello team,\n\nattached is the open purchase order report as of {s['date']}.\n\n"
        f"Open lines: {s['lines']}\nOpen value: {CFG['currency']} {s['total']}\n"
        f"Of which overdue: {CFG['currency']} {s['late']}\n\n"
        f"All validation controls passed. Released by {user}.\n\nRegards\n")
    msg.add_attachment(report.read_bytes(), maintype="application",
                       subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=report.name)
    draft = OUT / f"email_draft_{s['date']}.eml"
    draft.write_bytes(bytes(msg))
    s["released"] = True
    STATE.write_text(json.dumps(s, indent=2), encoding="utf-8")
    audit("RELEASED", user, draft=draft.name, to=CFG["recipients"])
    print(f"Email draft created: {draft.name} (not sent).")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo-data").add_argument("--scenario", default="clean",
        choices=["clean", "duplicate", "missing", "truncated", "value", "stale"])
    sub.add_parser("prepare")
    sub.add_parser("release").add_argument("--user", required=True)
    sub.add_parser("verify-log")
    a = p.parse_args()
    if a.cmd == "demo-data":
        demo_data(a.scenario)
    elif a.cmd == "prepare":
        prepare()
    elif a.cmd == "release":
        release(a.user)
    else:
        verify_log()
