"""Match supplier entities to the SBTi Target Dashboard.

Data: Science Based Targets initiative, Target Dashboard, by-company download
(https://sciencebasedtargets.org/target-dashboard). Credit SBTi as the source
wherever the data is shown, as their website terms require.

A supplier is often covered by its parent group's target (AWS by Amazon, Aer
Lingus by IAG). Those links live in a reviewed table, target_holders.csv, so each
one is visible and can be challenged. Everything else is matched by name.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

from .resolve import normalise

AUTO_AT = 93
REVIEW_AT = 85


def load_sbti(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    df["name_key"] = df["company_name"].astype(str).map(lambda n: normalise(n, strip_generic=False))
    return df


def match(entities: pd.DataFrame, sbti: pd.DataFrame, holders_path: Path) -> pd.DataFrame:
    holders = pd.read_csv(holders_path)
    hint = dict(zip(holders["supplier_entity"], holders["target_holder"]))
    why = dict(zip(holders["supplier_entity"], holders["reason"]))
    keys = sbti["name_key"].tolist()

    rows = []
    for ent in entities["supplier_entity"]:
        query_name = hint.get(ent, ent)
        q = normalise(query_name, strip_generic=False)
        res = process.extractOne(q, keys, scorer=fuzz.token_sort_ratio) if q else None
        rec = {"supplier_entity": ent, "target_holder_searched": query_name,
               "holder_link_reason": why.get(ent, ""), "match_score": 0.0, "match_status": "not found"}
        if res:
            _, score, idx = res
            rec["match_score"] = round(score, 1)
            if score >= REVIEW_AT:
                hit = sbti.iloc[idx]
                rec.update({f"sbti_{k}": hit[k] for k in sbti.columns if k != "name_key"})
                rec["match_status"] = "matched" if score >= AUTO_AT else "review"
        rows.append(rec)
    return pd.DataFrame(rows)
