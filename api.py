"""
api.py
------
FastAPI application exposing the FinGuard decision engine as a REST endpoint.

Run locally:
    uvicorn api:app --reload --port 8000

POST /analyze_purchase
"""

from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, validator

from decision_engine import evaluate_purchase

app = FastAPI(
    title="FinGuard – Purchase Affordability API",
    description=(
        "Rule-based decision engine for the FinGuard Telegram bot. "
        "Evaluates whether a user can afford a purchase given their "
        "current balance, reserve, and days until next income."
    ),
    version="1.0.0",
)


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class PurchaseRequest(BaseModel):
    balance: float = Field(..., example=2000, description="Current account balance")
    reserve: float = Field(..., example=500, description="Minimum reserve to keep")
    days: int = Field(..., example=5, description="Days until next income")
    purchase: float = Field(..., example=300, description="Purchase amount")
    description: str = Field(
        default="",
        example="grocery shopping",
        description="Optional expense description for ML-enriched context",
    )

    @validator("balance", "reserve", "purchase")
    def must_be_non_negative(cls, v):
        if v < 0:
            raise ValueError("Value must be non-negative")
        return v

    @validator("days")
    def days_must_be_positive(cls, v):
        if v <= 0:
            raise ValueError("days must be a positive integer")
        return v


class PurchaseResponse(BaseModel):
    decision: str = Field(..., example="approve")
    daily_limit: float = Field(..., example=300.0)
    remaining_balance: float = Field(..., example=1700.0)
    days_left: float = Field(..., example=5.67)
    explanation: Optional[str] = Field(default=None, example="This looks like a 'Food' expense.")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", tags=["Health"])
def health_check():
    """Simple liveness check."""
    return {"status": "ok", "service": "FinGuard Decision Engine"}


@app.post("/analyze_purchase", response_model=PurchaseResponse, tags=["Decision"])
def analyze_purchase(body: PurchaseRequest):
    """
    Evaluate whether the user can afford a purchase.

    Decision logic (rule-based, never ML):
    - **approve** – purchase fits within the daily budget
    - **warn**    – purchase exceeds daily limit but is under 1.5× limit
    - **reject**  – purchase exceeds 1.5× the daily limit

    ML classifier may add an optional *explanation* field (informational only).
    """
    if body.reserve >= body.balance:
        raise HTTPException(
            status_code=422,
            detail="reserve must be less than balance — nothing left to spend.",
        )

    result = evaluate_purchase(
        balance=body.balance,
        reserve=body.reserve,
        days_until_income=body.days,
        purchase_amount=body.purchase,
        expense_description=body.description or None,
    )

    return PurchaseResponse(
        decision=result.decision,
        daily_limit=result.daily_limit,
        remaining_balance=result.remaining_balance,
        days_left=result.days_left,
        explanation=result.explanation,
    )
