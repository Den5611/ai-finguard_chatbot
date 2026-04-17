"""
decision_engine.py
------------------
Rule-based purchase affordability engine for FinGuard Telegram bot.

Decision logic is ALWAYS rule-based. ML components (if available) only
contribute an optional explanation text — they never override the decision.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class PurchaseDecision:
    decision: str            # "approve" | "warn" | "reject"
    daily_limit: float
    remaining_balance: float
    days_left: float
    explanation: Optional[str] = None  # ML-enriched context (optional)


def evaluate_purchase(
    balance: float,
    reserve: float,
    days_until_income: int,
    purchase_amount: float,
    expense_description: Optional[str] = None,
) -> PurchaseDecision:
    """
    Evaluate whether a user can afford a purchase using rule-based logic.

    Parameters
    ----------
    balance            : Current account balance
    reserve            : Minimum reserve the user wants to keep untouched
    days_until_income  : Days remaining until next income arrives
    purchase_amount    : Cost of the intended purchase
    expense_description: Optional text description used by ML for context

    Returns
    -------
    PurchaseDecision dataclass with decision + supporting metrics
    """

    # --- Guard against edge cases ---
    if days_until_income <= 0:
        days_until_income = 1  # avoid division by zero

    spendable = balance - reserve
    if spendable < 0:
        spendable = 0.0

    # --- Core rule calculations ---
    daily_limit: float = spendable / days_until_income
    remaining_balance: float = balance - purchase_amount

    # Days of normal spending left after the purchase
    days_left: float = (
        (remaining_balance - reserve) / daily_limit
        if daily_limit > 0
        else 0.0
    )

    # --- Decision rules (rule-based ONLY) ---
    if purchase_amount > daily_limit * 1.5:
        decision = "reject"
    elif purchase_amount > daily_limit:
        decision = "warn"
    else:
        decision = "approve"

    # --- Optional ML enrichment for explanation text ---
    explanation: Optional[str] = None
    if expense_description:
        explanation = _ml_explanation(expense_description, decision)

    return PurchaseDecision(
        decision=decision,
        daily_limit=round(daily_limit, 2),
        remaining_balance=round(remaining_balance, 2),
        days_left=round(days_left, 2),
        explanation=explanation,
    )


# ---------------------------------------------------------------------------
# ML enrichment helper — purely informational, never affects the decision
# ---------------------------------------------------------------------------

def _ml_explanation(description: str, decision: str) -> Optional[str]:
    """
    Attempt to classify the expense via the existing ML model and return
    a human-readable context string.  Fails silently if models are unavailable.
    """
    try:
        import pickle

        with open("models/expense_classifier.pkl", "rb") as f:
            classifier = pickle.load(f)
        with open("models/tfidf_vectorizer.pkl", "rb") as f:
            vectorizer = pickle.load(f)

        category = classifier.predict(vectorizer.transform([description]))[0]
        return (
            f"This looks like a '{category}' expense. "
            f"Decision was based solely on your budget rules."
        )
    except Exception:
        # Models may not be loadable outside the Streamlit app context;
        # silently skip — ML is optional enrichment only.
        return None
