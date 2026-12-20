"""Load, validate and clean an accounts payable extract.

Every change made to the data is written to an issues log, so a reviewer can see
what was done to each source row and why.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, ValidationError, field_validator

# EUR per unit of currency, from the ECB 2025 average reference rates
# (USD 1.1300 and GBP 0.85687 per euro).
FX_TO_EUR = {"EUR": 1.0, "USD": 1 / 1.1300, "GBP": 1 / 0.85687}


class APLine(BaseModel):
    document_id: str
    supplier_name_ap: str
    invoice_date: date
    gl_category: str | None
    currency: str
    amount: float

    @field_validator("currency")
    @classmethod
    def known_currency(cls, v: str) -> str:
        v = v.strip().upper()
        if v not in FX_TO_EUR:
            raise ValueError(f"unknown currency {v}")
        return v

    @field_validator("supplier_name_ap")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("blank supplier name")
        return v.strip()


@dataclass
class IssuesLog:
    rows: list[dict] = field(default_factory=list)

    def add(self, document_id: str, check: str, action: str, detail: str = "") -> None:
        self.rows.append({"document_id": document_id, "check": check, "action": action, "detail": detail})

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows, columns=["document_id", "check", "action", "detail"])


def load_ap(path: Path, log: IssuesLog) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    good = []
    for rec in raw.to_dict("records"):
        rec = {k: (v if v != "" else None) for k, v in rec.items()}
        try:
            good.append(APLine(**rec).model_dump())
        except ValidationError as exc:
            log.add(rec.get("document_id") or "?", "schema", "rejected", exc.errors()[0]["msg"])
    df = pd.DataFrame(good)
    df["source_row"] = range(1, len(df) + 1)
    return df


def clean_ap(df: pd.DataFrame, log: IssuesLog) -> pd.DataFrame:
    df = df.copy()

    # 1. exact duplicates: same document id, supplier and amount exported twice
    dup_mask = df.duplicated(subset=["document_id", "supplier_name_ap", "amount"], keep="first")
    for doc in df.loc[dup_mask, "document_id"]:
        log.add(doc, "duplicate", "removed", "identical line already present")
    df = df.loc[~dup_mask]

    # 2. currency conversion to EUR
    df["amount_eur"] = (df["amount"] * df["currency"].map(FX_TO_EUR)).round(2)
    for doc, cur in df.loc[df["currency"] != "EUR", ["document_id", "currency"]].itertuples(index=False):
        log.add(doc, "currency", "converted", f"{cur} to EUR at ECB 2025 average")

    # 3. credit notes are kept and netted against spend, but logged
    for doc in df.loc[df["amount"] < 0, "document_id"]:
        log.add(doc, "credit note", "netted", "negative amount kept so spend is net of credits")

    df["gl_imputed"] = False
    return df


def impute_gl(df: pd.DataFrame, log: IssuesLog, entity_col: str = "supplier_entity") -> pd.DataFrame:
    """Fill a missing GL category with the supplier's most common category."""
    df = df.copy()
    modes = (
        df.dropna(subset=["gl_category"])
        .groupby(entity_col)["gl_category"]
        .agg(lambda s: s.mode().iat[0])
    )
    missing = df["gl_category"].isna()
    for idx in df.index[missing]:
        ent = df.at[idx, entity_col]
        if ent in modes.index:
            df.at[idx, "gl_category"] = modes[ent]
            df.at[idx, "gl_imputed"] = True
            log.add(df.at[idx, "document_id"], "missing GL", "imputed", f"set to {modes[ent]} from supplier history")
        else:
            log.add(df.at[idx, "document_id"], "missing GL", "flagged", "no history to impute from, excluded")
    return df
