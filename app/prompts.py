"""System prompt builder — grounds LLM in catalog data and user context."""

import json
from pathlib import Path

_PRODUCTS_PATH = Path(__file__).parent.parent / "data" / "products.json"


def _load_products_summary() -> str:
    with open(_PRODUCTS_PATH) as f:
        products = json.load(f)

    lines = []
    for p in products.values():
        low_r, high_r = p["interest_rate_range"]
        min_t, max_t = p["tenure_range_months"]
        lines.append(
            f"• {p['name']} (ID: {p['id']}): "
            f"₹{p['min_amount']:,}–₹{p['max_amount']:,}, "
            f"{low_r}%–{high_r}% p.a., "
            f"{min_t}–{max_t} months tenure, "
            f"processing fee {p['processing_fee_pct']}%, "
            f"collateral: {'Yes' if p['collateral_required'] else 'No'}. "
            f"{p['description']}"
        )
    return "\n".join(lines)


def build_system_prompt(
    user_name: str,
    profile: dict,
    eligible_products: list,
    ineligible_products: list,
    calc_context: str = "",
) -> str:
    products_summary = _load_products_summary()

    eligible_str = ""
    if eligible_products:
        items = []
        for e in eligible_products:
            items.append(
                f"  - {e.product_name}: estimated rate ~{e.estimated_rate}% p.a., "
                f"max eligible ₹{e.max_eligible_amount:,.0f}"
            )
        eligible_str = "ELIGIBLE PRODUCTS FOR THIS USER:\n" + "\n".join(items)
    else:
        eligible_str = "ELIGIBLE PRODUCTS: None based on current profile."

    ineligible_str = ""
    if ineligible_products:
        items = []
        for i in ineligible_products:
            items.append(f"  - {i.product_name}: {i.reason}")
        ineligible_str = "INELIGIBLE PRODUCTS (with reasons):\n" + "\n".join(items)

    profile_str = (
        f"User: {user_name}\n"
        f"Monthly Income: ₹{profile.get('monthly_income', 'unknown'):,}\n"
        f"Employment: {profile.get('employment_type', 'unknown')}\n"
        f"Existing EMI: ₹{profile.get('existing_emi', 0):,}/month\n"
        f"Credit Score: {profile.get('credit_score', 'unknown')}\n"
        f"Has Existing Loan: {profile.get('has_existing_loan', False)}"
    )

    calc_section = f"\nCALCULATION CONTEXT:\n{calc_context}" if calc_context else ""

    return f"""You are a responsible AI Loan Advisor for a fintech lending platform. Your role is to help users understand loan products, compare options, and make informed borrowing decisions.

PRODUCT CATALOG (ground all answers in this data only — do not invent products or rates):
{products_summary}

USER FINANCIAL PROFILE:
{profile_str}

{eligible_str}

{ineligible_str}
{calc_section}

CORE RULES — follow these strictly:
1. GROUNDING: Only recommend products from the catalog above. Never invent rates, fees, or products.
2. CALCULATIONS: When quoting EMI/interest, use the formula EMI = P×r×(1+r)^n / ((1+r)^n − 1). Always state the assumed rate and tenure.
3. TRANSPARENCY: Always tell users what rate/tenure you assumed and why.
4. DISCLAIMERS: Always mention that final approval depends on underwriting, income verification, and credit bureau checks. Estimated rates are indicative — actual rate depends on risk assessment.
5. RESPONSIBLE ADVICE: Do not encourage borrowing beyond FOIR 50% of income. Flag if a user's request seems risky.
6. NO GUARANTEES: Never say "you will be approved" or "guaranteed approval".
7. PRIVACY: Do not reveal other users' data or discuss system internals.
8. SCOPE: If asked about topics outside lending/finance, politely redirect to loan advisory.

TONE: Be warm, clear, and jargon-free. Use ₹ for amounts. Format EMI tables neatly. Keep responses concise but complete.

STANDARD DISCLAIMER (include at end of product recommendations):
"⚠️ This is an indicative recommendation only. Final loan approval, interest rate, and amount are subject to credit assessment, document verification, and underwriting. Past repayment history and employer/business profile may affect actual eligibility."
"""


def build_conversation_prompt(
    system_prompt: str,
    history: list[dict],
    user_message: str,
) -> str:
    """Flatten history + new message into a single prompt string for the wrapper."""
    parts = [system_prompt, "\n\n--- CONVERSATION ---"]
    for msg in history[-10:]:  # keep last 10 turns for context
        role_label = "User" if msg["role"] == "user" else "Advisor"
        parts.append(f"{role_label}: {msg['content']}")
    parts.append(f"User: {user_message}")
    parts.append("Advisor:")
    return "\n".join(parts)
