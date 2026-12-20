"""Supplier alignment under the SBTi Corporate Net-Zero Standard V2.

V2 adds a supplier alignment target: the share of tier 1 suppliers "actively
transitioning to net zero", measured by spend, revenue or emissions. A supplier
counts if it has near-term Scope 1 and 2 targets consistent with net zero by 2050.
The targets do not need SBTi validation, so a supplier missing from the SBTi
dashboard is "evidence needed", not "not aligned".

Status rules used here (each row keeps its reason):
- Aligned (validated 1.5°C): near-term targets validated at 1.5°C and target year not passed
- Check ambition: validated, but at well-below 2°C or 2°C, or the target year has passed
- Committed only: committed to set targets, none validated yet
- Commitment removed: commitment lapsed without validated targets
- Evidence needed: not in the SBTi data; may still count on its own published targets
"""

from __future__ import annotations

import re

import pandas as pd

REPORT_YEAR = 2026
STATUS_ORDER = ["Aligned (validated 1.5°C)", "Check ambition", "Committed only",
                "Commitment removed", "Evidence needed"]


def _year(v) -> int | None:
    m = re.search(r"(\d{4})", str(v))
    return int(m.group(1)) if m else None


def classify(row: pd.Series) -> tuple[str, str]:
    if row.get("match_status") == "review":
        return "Evidence needed", (f"Borderline name match to '{row.get('sbti_company_name')}' "
                                   f"({row.get('match_score')}). Confirm before counting it.")
    if row.get("match_status") != "matched":
        return "Evidence needed", "Not found in SBTi data. Check the supplier's own published targets."
    st = row.get("sbti_near_term_status")
    cls = str(row.get("sbti_near_term_target_classification") or "")
    yr = _year(row.get("sbti_near_term_target_year"))
    if st == "Validated Targets":
        if yr is not None and yr < REPORT_YEAR:
            return "Check ambition", f"Validated target year {yr} has passed. Ask for the renewed target."
        if cls.startswith("1.5"):
            return "Aligned (validated 1.5°C)", f"Validated {cls} near-term target to {yr}."
        return "Check ambition", f"Validated at {cls}. Ask whether it has been raised to 1.5°C."
    if st == "Commitment to Set Targets":
        return "Committed only", "Committed, targets not yet validated."
    if st == "Commitment Removed":
        return "Commitment removed", "SBTi commitment removed. Own targets may still exist, so check them."
    return "Evidence needed", "Status unclear in SBTi data."


def summarise(sup: pd.DataFrame) -> dict:
    tot_spend = sup["spend_eur"].sum()
    tot_t = sup["tco2e"].sum()
    aligned = sup["alignment_status"] == STATUS_ORDER[0]
    return {
        "suppliers": int(len(sup)),
        "spend_eur": round(float(tot_spend), 2),
        "tco2e": round(float(tot_t), 1),
        "aligned_share_spend": round(float(sup.loc[aligned, "spend_eur"].sum() / tot_spend), 4),
        "aligned_share_emissions": round(float(sup.loc[aligned, "tco2e"].sum() / tot_t), 4),
        "aligned_count": int(aligned.sum()),
        "by_status": {
            s: {
                "suppliers": int((sup["alignment_status"] == s).sum()),
                "spend_eur": round(float(sup.loc[sup["alignment_status"] == s, "spend_eur"].sum()), 2),
                "tco2e": round(float(sup.loc[sup["alignment_status"] == s, "tco2e"].sum()), 1),
            }
            for s in STATUS_ORDER
        },
    }


def prioritise(sup: pd.DataFrame) -> pd.DataFrame:
    """Rank suppliers that are not yet aligned by the emissions they carry."""
    todo = sup[sup["alignment_status"] != STATUS_ORDER[0]].copy()
    action = {
        "Check ambition": "Ask for an updated 1.5°C target and target year",
        "Committed only": "Ask for the validation date and interim plan",
        "Commitment removed": "Ask what replaced the commitment and request their own targets",
        "Evidence needed": "Check their published climate targets against the V2 test",
    }
    todo["next_action"] = todo["alignment_status"].map(action)
    sme = todo["alignment_status"].eq("Evidence needed") & todo.get("sme", False)
    todo.loc[sme, "next_action"] = "Small supplier: ask only for VSME-level energy and emissions data"
    todo["share_of_scope3_spend_based"] = (todo["tco2e"] / sup["tco2e"].sum()).round(4)
    return todo.sort_values("tco2e", ascending=False)
