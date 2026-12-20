from pathlib import Path

import pandas as pd
import pytest

from tracker.alignment import classify
from tracker.clean import FX_TO_EUR, IssuesLog, clean_ap
from tracker.emissions import CPI_U_2022, CPI_U_2025, EUR_TO_USD_2025
from tracker.resolve import normalise


def test_normalise_strips_legal_and_generic_words():
    assert normalise("Microsoft Ireland Operations Limited") == "MICROSOFT"
    assert normalise("KESTREL PRINT & DESIGN") == "KESTREL PRINT AND DESIGN"
    assert normalise("KPMG Ireland", strip_generic=False) == "KPMG IRELAND"


def test_duplicates_removed_and_credit_notes_kept():
    df = pd.DataFrame({
        "document_id": ["A", "A", "CN-1"], "supplier_name_ap": ["X", "X", "X"],
        "invoice_date": ["2025-01-01"] * 3, "gl_category": ["Catering"] * 3,
        "currency": ["EUR", "EUR", "EUR"], "amount": [100.0, 100.0, -10.0],
    })
    log = IssuesLog()
    out = clean_ap(df, log)
    assert len(out) == 2
    assert out["amount_eur"].sum() == pytest.approx(90.0)
    assert {r["check"] for r in log.rows} == {"duplicate", "credit note"}


def test_fx_uses_ecb_2025_averages():
    assert FX_TO_EUR["USD"] == pytest.approx(1 / 1.13)
    assert FX_TO_EUR["GBP"] == pytest.approx(1 / 0.85687)


def test_spend_conversion_chain():
    # EUR 1,000 of catering at 0.132 kg/2022 USD
    usd2022 = 1000 * EUR_TO_USD_2025 * CPI_U_2022 / CPI_U_2025
    assert usd2022 * 0.132 / 1000 == pytest.approx(0.1356, abs=1e-3)


@pytest.mark.parametrize("row,expected", [
    ({"match_status": "matched", "sbti_near_term_status": "Validated Targets",
      "sbti_near_term_target_classification": "1.5°C", "sbti_near_term_target_year": "FY2030"},
     "Aligned (validated 1.5°C)"),
    ({"match_status": "matched", "sbti_near_term_status": "Validated Targets",
      "sbti_near_term_target_classification": "Well-below 2°C", "sbti_near_term_target_year": "2030"},
     "Check ambition"),
    ({"match_status": "matched", "sbti_near_term_status": "Validated Targets",
      "sbti_near_term_target_classification": "1.5°C", "sbti_near_term_target_year": "FY2025"},
     "Check ambition"),
    ({"match_status": "matched", "sbti_near_term_status": "Commitment Removed"}, "Commitment removed"),
    ({"match_status": "review", "sbti_company_name": "Weir Group", "match_score": 86},
     "Evidence needed"),
    ({"match_status": "not found"}, "Evidence needed"),
])
def test_classify(row, expected):
    assert classify(pd.Series(row))[0] == expected
