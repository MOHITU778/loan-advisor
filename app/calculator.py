"""EMI and loan cost calculations."""

from dataclasses import dataclass


@dataclass
class LoanCalculation:
    principal: float
    annual_rate: float
    tenure_months: int
    emi: float
    total_repayment: float
    total_interest: float
    processing_fee: float
    effective_cost: float  # total interest + processing fee

    def to_dict(self) -> dict:
        return {
            "principal": round(self.principal, 2),
            "annual_rate_pct": round(self.annual_rate, 2),
            "tenure_months": self.tenure_months,
            "emi": round(self.emi, 2),
            "total_repayment": round(self.total_repayment, 2),
            "total_interest": round(self.total_interest, 2),
            "processing_fee": round(self.processing_fee, 2),
            "effective_cost": round(self.effective_cost, 2),
        }


def calculate_emi(principal: float, annual_rate: float, tenure_months: int) -> float:
    """Standard reducing-balance EMI formula."""
    if annual_rate == 0:
        return principal / tenure_months
    monthly_rate = annual_rate / 12 / 100
    emi = principal * monthly_rate * (1 + monthly_rate) ** tenure_months
    emi /= (1 + monthly_rate) ** tenure_months - 1
    return round(emi, 2)


def calculate_loan(
    principal: float,
    annual_rate: float,
    tenure_months: int,
    processing_fee_pct: float,
) -> LoanCalculation:
    emi = calculate_emi(principal, annual_rate, tenure_months)
    total_repayment = emi * tenure_months
    total_interest = total_repayment - principal
    processing_fee = principal * processing_fee_pct / 100
    effective_cost = total_interest + processing_fee
    return LoanCalculation(
        principal=principal,
        annual_rate=annual_rate,
        tenure_months=tenure_months,
        emi=emi,
        total_repayment=total_repayment,
        total_interest=total_interest,
        processing_fee=processing_fee,
        effective_cost=effective_cost,
    )


def tenure_comparison(
    principal: float, annual_rate: float, processing_fee_pct: float, tenures: list[int]
) -> list[dict]:
    """Compare EMI and total cost across multiple tenures."""
    results = []
    for t in tenures:
        calc = calculate_loan(principal, annual_rate, t, processing_fee_pct)
        results.append(calc.to_dict())
    return results


def format_inr(amount: float) -> str:
    """Format number as Indian Rupees with commas."""
    amount = int(round(amount))
    s = str(amount)
    if len(s) <= 3:
        return f"₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return f"₹{','.join(groups)},{last3}"
