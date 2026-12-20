# Supplier Alignment Tracker

**Which of your suppliers are actually on track for net zero?** This tool answers that from a standard accounts payable export, for the supplier alignment target in the SBTi Corporate Net-Zero Standard V2, and keeps an audit trail for every number.

**Live tool:** https://supplier-alignment-tracker.netlify.app · **Case study:** https://parvsharmaportfolio.netlify.app/projects/supplier-alignment-tracker/ · **Author:** Parv Sharma

> The demo company, Northwall Digital Ltd, is fictional and its invoice amounts are invented. Real vendor names are used only so the matcher has real public target data to match against. Supplier target data: Science Based Targets initiative, Target Dashboard, retrieved 20 Dec 2026.

## The problem

SBTi's Net-Zero Standard V2 (June 2026) adds a supplier alignment target: the share of tier 1 suppliers actively transitioning to net zero, by spend, revenue or emissions. The example milestone is 70% by 2035 in advanced economies, and V2 validations open on 1 February 2027.

Answering it means joining three sources that don't line up: an AP ledger with the same supplier under many spellings, SBTi data listed by parent group, and suppliers' own published targets (V2 doesn't require SBTi validation).

## What it does

| Step | What happens | Where |
|---|---|---|
| Clean | Schema validation (pydantic), duplicates removed, credit notes netted, FX at ECB 2025 averages, missing GL categories imputed from supplier history | `clean.py` |
| Group names | Normalise names, apply a reviewed alias table, fuzzy-cluster the rest, send borderline pairs to review | `resolve.py` |
| Estimate Scope 3 | Map GL categories to GHG Protocol categories, spend-based factors, Scope 2 electricity excluded | `emissions.py` |
| Match targets | Match each supplier (or its parent group) to 16,335 companies in the SBTi data, with scores | `sbti.py` |
| Test against V2 | Aligned, check ambition, committed only, commitment removed, evidence needed | `alignment.py` |
| Report | Audit workbook (7 sheets including line-level lineage and an issues log) and dashboard JSON | `pipeline.py` |

## Result on the demo data

- 54.1% of estimated Scope 3 sits with suppliers holding validated 1.5°C targets (59.0% of spend), 15.9 points short of the 70% example milestone.
- Amazon Web Services carries 21% of the estimate and Amazon's SBTi commitment shows as removed. If Amazon's own targets pass the V2 test, the share rises to 75%.
- 75 changes logged; 2 items held for human review, including a false name match the tool refused to count.

## Run it

```bash
pip install -e ".[dev]"
python scripts/make_demo_data.py      # regenerate the synthetic AP extract
python -m tracker.pipeline            # writes data/processed/
pytest
```

To use your own data, replace `data/raw/northwall_ap_extract_fy2025.csv` with an extract that has the same columns, update `gl_category_map.csv` for your chart of accounts, and download a fresh SBTi companies file from the Target Dashboard.

## Method notes and limits

- **Spend-based factors are for screening.** US EPA Supply Chain GHG Emission Factors v1.3.0 (kg CO2e per 2022 USD, with margins). EUR converted at the ECB 2025 average (1.1300) and deflated with BLS CPI-U (292.655 for 2022, 321.943 for 2025). US factors on Irish spend add error; swap in supplier-specific data for the top suppliers first.
- **SBTi status is not the whole V2 test.** Suppliers outside the SBTi, or whose commitment lapsed, show as needing evidence rather than as failing.
- **Name matching is never perfect.** Auto-match at 93, review from 85, parent links in `target_holders.csv`, a score on every row.
- **Next:** an evidence checker that reads a supplier's published targets with an LLM, extracts scope, base year and ambition with quotes, and sends every verdict to a person to confirm.

## Sources

- Science Based Targets initiative, [Target Dashboard](https://sciencebasedtargets.org/target-dashboard), companies download, retrieved 20 Dec 2026. Credited as the SBTi website terms require.
- US EPA, Supply Chain Greenhouse Gas Emission Factors v1.3.0 by NAICS-6.
- ECB 2025 average reference rates; US BLS CPI-U annual averages.
