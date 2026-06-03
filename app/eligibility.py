"""Eligibility engine — checks borrower profile against product rules."""

import json
from pathlib import Path
from dataclasses import dataclass

_PRODUCTS_PATH = Path(__file__).parent.parent / "data" / "products.json"


def load_products() -> dict:
    with open(_PRODUCTS_PATH) as f:
        return json.load(f)


@dataclass
class EligibilityResult:
    product_id: str
    product_name: str
    eligible: bool
    reason: str  # shown only when ineligible, to guide improvement
    estimated_rate: float | None  # midpoint or adjusted rate
    max_eligible_amount: float | None


def check_eligibility(
    product: dict,
    loan_amount: float,
    monthly_income: float,
    existing_emi: float,
    employment_type: str,
    credit_score: int,
    has_existing_loan: bool = False,
) -> EligibilityResult:
    pid = product["id"]
    pname = product["name"]

    # Employment type check
    if employment_type not in product["employment_types"]:
        return EligibilityResult(
            pid, pname, False,
            f"Requires employment type: {', '.join(product['employment_types'])}.",
            None, None,
        )

    # Income check
    if monthly_income < product["min_monthly_income"]:
        return EligibilityResult(
            pid, pname, False,
            f"Minimum monthly income required is {product['min_monthly_income']:,.0f}.",
            None, None,
        )

    # Credit score check
    if credit_score < product["min_credit_score"]:
        return EligibilityResult(
            pid, pname, False,
            f"Minimum credit score required is {product['min_credit_score']}.",
            None, None,
        )

    # Amount range check
    if loan_amount < product["min_amount"]:
        return EligibilityResult(
            pid, pname, False,
            f"Minimum loan amount for this product is ₹{product['min_amount']:,.0f}.",
            None, None,
        )

    # Top-up loan: needs existing loan
    if pid == "top_up_loan" and not has_existing_loan:
        return EligibilityResult(
            pid, pname, False,
            "Top-Up Loan requires an existing active loan with good repayment history.",
            None, None,
        )

    # FOIR check — proposed EMI must keep total obligations under limit
    # Use best-case (lowest) rate for preliminary check
    low_rate, high_rate = product["interest_rate_range"]
    best_rate = low_rate
    tenure_mid = (product["tenure_range_months"][0] + product["tenure_range_months"][1]) // 2

    from app.calculator import calculate_emi
    proposed_emi = calculate_emi(loan_amount, best_rate, tenure_mid)
    total_obligations = existing_emi + proposed_emi
    foir = total_obligations / monthly_income

    max_foir = product["max_foir"]
    if foir > max_foir:
        # Compute max eligible amount at best rate + max tenure
        max_tenure = product["tenure_range_months"][1]
        monthly_rate = best_rate / 12 / 100
        max_emi_allowed = (max_foir * monthly_income) - existing_emi
        if max_emi_allowed <= 0:
            return EligibilityResult(
                pid, pname, False,
                f"Existing EMI obligations already exceed the allowed FOIR of {max_foir*100:.0f}%.",
                None, None,
            )
        factor = (1 + monthly_rate) ** max_tenure
        if monthly_rate == 0:
            max_amount = max_emi_allowed * max_tenure
        else:
            max_amount = max_emi_allowed * (factor - 1) / (monthly_rate * factor)
        max_amount = min(max_amount, product["max_amount"])
        if max_amount < product["min_amount"]:
            return EligibilityResult(
                pid, pname, False,
                f"FOIR constraint: maximum eligible amount is below the minimum for this product.",
                None, None,
            )
        return EligibilityResult(
            pid, pname, False,
            f"Requested amount too high — FOIR would exceed {max_foir*100:.0f}%. "
            f"Maximum eligible: ₹{max_amount:,.0f} at {best_rate}% for {max_tenure} months.",
            _estimate_rate(credit_score, low_rate, high_rate),
            round(max_amount, -3),
        )

    # Eligible
    estimated_rate = _estimate_rate(credit_score, low_rate, high_rate)
    return EligibilityResult(
        pid, pname, True, "Eligible",
        estimated_rate, min(loan_amount, product["max_amount"]),
    )


def _estimate_rate(credit_score: int, low: float, high: float) -> float:
    """Interpolate rate: higher score → lower rate."""
    score_min, score_max = 580, 800
    score_clamped = max(score_min, min(score_max, credit_score))
    ratio = (score_clamped - score_min) / (score_max - score_min)
    rate = high - ratio * (high - low)
    return round(rate, 2)


def get_recommendations(
    loan_amount: float,
    monthly_income: float,
    existing_emi: float,
    employment_type: str,
    credit_score: int,
    has_existing_loan: bool = False,
) -> dict:
    """Return eligible and ineligible products with reasons."""
    products = load_products()
    eligible = []
    ineligible = []

    for product in products.values():
        result = check_eligibility(
            product, loan_amount, monthly_income, existing_emi,
            employment_type, credit_score, has_existing_loan,
        )
        if result.eligible:
            eligible.append(result)
        else:
            ineligible.append(result)

    return {"eligible": eligible, "ineligible": ineligible}
