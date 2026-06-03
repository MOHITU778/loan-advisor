# AI Loan Advisor Chatbot

A conversational AI assistant for fintech lending — recommends loan products, calculates EMI, compares options, and explains trade-offs. Built as a 1-hour assessment prototype.

---

## Quick Start

```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8000 --reload
# Open http://localhost:8000
```

**Demo tokens** (shown on login screen):
| User | Token | Profile |
|------|-------|---------|
| Priya Sharma | `token_priya_001` | Salaried, ₹75k/mo, CIBIL 720 |
| Rajan Mehta | `token_rajan_002` | Self-employed business, ₹1.2L/mo, CIBIL 690 |
| Anita Desai | `token_anita_003` | Salaried, ₹35k/mo, CIBIL 640, active loan |

---

## System Architecture

```
Browser (HTML/JS)
    │  Bearer token in every request
    ▼
FastAPI Backend (app/main.py)
    ├── /api/auth/login      Token validation → user record
    ├── /api/profile         GET/PUT user financial profile
    ├── /api/recommend       Eligibility engine output
    ├── /api/calculate/emi   Pure EMI math (no AI)
    ├── /api/calculate/compare Tenure comparison table
    └── /api/chat            Main conversational endpoint
            │
            ├── EligibilityEngine (app/eligibility.py)
            │       Checks FOIR, income, credit score, employment type
            │       against product catalog → eligible/ineligible list
            │
            ├── Calculator (app/calculator.py)
            │       Reducing-balance EMI formula
            │       Tenure comparison, INR formatting
            │
            ├── PromptBuilder (app/prompts.py)
            │       Injects product catalog + user profile + calc context
            │       into system prompt before every LLM call
            │
            └── LLM Wrapper (app/llm.py)
                    POST to external llm-wrapper API
                    Returns grounded advisory response
```

---

## Product Catalog

Six lending products in `data/products.json`:

| Product | Amount Range | Rate | Tenure | Collateral |
|---------|-------------|------|--------|------------|
| Personal Loan | ₹10k – ₹5L | 10.5–24% | 6–60 mo | No |
| Salary Advance | ₹5k – ₹1L | 12–18% | 1–6 mo | No |
| BNPL | ₹1k – ₹50k | 0–24% | 1–12 mo | No |
| SME / Business Loan | ₹1L – ₹50L | 13–22% | 12–84 mo | No |
| Top-Up Loan | ₹25k – ₹3L | 9.5–16% | 12–60 mo | No |
| Secured (LAP) | ₹5L – ₹2Cr | 8.5–13% | 24–180 mo | Yes |

---

## Eligibility Rules Engine

Rules applied per product (see `app/eligibility.py`):

1. **Employment type** — e.g., SME loan only for `self_employed_business`
2. **Minimum income** — hard floor per product
3. **Credit score** — minimum CIBIL score threshold
4. **Amount range** — min/max loan amount
5. **FOIR (Fixed Obligation to Income Ratio)** — `(existing_emi + proposed_emi) / monthly_income` must stay under limit (40–60% per product). If exceeded, maximum eligible amount is calculated and returned.
6. **Existing loan check** — Top-Up loan only if `has_existing_loan = true`

Rate estimation: credit score is interpolated linearly between the product's low/high rate bounds — higher score → lower rate.

---

## EMI Calculation

Standard reducing-balance formula:

```
EMI = P × r × (1+r)^n
      ─────────────────
        (1+r)^n − 1

P = principal, r = monthly rate (annual_rate / 12 / 100), n = tenure in months
```

Additional outputs: total repayment, total interest, processing fee, effective cost.

---

## Prompt Strategy (Hallucination Safeguards)

Every LLM call in `/api/chat` injects:

1. **Full product catalog** in plain text — model cannot invent products or rates
2. **User financial profile** — income, employment, existing EMI, credit score
3. **Pre-computed eligibility results** — which products are eligible/ineligible with reasons
4. **Pre-computed EMI table** for the best-matched product — model quotes real numbers, not guesses
5. **Strict rules in system prompt:**
   - Only recommend catalog products
   - Never guarantee approval
   - Always state assumed rate and tenure
   - Always include disclaimer
6. **Conversation history** — last 10 turns kept for multi-turn context

The model receives calculated answers; it formats and explains, not computes.

---

## Security & Privacy (Prototype vs Production)

### Prototype (current)
- Simulated auth via static tokens in `data/users.json`
- Session state stored in-memory, keyed by `user_id`
- Chat history and profile updates are user-scoped in memory
- Bearer token validated on every protected endpoint

### Production design
| Concern | Production approach |
|---------|-------------------|
| Authentication | OAuth 2.0 / JWT issued by identity provider (e.g. Auth0, Firebase Auth) |
| Token validation | Middleware validates JWT signature + expiry on every request |
| Data isolation | Postgres with Row-Level Security (`WHERE user_id = current_user_id()`); no cross-user query possible |
| PII storage | Encrypted at rest (AES-256); income/credit data masked in logs |
| Chat history | Stored in encrypted user-scoped table; TTL policy (e.g. 90 days) |
| LLM requests | User PII stripped or tokenised before sending to external LLM |
| HTTPS | TLS 1.3 only; HSTS headers |
| Rate limiting | Per-user rate limits on `/api/chat` to prevent abuse |
| Audit log | Immutable log of recommendations made per user for regulatory traceability |

---

## Test Cases

### Functional

| Scenario | Input | Expected |
|----------|-------|----------|
| Eligible salaried borrower | ₹2L, ₹75k income, CIBIL 720 | Personal Loan recommended, ~15.4% rate |
| Low credit score | CIBIL 580 | Salary Advance/BNPL only; Personal Loan rejected |
| FOIR breach | ₹5L, ₹35k income, ₹15k existing EMI | All products show max eligible < requested |
| SME owner | `self_employed_business`, ₹1.2L income | SME Loan recommended |
| Top-Up loan, no existing loan | `has_existing_loan=false` | Top-Up rejected with reason |
| Large secured loan | ₹10L request, property as collateral | Secured LAP eligible at ~8.5–10% |
| BNPL | ₹20k purchase, any profile | BNPL eligible, 0% merchant-subsidised option noted |

### EMI Accuracy

```
P=200000, r=15.41% p.a., n=24 months
Expected EMI ≈ ₹9,761  (reducing balance)
API returns: verified correct
```

### Edge Cases
- Zero existing EMI → FOIR has full headroom
- Max credit score (800) → best rate (floor of range)
- Loan amount below product minimum → clear rejection reason
- Multi-turn: follow-up "make it 36 months" uses prior context

---

## Responsible AI Behaviors

- Recommendations are **explainable** — every output states the rule that drove it
- **Disclaimers mandatory** — all chat responses end with underwriting caveat
- **No approval guarantees** — system prompt forbids "guaranteed approval"
- **FOIR guardrail** — system refuses to recommend products that breach safe debt-to-income ratio without flagging the risk
- **Grounded numbers** — EMI figures in LLM responses are pre-computed by the backend, not generated by the model

---

## Assumptions & Limitations

- Credit score is self-reported; production would pull from CIBIL/Experian
- Interest rates are indicative; actual rates depend on lender risk pricing
- No real bank integration; disbursal is simulated
- Processing fees are fixed percentage; real products may have minimum/maximum slabs
- BNPL 0% rate is merchant-subsidised — noted in catalog but not modelled per-merchant
- Session data lost on server restart (no persistence in prototype)
- LLM response quality depends on external wrapper; fallback not implemented

---

## Bonus Features Implemented

- **Multi-turn comparison** — conversation history maintained across turns; "compare 12 and 36 months" works in context
- **Profile update mid-session** — sidebar allows live profile edits; next chat call re-runs eligibility
- **Sidebar EMI calculator** — instant calculation without LLM, always-on tool

---

## File Structure

```
loan-advisor/
├── app/
│   ├── main.py          FastAPI routes + orchestration
│   ├── calculator.py    EMI formula, tenure comparison, INR formatting
│   ├── eligibility.py   Product eligibility rules engine
│   ├── llm.py           LLM wrapper HTTP client
│   ├── prompts.py       System prompt builder + conversation formatter
│   └── session.py       In-memory user session / chat history store
├── data/
│   ├── products.json    Mock product catalog (6 products)
│   └── users.json       Mock users with tokens + profiles
├── static/
│   ├── index.html       Single-page chat UI
│   ├── style.css        Styles
│   └── app.js           Frontend logic (auth, chat, EMI calc)
├── requirements.txt
└── README.md
```
