"""Generate the synthetic accounts payable extract used in the demo.

Everything in the output is invented. The company (Northwall Digital Ltd) is
fictional, and so are the invoice amounts. Real vendor names are used only so the
matching step has something real to match against public target data. Small
suppliers carry invented names and are marked fictional in the supplier list.

The file is deliberately messy, the way a real AP extract is: name variants,
mixed currencies, duplicate lines, credit notes and missing GL categories.
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 20261220
OUT = Path(__file__).resolve().parents[1] / "data" / "raw" / "northwall_ap_extract_fy2025.csv"

# canonical supplier, AP name variants, GL category, annual spend (EUR), fictional?
SUPPLIERS = [
    ("Amazon Web Services", ["AMAZON WEB SERVICES EMEA SARL", "Amazon Web Services EMEA", "AWS EMEA SARL"], "Cloud hosting", 4_180_000, False),
    ("Microsoft", ["MICROSOFT IRELAND OPERATIONS LTD", "Microsoft Ireland Operations Limited"], "Software subscriptions", 1_240_000, False),
    ("Google Cloud", ["GOOGLE CLOUD EMEA LTD", "Google Cloud EMEA Limited"], "Cloud hosting", 610_000, False),
    ("Salesforce", ["SALESFORCE.COM EMEA LTD", "Salesforce EMEA Limited", "SLACK TECHNOLOGIES LTD"], "Software subscriptions", 720_000, False),
    ("Atlassian", ["ATLASSIAN PTY LTD", "Atlassian Pty Ltd."], "Software subscriptions", 265_000, False),
    ("Zoom Video Communications", ["ZOOM VIDEO COMMUNICATIONS INC", "Zoom Video Communications, Inc."], "Software subscriptions", 74_000, False),
    ("Workday", ["WORKDAY LIMITED", "Workday Ltd"], "Software subscriptions", 310_000, False),
    ("ServiceNow", ["SERVICENOW NEDERLAND BV"], "Software subscriptions", 188_000, False),
    ("Datadog", ["DATADOG INC", "Datadog, Inc"], "Software subscriptions", 395_000, False),
    ("Snowflake", ["SNOWFLAKE COMPUTING NETHERLANDS BV", "Snowflake Inc."], "Cloud hosting", 455_000, False),
    ("HubSpot", ["HUBSPOT IRELAND LTD", "HubSpot Ireland Limited"], "Software subscriptions", 96_000, False),
    ("Adobe", ["ADOBE SYSTEMS SOFTWARE IRELAND LTD"], "Software subscriptions", 83_000, False),
    ("DocuSign", ["DOCUSIGN INTERNATIONAL (EMEA) LTD"], "Software subscriptions", 41_000, False),
    ("Dell Technologies", ["DELL PRODUCTS", "Dell Products Unlimited Company"], "IT hardware", 560_000, False),
    ("Lenovo", ["LENOVO TECHNOLOGY BV", "Lenovo Technology B.V."], "IT hardware", 212_000, False),
    ("Apple", ["APPLE DISTRIBUTION INTERNATIONAL LTD", "Apple Distribution International"], "IT hardware", 338_000, False),
    ("HP", ["HP INC", "HP Ireland"], "IT peripherals", 64_000, False),
    ("Cisco Systems", ["CISCO SYSTEMS INTERNATIONAL BV"], "IT hardware", 147_000, False),
    ("Vodafone", ["VODAFONE IRELAND LTD", "Vodafone Ireland Limited"], "Telecoms", 132_000, False),
    ("Eir", ["EIRCOM LTD T/A EIR", "eir business"], "Telecoms", 88_000, False),
    ("Electric Ireland", ["ELECTRIC IRELAND", "ESB Electric Ireland"], "Electricity", 246_000, False),
    ("Ryanair", ["RYANAIR DAC", "Ryanair Designated Activity Company"], "Air travel", 182_000, False),
    ("Aer Lingus", ["AER LINGUS LTD", "Aer Lingus Limited"], "Air travel", 304_000, False),
    ("Lufthansa", ["DEUTSCHE LUFTHANSA AG"], "Air travel", 97_000, False),
    ("Marriott International", ["MARRIOTT HOTELS", "Marriott International Inc"], "Hotels", 141_000, False),
    ("Hilton", ["HILTON WORLDWIDE", "Hilton Hotels"], "Hotels", 118_000, False),
    ("Uber", ["UBER BV", "Uber B.V."], "Taxis", 52_000, False),
    ("Iarnrod Eireann", ["IARNROD EIREANN", "Irish Rail"], "Rail", 9_500, False),
    ("DHL", ["DHL EXPRESS (IRELAND) LTD", "DHL Express Ireland"], "Courier", 44_000, False),
    ("An Post", ["AN POST", "An Post Ltd"], "Courier", 12_000, False),
    ("Sodexo", ["SODEXO IRELAND LTD", "Sodexo Ireland Limited"], "Catering", 690_000, False),
    ("ISS", ["ISS FACILITY SERVICES LTD", "ISS Ireland"], "Cleaning and facilities", 428_000, False),
    ("CBRE", ["CBRE GWS IRELAND LTD"], "Facilities management", 236_000, False),
    ("Deloitte", ["DELOITTE IRELAND LLP"], "Consulting", 385_000, False),
    ("KPMG", ["KPMG", "KPMG Ireland"], "Audit and accounting", 212_000, False),
    ("Accenture", ["ACCENTURE LTD", "Accenture Limited"], "IT services", 640_000, False),
    ("Lyreco", ["LYRECO IRELAND LTD"], "Office supplies", 38_000, False),
    ("Hays", ["HAYS SPECIALIST RECRUITMENT (IRELAND) LTD"], "Recruitment", 274_000, False),
    ("Aviva", ["AVIVA INSURANCE IRELAND DAC"], "Insurance", 166_000, False),
    ("Bank of Ireland", ["BANK OF IRELAND", "BOI Corporate Banking"], "Banking fees", 58_000, False),
    ("WPP", ["WPP IRELAND", "Wunderman Thompson Dublin"], "Marketing agency", 214_000, False),
    # invented small suppliers (fictional)
    ("Liffey Lane Office Fit-Out Ltd", ["LIFFEY LANE OFFICE FIT-OUT LTD", "Liffey Lane Fitout"], "Facilities management", 172_000, True),
    ("Quayside Coffee Roasters", ["QUAYSIDE COFFEE ROASTERS", "Quayside Coffee"], "Catering", 61_000, True),
    ("Brightwater Events Ltd", ["BRIGHTWATER EVENTS LTD"], "Events", 143_000, True),
    ("Kestrel Print and Design", ["KESTREL PRINT & DESIGN", "Kestrel Print and Design Ltd"], "Marketing agency", 47_000, True),
    ("Greenbank Waste Solutions", ["GREENBANK WASTE SOLUTIONS LTD"], "Waste", 36_000, True),
    ("Tallow Hill Security", ["TALLOW HILL SECURITY SERVICES"], "Security", 118_000, True),
    ("Ferrycarrig IT Recycling", ["FERRYCARRIG IT RECYCLING LTD"], "IT services", 22_000, True),
    ("Pembroke Legal Partners", ["PEMBROKE LEGAL PARTNERS LLP"], "Legal", 156_000, True),
    ("Docklands Data Labelling", ["DOCKLANDS DATA LABELLING LTD", "DOCKLANDS DATA LABELING"], "IT services", 289_000, True),
]

FX = {"EUR": 1.0, "GBP": 1 / 0.85687, "USD": 1 / 1.1300}  # EUR per unit, from ECB 2025 average reference rates


def main() -> None:
    rng = random.Random(SEED)
    rows = []
    inv = 100000
    start = date(2025, 1, 1)
    for canonical, variants, gl, annual, fictional in SUPPLIERS:
        n = rng.randint(4, 14)
        weights = [rng.uniform(0.6, 1.4) for _ in range(n)]
        total_w = sum(weights)
        for w in weights:
            inv += rng.randint(1, 9)
            amount_eur = round(annual * w / total_w, 2)
            currency = "EUR"
            if canonical in {"Atlassian", "Zoom Video Communications", "Datadog"} and rng.random() < 0.7:
                currency = "USD"
            elif canonical in {"Hays", "Kestrel Print and Design"} and rng.random() < 0.3:
                currency = "GBP"
            amount = round(amount_eur / FX[currency], 2)
            name = rng.choice(variants)
            if rng.random() < 0.15:
                name = name.lower()
            gl_out = "" if rng.random() < 0.06 else gl
            d = start + timedelta(days=rng.randint(0, 364))
            rows.append([f"INV-{inv}", name, d.isoformat(), gl_out, currency, f"{amount:.2f}"])
    # duplicates: the same invoice exported twice
    for r in rng.sample(rows, 9):
        rows.append(list(r))
    # credit notes
    for r in rng.sample(rows, 6):
        inv += 1
        rows.append([f"CN-{inv}", r[1], r[2], r[3], r[4], f"{-round(float(r[5]) * rng.uniform(0.05, 0.3), 2):.2f}"])
    rng.shuffle(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["document_id", "supplier_name_ap", "invoice_date", "gl_category", "currency", "amount"])
        w.writerows(rows)
    master = OUT.parent / "supplier_notes.csv"
    with master.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["supplier", "fictional"])
        for canonical, _, _, _, fictional in SUPPLIERS:
            w.writerow([canonical, "yes" if fictional else "no"])
    print(f"wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
