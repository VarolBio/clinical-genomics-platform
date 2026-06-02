from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PurchaseInputs:
    price_try: float
    title_deed_fee_pct: float = 4.0  # common market assumption: 4% (buyer+seller), often negotiable
    appraisal_fee_try: float = 8000.0
    agent_fee_pct: float = 2.0  # per-side varies; treat as buyer cost if applicable
    renovation_try: float = 0.0
    furnishing_try: float = 0.0
    other_closing_try: float = 0.0


@dataclass(frozen=True)
class FinancingInputs:
    down_payment_pct: float = 50.0
    annual_interest_pct: float = 45.0  # TRY mortgages can be high; user-adjustable
    term_years: int = 5
    origination_fee_pct: float = 0.0


@dataclass(frozen=True)
class OperatingInputs:
    monthly_rent_try: float
    vacancy_pct: float = 5.0
    monthly_aidat_try: float = 0.0
    annual_property_tax_pct: float = 0.2  # rough; depends on municipality/type
    annual_insurance_try: float = 4000.0  # DASK + optional home insurance
    annual_maintenance_try: float = 0.0
    monthly_management_fee_pct_of_rent: float = 0.0


@dataclass(frozen=True)
class ProjectionInputs:
    years: int = 10
    annual_rent_growth_pct: float = 35.0
    annual_expense_growth_pct: float = 30.0
    exit_cap_rate_pct: float = 6.0
    sale_cost_pct: float = 3.0


def _pct(x: float) -> float:
    return x / 100.0


def purchase_all_in_cost_try(p: PurchaseInputs) -> float:
    title = p.price_try * _pct(p.title_deed_fee_pct)
    agent = p.price_try * _pct(p.agent_fee_pct)
    return (
        p.price_try
        + title
        + p.appraisal_fee_try
        + agent
        + p.renovation_try
        + p.furnishing_try
        + p.other_closing_try
    )


def loan_principal_try(purchase_price_try: float, f: FinancingInputs) -> float:
    return max(0.0, purchase_price_try * (1.0 - _pct(f.down_payment_pct)))


def monthly_mortgage_payment_try(principal_try: float, f: FinancingInputs) -> float:
    if principal_try <= 0:
        return 0.0
    n = int(f.term_years) * 12
    if n <= 0:
        return 0.0
    r = _pct(f.annual_interest_pct) / 12.0
    if r <= 0:
        return principal_try / n
    return principal_try * (r * (1 + r) ** n) / ((1 + r) ** n - 1)


def annual_operating_expenses_try(purchase_price_try: float, o: OperatingInputs) -> float:
    property_tax = purchase_price_try * _pct(o.annual_property_tax_pct)
    mgmt = 12.0 * o.monthly_rent_try * _pct(o.monthly_management_fee_pct_of_rent)
    return (
        12.0 * o.monthly_aidat_try
        + property_tax
        + o.annual_insurance_try
        + o.annual_maintenance_try
        + mgmt
    )


def effective_gross_income_try(o: OperatingInputs) -> float:
    gross = 12.0 * o.monthly_rent_try
    return gross * (1.0 - _pct(o.vacancy_pct))


def noi_try(purchase_price_try: float, o: OperatingInputs) -> float:
    return effective_gross_income_try(o) - annual_operating_expenses_try(purchase_price_try, o)


@dataclass(frozen=True)
class DealSummary:
    all_in_cost_try: float
    down_payment_try: float
    loan_principal_try: float
    monthly_payment_try: float
    noi_try: float
    cap_rate_pct: float
    annual_cashflow_after_debt_try: float
    cash_on_cash_pct: float
    simple_payback_years: float | None


def summarize_deal(p: PurchaseInputs, f: FinancingInputs, o: OperatingInputs) -> DealSummary:
    all_in = purchase_all_in_cost_try(p)
    down = p.price_try * _pct(f.down_payment_pct)
    principal = loan_principal_try(p.price_try, f)
    monthly_pmt = monthly_mortgage_payment_try(principal, f)
    noi_val = noi_try(p.price_try, o)
    cap = 0.0 if p.price_try <= 0 else (noi_val / p.price_try) * 100.0
    annual_debt = 12.0 * monthly_pmt
    annual_cf = noi_val - annual_debt
    cash_invested = max(1e-9, all_in - principal)
    coc = (annual_cf / cash_invested) * 100.0
    payback = None
    if annual_cf > 0:
        payback = cash_invested / annual_cf
    return DealSummary(
        all_in_cost_try=all_in,
        down_payment_try=down,
        loan_principal_try=principal,
        monthly_payment_try=monthly_pmt,
        noi_try=noi_val,
        cap_rate_pct=cap,
        annual_cashflow_after_debt_try=annual_cf,
        cash_on_cash_pct=coc,
        simple_payback_years=payback,
    )


def _irr_bisection(cashflows: list[float], low: float = -0.9, high: float = 5.0) -> float | None:
    # Returns annual IRR, if it exists within [low, high]
    def npv(rate: float) -> float:
        return sum(cf / ((1 + rate) ** t) for t, cf in enumerate(cashflows))

    f_low = npv(low)
    f_high = npv(high)
    if f_low == 0:
        return low
    if f_high == 0:
        return high
    if f_low * f_high > 0:
        return None

    for _ in range(100):
        mid = (low + high) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < 1e-6:
            return mid
        if f_low * f_mid <= 0:
            high = mid
            f_high = f_mid
        else:
            low = mid
            f_low = f_mid
    return (low + high) / 2.0


@dataclass(frozen=True)
class ProjectionResult:
    yearly_cashflows_try: list[float]  # year 0..N (0 includes initial cash invested as negative)
    exit_price_try: float
    irr_pct: float | None


def project_10y(p: PurchaseInputs, f: FinancingInputs, o: OperatingInputs, pr: ProjectionInputs) -> ProjectionResult:
    summary = summarize_deal(p, f, o)

    # We approximate amortization by treating debt service as fixed and ignoring principal paydown
    # (conservative for equity build-up). Users can treat this as a planning tool.
    debt_service = 12.0 * summary.monthly_payment_try

    cash_invested = summary.all_in_cost_try - summary.loan_principal_try
    cashflows = [-cash_invested]

    rent = o.monthly_rent_try
    aidat = o.monthly_aidat_try
    ins = o.annual_insurance_try
    maint = o.annual_maintenance_try

    for _year in range(1, pr.years + 1):
        year_o = OperatingInputs(
            monthly_rent_try=rent,
            vacancy_pct=o.vacancy_pct,
            monthly_aidat_try=aidat,
            annual_property_tax_pct=o.annual_property_tax_pct,
            annual_insurance_try=ins,
            annual_maintenance_try=maint,
            monthly_management_fee_pct_of_rent=o.monthly_management_fee_pct_of_rent,
        )
        noi_val = noi_try(p.price_try, year_o)
        cashflows.append(noi_val - debt_service)

        rent *= 1.0 + _pct(pr.annual_rent_growth_pct)
        aidat *= 1.0 + _pct(pr.annual_expense_growth_pct)
        ins *= 1.0 + _pct(pr.annual_expense_growth_pct)
        maint *= 1.0 + _pct(pr.annual_expense_growth_pct)

    terminal_noi = noi_try(
        p.price_try,
        OperatingInputs(
            monthly_rent_try=rent / (1.0 + _pct(pr.annual_rent_growth_pct)),  # last realized year rent
            vacancy_pct=o.vacancy_pct,
            monthly_aidat_try=aidat / (1.0 + _pct(pr.annual_expense_growth_pct)),
            annual_property_tax_pct=o.annual_property_tax_pct,
            annual_insurance_try=ins / (1.0 + _pct(pr.annual_expense_growth_pct)),
            annual_maintenance_try=maint / (1.0 + _pct(pr.annual_expense_growth_pct)),
            monthly_management_fee_pct_of_rent=o.monthly_management_fee_pct_of_rent,
        ),
    )

    exit_cap = max(1e-9, _pct(pr.exit_cap_rate_pct))
    exit_price = max(0.0, terminal_noi / exit_cap)
    sale_cost = exit_price * _pct(pr.sale_cost_pct)
    net_sale = exit_price - sale_cost

    # conservative: assume loan balance equals principal (ignore paydown)
    net_sale_to_equity = max(0.0, net_sale - summary.loan_principal_try)
    cashflows[-1] += net_sale_to_equity

    irr = _irr_bisection(cashflows)
    irr_pct = None if irr is None else irr * 100.0

    return ProjectionResult(yearly_cashflows_try=cashflows, exit_price_try=exit_price, irr_pct=irr_pct)

