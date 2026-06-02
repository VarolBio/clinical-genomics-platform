import math

import streamlit as st

from calculator import (
    FinancingInputs,
    OperatingInputs,
    ProjectionInputs,
    PurchaseInputs,
    project_10y,
    summarize_deal,
)


def fmt_try(x: float) -> str:
    if not math.isfinite(x):
        return "-"
    return f"{x:,.0f} ₺".replace(",", ".")


def fmt_pct(x: float | None) -> str:
    if x is None or not math.isfinite(x):
        return "-"
    return f"{x:.1f}%"


st.set_page_config(page_title="TR Deal Analyzer (Istanbul)", layout="wide")
st.title("AI Real Estate Deal Analyzer — Turkey (Istanbul)")

st.caption(
    "Estimation tool for underwriting Istanbul residential deals. "
    "Not financial/legal advice; verify tapu/iskan, earthquake risk, and rental rules."
)

with st.sidebar:
    st.header("Property")
    price_try = st.number_input("Purchase price (₺)", min_value=0.0, value=7_500_000.0, step=50_000.0)
    district = st.text_input("District / neighborhood (optional)", value="Kadıköy")

    st.header("Purchase costs (assumptions)")
    title_deed_fee_pct = st.number_input("Title deed fee (%)", min_value=0.0, value=4.0, step=0.5)
    appraisal_fee_try = st.number_input("Appraisal fee (₺)", min_value=0.0, value=8_000.0, step=500.0)
    agent_fee_pct = st.number_input("Buyer agent fee (%)", min_value=0.0, value=2.0, step=0.5)
    renovation_try = st.number_input("Renovation (₺)", min_value=0.0, value=0.0, step=10_000.0)
    furnishing_try = st.number_input("Furnishing (₺)", min_value=0.0, value=0.0, step=10_000.0)
    other_closing_try = st.number_input("Other closing costs (₺)", min_value=0.0, value=0.0, step=5_000.0)

    st.header("Rent + operations")
    monthly_rent_try = st.number_input("Monthly rent (₺)", min_value=0.0, value=45_000.0, step=1_000.0)
    vacancy_pct = st.number_input("Vacancy (%)", min_value=0.0, max_value=100.0, value=5.0, step=1.0)
    monthly_aidat_try = st.number_input("Aidat / maintenance monthly (₺)", min_value=0.0, value=2_500.0, step=250.0)
    annual_property_tax_pct = st.number_input(
        "Annual property tax (% of price)", min_value=0.0, value=0.2, step=0.05
    )
    annual_insurance_try = st.number_input("Annual insurance (DASK+home) (₺)", min_value=0.0, value=4_000.0, step=250.0)
    annual_maintenance_try = st.number_input("Annual repairs reserve (₺)", min_value=0.0, value=10_000.0, step=1_000.0)
    management_fee_pct = st.number_input(
        "Management fee (% of rent)", min_value=0.0, max_value=100.0, value=0.0, step=1.0
    )

    st.header("Financing (optional)")
    down_payment_pct = st.number_input("Down payment (%)", min_value=0.0, max_value=100.0, value=50.0, step=5.0)
    annual_interest_pct = st.number_input("Annual interest (%)", min_value=0.0, value=45.0, step=1.0)
    term_years = st.number_input("Term (years)", min_value=0, value=5, step=1)

    st.header("Projection")
    years = st.number_input("Projection years", min_value=1, max_value=30, value=10, step=1)
    annual_rent_growth_pct = st.number_input("Annual rent growth (%)", min_value=-50.0, value=35.0, step=1.0)
    annual_expense_growth_pct = st.number_input("Annual expense growth (%)", min_value=-50.0, value=30.0, step=1.0)
    exit_cap_rate_pct = st.number_input("Exit cap rate (%)", min_value=1.0, value=6.0, step=0.25)
    sale_cost_pct = st.number_input("Sale costs (% of sale price)", min_value=0.0, value=3.0, step=0.5)

p = PurchaseInputs(
    price_try=price_try,
    title_deed_fee_pct=title_deed_fee_pct,
    appraisal_fee_try=appraisal_fee_try,
    agent_fee_pct=agent_fee_pct,
    renovation_try=renovation_try,
    furnishing_try=furnishing_try,
    other_closing_try=other_closing_try,
)
f = FinancingInputs(
    down_payment_pct=down_payment_pct,
    annual_interest_pct=annual_interest_pct,
    term_years=int(term_years),
)
o = OperatingInputs(
    monthly_rent_try=monthly_rent_try,
    vacancy_pct=vacancy_pct,
    monthly_aidat_try=monthly_aidat_try,
    annual_property_tax_pct=annual_property_tax_pct,
    annual_insurance_try=annual_insurance_try,
    annual_maintenance_try=annual_maintenance_try,
    monthly_management_fee_pct_of_rent=management_fee_pct,
)
pr = ProjectionInputs(
    years=int(years),
    annual_rent_growth_pct=annual_rent_growth_pct,
    annual_expense_growth_pct=annual_expense_growth_pct,
    exit_cap_rate_pct=exit_cap_rate_pct,
    sale_cost_pct=sale_cost_pct,
)

summary = summarize_deal(p, f, o)
proj = project_10y(p, f, o, pr)

left, right = st.columns([1, 1])
with left:
    st.subheader("Deal snapshot")
    if district.strip():
        st.write(f"**Area:** {district.strip()}")
    st.metric("All-in cost", fmt_try(summary.all_in_cost_try))
    st.metric("Loan principal", fmt_try(summary.loan_principal_try))
    st.metric("Monthly payment (est.)", fmt_try(summary.monthly_payment_try))
    st.metric("NOI (annual)", fmt_try(summary.noi_try))

with right:
    st.subheader("Key metrics")
    st.metric("Cap rate", fmt_pct(summary.cap_rate_pct))
    st.metric("Cash-on-cash (Yr 1)", fmt_pct(summary.cash_on_cash_pct))
    st.metric("Cashflow after debt (Yr 1)", fmt_try(summary.annual_cashflow_after_debt_try))
    st.metric("Simple payback (years)", "-" if summary.simple_payback_years is None else f"{summary.simple_payback_years:.1f}")

st.subheader("10-year projection (simple)")

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Exit price (from exit cap)", fmt_try(proj.exit_price_try))
with col2:
    st.metric("IRR (approx.)", fmt_pct(proj.irr_pct))
with col3:
    total = sum(proj.yearly_cashflows_try[1:])
    st.metric("Total net cashflows (incl. exit)", fmt_try(total))

st.write(
    "Assumptions: fixed debt service; **conservative** equity build-up (ignores principal paydown). "
    "Use it to compare deals/scenarios, not as an exact amortization model."
)

st.subheader("Risk checklist (Turkey / Istanbul)")
st.markdown(
    """
- **Legal**: tapu encumbrances, share ownership, type, condominium status; **iskan** presence.
- **Earthquake**: building age, retrofit status, zone, DASK coverage adequacy.
- **Rent regulation**: annual increase rule changes, eviction/collection practicalities.
- **FX/Inflation**: TRY cashflows vs USD/EUR liabilities; real returns after inflation.
- **Liquidity**: time-on-market by district + building quality; discount on forced sale.
"""
)

