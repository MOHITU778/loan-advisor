"""FastAPI application — AI Loan Advisor Chatbot."""

import json
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import session as sess
from app.calculator import calculate_loan, tenure_comparison, format_inr
from app.eligibility import get_recommendations, load_products
from app.llm import query_llm
from app.prompts import build_system_prompt, build_conversation_prompt

app = FastAPI(title="AI Loan Advisor", version="1.0.0")

_STATIC = Path(__file__).parent.parent / "static"
app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")


# ── Auth helper ──────────────────────────────────────────────────────────────

def _require_user(authorization: Optional[str]) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")
    token = authorization.split(" ", 1)[1]
    user = sess.authenticate(token)
    if not user:
        raise HTTPException(401, "Invalid token")
    return user


# ── Models ───────────────────────────────────────────────────────────────────

class ProfileUpdate(BaseModel):
    monthly_income: Optional[float] = None
    employment_type: Optional[str] = None
    existing_emi: Optional[float] = None
    credit_score: Optional[int] = None
    has_existing_loan: Optional[bool] = None


class ChatRequest(BaseModel):
    message: str
    loan_amount: Optional[float] = None  # can be supplied per-turn


class EMIRequest(BaseModel):
    principal: float
    annual_rate: float
    tenure_months: int
    processing_fee_pct: float = 2.0


class CompareRequest(BaseModel):
    principal: float
    annual_rate: float
    tenures: list[int]
    processing_fee_pct: float = 2.0


# ── Routes ───────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root():
    html_path = _STATIC / "index.html"
    return HTMLResponse(content=html_path.read_text())


@app.post("/api/auth/login")
async def login(body: dict):
    """Mock login — returns token for demo users."""
    token = body.get("token") or body.get("api_token")
    if not token:
        raise HTTPException(400, "Provide 'token' in body")
    user = sess.authenticate(token)
    if not user:
        raise HTTPException(401, "Invalid token")
    return {
        "user_id": user["user_id"],
        "name": user["name"],
        "token": token,
        "profile": user["profile"],
    }


@app.get("/api/profile")
async def get_profile(authorization: Optional[str] = Header(None)):
    user = _require_user(authorization)
    profile = sess.get_profile(user["user_id"], user["profile"])
    return {"user_id": user["user_id"], "name": user["name"], "profile": profile}


@app.put("/api/profile")
async def update_profile(
    body: ProfileUpdate,
    authorization: Optional[str] = Header(None),
):
    user = _require_user(authorization)
    current = dict(sess.get_profile(user["user_id"], user["profile"]))
    updates = body.model_dump(exclude_none=True)
    current.update(updates)
    sess.update_profile(user["user_id"], current)
    return {"message": "Profile updated", "profile": current}


@app.get("/api/products")
async def list_products():
    return load_products()


@app.post("/api/calculate/emi")
async def calculate_emi_endpoint(body: EMIRequest):
    result = calculate_loan(
        body.principal, body.annual_rate, body.tenure_months, body.processing_fee_pct
    )
    d = result.to_dict()
    d["formatted"] = {
        "emi": format_inr(result.emi),
        "total_repayment": format_inr(result.total_repayment),
        "total_interest": format_inr(result.total_interest),
        "processing_fee": format_inr(result.processing_fee),
    }
    return d


@app.post("/api/calculate/compare")
async def compare_tenures(body: CompareRequest):
    results = tenure_comparison(
        body.principal, body.annual_rate, body.processing_fee_pct, body.tenures
    )
    for r in results:
        r["formatted_emi"] = format_inr(r["emi"])
        r["formatted_total"] = format_inr(r["total_repayment"])
        r["formatted_interest"] = format_inr(r["total_interest"])
    return {"comparisons": results}


@app.post("/api/recommend")
async def recommend(
    body: dict,
    authorization: Optional[str] = Header(None),
):
    user = _require_user(authorization)
    profile = sess.get_profile(user["user_id"], user["profile"])
    loan_amount = body.get("loan_amount", 100000)
    recs = get_recommendations(
        loan_amount=loan_amount,
        monthly_income=profile.get("monthly_income", 0),
        existing_emi=profile.get("existing_emi", 0),
        employment_type=profile.get("employment_type", "salaried"),
        credit_score=profile.get("credit_score", 650),
        has_existing_loan=profile.get("has_existing_loan", False),
    )
    return {
        "loan_amount": loan_amount,
        "eligible": [
            {
                "product_id": e.product_id,
                "product_name": e.product_name,
                "estimated_rate": e.estimated_rate,
                "max_eligible_amount": e.max_eligible_amount,
            }
            for e in recs["eligible"]
        ],
        "ineligible": [
            {
                "product_id": i.product_id,
                "product_name": i.product_name,
                "reason": i.reason,
            }
            for i in recs["ineligible"]
        ],
    }


@app.post("/api/chat")
async def chat(
    body: ChatRequest,
    authorization: Optional[str] = Header(None),
):
    user = _require_user(authorization)
    uid = user["user_id"]
    profile = sess.get_profile(uid, user["profile"])

    loan_amount = body.loan_amount or 100000

    # Get eligibility context
    recs = get_recommendations(
        loan_amount=loan_amount,
        monthly_income=profile.get("monthly_income", 0),
        existing_emi=profile.get("existing_emi", 0),
        employment_type=profile.get("employment_type", "salaried"),
        credit_score=profile.get("credit_score", 650),
        has_existing_loan=profile.get("has_existing_loan", False),
    )

    # Build calc context if loan amount provided
    calc_context = ""
    if recs["eligible"]:
        best = recs["eligible"][0]
        if best.estimated_rate and best.max_eligible_amount:
            products = load_products()
            product = products.get(best.product_id, {})
            min_t, max_t = product.get("tenure_range_months", [12, 60])
            mid_t = (min_t + max_t) // 2
            tenures_to_show = sorted(set([min_t, mid_t, max_t]))
            fee_pct = product.get("processing_fee_pct", 2.0)
            comps = tenure_comparison(
                min(loan_amount, best.max_eligible_amount),
                best.estimated_rate,
                fee_pct,
                tenures_to_show,
            )
            lines = [f"Best match: {best.product_name} at ~{best.estimated_rate}% p.a."]
            for c in comps:
                lines.append(
                    f"  Tenure {c['tenure_months']}m: EMI {format_inr(c['emi'])}, "
                    f"Total Interest {format_inr(c['total_interest'])}"
                )
            calc_context = "\n".join(lines)

    system_prompt = build_system_prompt(
        user_name=user["name"],
        profile=profile,
        eligible_products=recs["eligible"],
        ineligible_products=recs["ineligible"],
        calc_context=calc_context,
    )

    history = sess.get_history(uid)
    full_prompt = build_conversation_prompt(system_prompt, history, body.message)

    try:
        reply = await query_llm(
            full_prompt,
            metadata={"user_id": uid, "loan_amount": loan_amount},
        )
    except Exception as e:
        raise HTTPException(502, f"LLM service error: {e}")

    sess.append_message(uid, "user", body.message)
    sess.append_message(uid, "assistant", reply)

    return {"reply": reply, "user_name": user["name"]}


@app.delete("/api/chat/history")
async def clear_chat(authorization: Optional[str] = Header(None)):
    user = _require_user(authorization)
    sess.clear_history(user["user_id"])
    return {"message": "Chat history cleared"}


@app.get("/api/demo-tokens")
async def demo_tokens():
    """Return demo tokens for easy testing (would be removed in production)."""
    users_path = Path(__file__).parent.parent / "data" / "users.json"
    with open(users_path) as f:
        users = json.load(f)
    return [
        {"name": u["name"], "token": u["token"], "employment": u["profile"]["employment_type"]}
        for u in users.values()
    ]
