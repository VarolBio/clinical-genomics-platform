## AI Real Estate Deal Analyzer (Turkey / Istanbul)

This is a small, standalone deal analyzer tailored to Turkey (especially Istanbul).

### Run

From the repo root:

```bash
python3.11 -m venv .venv
source .venv/bin/activate

pip install -e ".[realestate]"
streamlit run apps/real_estate_tr/app.py
```

### What it calculates

- Purchase all-in costs (title deed, appraisal, agent, renovation)
- Financing (mortgage payment schedule, down payment, closing costs)
- Operating cashflow (rent, vacancy, maintenance/aidat, taxes/fees, insurance)
- Core metrics (cap rate, cash-on-cash, payback estimate)
- 10-year projection with rent/expense growth and exit assumptions

### Notes

This is an estimation tool, not financial or legal advice. Always confirm:

- **Tapu** details (encumbrances, share, type)
- **İskan** (occupancy permit) / condominium status
- **Earthquake** risk and insurance (DASK)
- Rental regulation constraints (annual increase rules, eviction, deposit)

