"""Spend-based Scope 3 estimate per supplier.

Spend-based factors are the roughest GHG Protocol method, but they are the usual
starting point for a supplier programme: they show where emissions probably sit
so you know whose data to ask for first. Each estimate keeps its factor, factor
source and the conversion steps so it can be traced and replaced later with
supplier-specific data.

Factors: US EPA Supply Chain GHG Emission Factors v1.3.0 (USEEIO), kg CO2e per
2022 USD at purchaser price, with margins. These are US factors applied to an
Irish company's spend, a known limitation that is stated in the outputs.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

EUR_TO_USD_2025 = 1.1300            # ECB 2025 average reference rate, USD per EUR
CPI_U_2022 = 292.655                # BLS CPI-U annual average 2022
CPI_U_2025 = 321.943                # BLS CPI-U annual average 2025 (11 months, no October release)
USD2025_TO_USD2022 = CPI_U_2022 / CPI_U_2025
FACTOR_SOURCE = "US EPA Supply Chain GHG Emission Factors v1.3.0, kg CO2e/2022 USD, with margins"


def load_factors(path: Path) -> pd.DataFrame:
    f = pd.read_csv(path)
    f = f.rename(columns={
        "2017 NAICS Code": "naics_code",
        "2017 NAICS Title": "naics_title",
        "Supply Chain Emission Factors with Margins": "kgco2e_per_usd2022",
    })
    return f[["naics_code", "naics_title", "kgco2e_per_usd2022"]]


def estimate(df: pd.DataFrame, gl_map_path: Path, factors_path: Path) -> pd.DataFrame:
    gl = pd.read_csv(gl_map_path, dtype={"naics_code": "Int64"})
    fac = load_factors(factors_path)
    out = df.merge(gl, on="gl_category", how="left")
    out = out.merge(fac, on="naics_code", how="left")
    in_s3 = out["ghg_scope"] == 3
    usd2022 = out["amount_eur"] * EUR_TO_USD_2025 * USD2025_TO_USD2022
    out["spend_usd2022"] = usd2022.where(in_s3).round(2)
    out["tco2e"] = (usd2022 * out["kgco2e_per_usd2022"] / 1000).where(in_s3).round(3)
    out["factor_source"] = FACTOR_SOURCE
    out.loc[~in_s3, "factor_source"] = "not in Scope 3, see note"
    return out
