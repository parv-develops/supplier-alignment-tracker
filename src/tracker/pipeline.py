"""Run the whole tracker: AP extract in, audit workbook and dashboard data out.

    python -m tracker.pipeline
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

from . import alignment, emissions, sbti
from .clean import IssuesLog, clean_ap, impute_gl, load_ap
from .resolve import resolve

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "northwall_ap_extract_fy2025.csv"
REF = ROOT / "data" / "reference"
OUT = ROOT / "data" / "processed"
SBTI_FILE = REF / "sbti_companies_2026-12-20.xlsx"
SBTI_SOURCE = ("Science Based Targets initiative, Target Dashboard companies download, "
               "retrieved 20 Dec 2026, https://sciencebasedtargets.org/target-dashboard")


def run(raw: Path = RAW, out: Path = OUT) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    log = IssuesLog()

    lines = load_ap(raw, log)
    lines = clean_ap(lines, log)
    lines, review_names = resolve(lines, REF / "supplier_parents.csv")
    lines = impute_gl(lines, log)
    lines = emissions.estimate(lines, REF / "gl_category_map.csv",
                               REF / "SupplyChainGHGEmissionFactors_v1.3.0_NAICS_CO2e_USD2022.csv")

    s3 = lines[lines["ghg_scope"] == 3]
    excluded = lines[lines["ghg_scope"] != 3]
    sup = (s3.groupby("supplier_entity")
             .agg(spend_eur=("amount_eur", "sum"), tco2e=("tco2e", "sum"),
                  invoices=("document_id", "nunique"),
                  scope3_category=("scope3_category", lambda s: s.mode().iat[0]),
                  gl_category=("gl_category", lambda s: s.mode().iat[0]),
                  ap_names=("supplier_name_ap", lambda s: " | ".join(sorted(set(s)))))
             .reset_index())

    fictional = pd.read_csv(ROOT / "data" / "raw" / "supplier_notes.csv")
    fict_names = set(fictional.loc[fictional["fictional"] == "yes", "supplier"])
    sup["fictional_supplier"] = sup["supplier_entity"].apply(
        lambda e: any(e.lower().split()[0] == f.lower().split()[0] for f in fict_names))
    sup["sme"] = sup["fictional_supplier"]  # in the demo every invented supplier is a small Irish firm

    db = sbti.load_sbti(SBTI_FILE)
    m = sbti.match(sup[["supplier_entity"]], db, REF / "target_holders.csv")
    sup = sup.merge(m, on="supplier_entity", how="left")
    sup.loc[sup["fictional_supplier"], "match_status"] = "not searched (fictional)"
    sup.loc[sup["fictional_supplier"], "match_score"] = None
    st = sup.apply(alignment.classify, axis=1, result_type="expand")
    sup["alignment_status"], sup["status_reason"] = st[0], st[1]
    sup = sup.sort_values("tco2e", ascending=False)

    summary = alignment.summarise(sup)
    summary.update({
        "company": "Northwall Digital Ltd (fictional)",
        "reporting_year": "FY2025",
        "generated": date.today().isoformat(),
        "scope2_excluded_eur": round(float(excluded["amount_eur"].sum()), 2),
        "issues_logged": int(len(log.rows)),
        "names_for_review": int(len(review_names)),
        "sbti_source": SBTI_SOURCE,
        "factor_source": emissions.FACTOR_SOURCE,
        "v2_example_milestone": "70% of tier 1 suppliers actively transitioning by 2035 (advanced economies)",
    })
    priorities = alignment.prioritise(sup)

    keep = ["supplier_entity", "fictional_supplier", "sme", "gl_category", "scope3_category", "spend_eur", "tco2e",
            "invoices", "alignment_status", "status_reason", "target_holder_searched", "holder_link_reason",
            "match_status", "match_score", "sbti_company_name", "sbti_location", "sbti_near_term_status",
            "sbti_near_term_target_classification", "sbti_near_term_target_year", "sbti_net_zero_status",
            "sbti_net_zero_year", "sbti_date_updated", "ap_names"]
    sup_out = sup[[c for c in keep if c in sup.columns]]

    lineage = lines[["source_row", "document_id", "supplier_name_ap", "supplier_entity", "resolution_method",
                     "invoice_date", "currency", "amount", "amount_eur", "gl_category", "gl_imputed",
                     "ghg_scope", "scope3_category", "naics_code", "naics_title", "kgco2e_per_usd2022",
                     "spend_usd2022", "tco2e", "factor_source"]]

    with pd.ExcelWriter(out / "supplier_alignment_audit_workbook.xlsx") as xw:
        pd.DataFrame([(k, json.dumps(v) if isinstance(v, dict) else v) for k, v in summary.items()],
                     columns=["item", "value"]).to_excel(xw, sheet_name="Summary", index=False)
        sup_out.to_excel(xw, sheet_name="Suppliers", index=False)
        priorities[["supplier_entity", "alignment_status", "tco2e", "share_of_scope3_spend_based",
                    "spend_eur", "next_action", "status_reason"]].to_excel(xw, sheet_name="Engagement list", index=False)
        lineage.to_excel(xw, sheet_name="Lineage", index=False)
        log.frame().to_excel(xw, sheet_name="Issues log", index=False)
        review = pd.concat([
            review_names.assign(queue="possible duplicate supplier") if len(review_names) else pd.DataFrame(),
            sup.loc[sup["match_status"] == "review", ["supplier_entity", "sbti_company_name", "match_score"]]
               .assign(queue="borderline SBTi match"),
        ], ignore_index=True)
        review.to_excel(xw, sheet_name="Review queue", index=False)
        method_note().to_excel(xw, sheet_name="Method and sources", index=False)

    payload = {
        "summary": summary,
        "suppliers": json.loads(sup_out.to_json(orient="records", date_format="iso")),
        "engagement": json.loads(priorities[["supplier_entity", "alignment_status", "tco2e",
                                             "share_of_scope3_spend_based", "spend_eur", "next_action"]]
                                 .head(10).to_json(orient="records")),
        "issues": json.loads(log.frame().to_json(orient="records")),
        "review": json.loads(review.to_json(orient="records")),
    }
    (out / "dashboard_data.json").write_text(json.dumps(payload, indent=1, ensure_ascii=False))
    return payload


def method_note() -> pd.DataFrame:
    rows = [
        ("Data", "Synthetic AP extract for a fictional company. Real vendor names, invented amounts."),
        ("Cleaning", "Schema check, exact duplicates removed, credit notes netted, FX at ECB 2025 averages "
                     "(USD 1.1300, GBP 0.85687 per EUR), missing GL imputed from supplier history."),
        ("Supplier entities", "Names normalised, reviewed alias table applied, fuzzy clustering "
                              "(merge at 90, review from 75)."),
        ("Emissions", "Spend-based. EUR to 2025 USD, deflated to 2022 USD with BLS CPI-U (292.655 / 321.943), "
                      "times US EPA USEEIO v1.3.0 factors with margins. US factors on Irish spend: screening "
                      "use only, replace with supplier-specific data for top suppliers."),
        ("Scope", "Electricity excluded as Scope 2. IT hardware treated as Category 2 capital goods."),
        ("Targets", SBTI_SOURCE + ". Parent-group links in target_holders.csv. Name match auto at 93, "
                    "review from 85."),
        ("Alignment", "SBTi Corporate Net-Zero Standard V2 supplier alignment. Only validated 1.5°C targets "
                      "with a live target year count as confirmed. Suppliers outside SBTi need evidence of "
                      "their own targets, since V2 does not require validation."),
    ]
    return pd.DataFrame(rows, columns=["step", "how"])


if __name__ == "__main__":
    p = run()
    s = p["summary"]
    print(json.dumps({k: s[k] for k in ["suppliers", "spend_eur", "tco2e", "aligned_share_spend",
                                         "aligned_share_emissions", "issues_logged"]}, indent=1))
