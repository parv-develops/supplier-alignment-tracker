"""Group the many ways a supplier is written in AP into one supplier entity.

AP systems hold the same supplier under several names ("AMAZON WEB SERVICES EMEA
SARL", "AWS EMEA SARL"). Spend has to be added up per real supplier before any
share or ranking means anything. The steps:

1. normalise each name (case, punctuation, legal suffixes, generic words)
2. apply the reviewed parent and alias table (Slack belongs to Salesforce)
3. cluster the remaining names by fuzzy similarity
4. send borderline pairs to a review queue instead of merging them silently
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

LEGAL = {
    "LTD", "LIMITED", "DAC", "INC", "BV", "SARL", "LLP", "PLC", "AG", "PTY", "UNLIMITED",
    "COMPANY", "CO", "CORP", "CORPORATION", "SA", "NV", "GMBH", "LLC", "T", "A", "S",
}
GENERIC = {
    "IRELAND", "EMEA", "INTERNATIONAL", "OPERATIONS", "WORLDWIDE", "HOTELS", "GROUP",
    "HOLDINGS", "NEDERLAND", "NETHERLANDS", "THE", "DESIGNATED", "ACTIVITY", "DISTRIBUTION",
    "SPECIALIST", "SYSTEMS", "SOFTWARE", "COMPUTING", "TECHNOLOGY", "EXPRESS", "GWS",
}
MERGE_AT = 90   # similarity at or above this merges automatically
REVIEW_AT = 75  # between REVIEW_AT and MERGE_AT goes to the review queue


def normalise(name: str, strip_generic: bool = True) -> str:
    s = name.upper().replace("&", " AND ")
    s = re.sub(r"\.COM\b", "", s)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    drop = LEGAL | GENERIC if strip_generic else LEGAL
    tokens = [t for t in s.split() if t not in drop]
    return " ".join(tokens)


def _display(variants: list[str]) -> str:
    mixed = [v for v in variants if v != v.upper() and v != v.lower()]
    base = sorted(mixed, key=len)[0] if mixed else sorted(variants, key=len)[-1]
    base = re.sub(r"\(.*?\)", " ", base)
    words = [w for w in re.split(r"\s+", base)
             if re.sub(r"[^A-Za-z]", "", w).upper() not in LEGAL | GENERIC]
    out = " ".join(words).strip(" ,.") or base.strip()
    return out if mixed else out.title()


def resolve(df: pd.DataFrame, parents_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    parents = pd.read_csv(parents_path)
    names = df["supplier_name_ap"].unique().tolist()

    assigned: dict[str, str] = {}
    method: dict[str, str] = {}
    for n in names:
        up = n.upper()
        for rule in parents.itertuples(index=False):
            if rule.ap_name_contains in up:
                assigned[n] = rule.parent_entity
                method[n] = f"alias table: {rule.reason}"
                break

    # cluster the rest on normalised names
    clusters: list[dict] = []
    review: list[dict] = []
    for n in sorted((x for x in names if x not in assigned), key=lambda x: -len(x)):
        key = normalise(n)
        best, best_score = None, 0.0
        for c in clusters:
            score = fuzz.token_set_ratio(key, c["key"])
            if score > best_score:
                best, best_score = c, score
        if best is not None and best_score >= MERGE_AT:
            best["members"].append(n)
            method[n] = f"fuzzy match {best_score:.0f} to '{best['key']}'"
        else:
            if best is not None and best_score >= REVIEW_AT:
                review.append({"ap_name": n, "closest_entity_key": best["key"], "similarity": round(best_score, 1),
                               "action": "kept separate, check if same supplier"})
            clusters.append({"key": key, "members": [n]})
            method[n] = "new entity"

    for c in clusters:
        disp = _display(c["members"])
        for m in c["members"]:
            assigned[m] = disp

    # one spelling per entity: the alias table wins, otherwise the first seen
    canon: dict[str, str] = {}
    for ent in list(parents["parent_entity"]) + list(assigned.values()):
        canon.setdefault(normalise(ent), ent)
    assigned = {k: canon[normalise(v)] for k, v in assigned.items()}

    mapping = pd.DataFrame({"supplier_name_ap": list(assigned), "supplier_entity": list(assigned.values())})
    mapping["resolution_method"] = mapping["supplier_name_ap"].map(method)
    out = df.merge(mapping, on="supplier_name_ap", how="left")
    return out, pd.DataFrame(review)
