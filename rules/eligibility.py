"""The eligibility checks - one function per rule.

Thresholds come from `config/rules.py`; this file only applies them. Every check has the
same signature and returns the same dict shape, which is what lets the Executor run them
from a registry without knowing anything about any individual rule.

The result dict:

    name             stable identifier, used by the Planner and Validator
    label            human-readable name, shown in the UI
    passed           did this check clear the HARD rule?
    value            the actual computed number (or None if it could not be computed)
    value_display    that number, preformatted for display
    threshold_display the rule it was compared against, preformatted
    hard_fail        True => automatic REJECT
    soft_flag        True => route to NEEDS_REVIEW for a human
    detail           one sentence explaining the outcome, including the arithmetic
    skipped_reason   None if the rule was actually evaluated; otherwise why it was not
                     ("missing_data" | "not_computable"). The Validator reads this to tell
                     "the data was absent" apart from "the Executor failed to use data that
                     was right there" - only the second is a defect.

`hard_fail` and `soft_flag` are what Arbitration reads. Nothing else in the pipeline is
allowed to decide the outcome - see graph/nodes/arbitration.py.

MISSING DATA NEVER REJECTS. A check whose input is absent returns hard_fail=False,
soft_flag=True: the application goes to a human, it is not turned down. Rejecting someone
because a number never reached the database would be a defect, not a credit decision.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping

from config.rules import (
    BORDERLINE_CREDIT_MAX,
    EMI_TERM_MONTHS,
    MAX_DTI_RATIO,
    MAX_REQUESTED_AMOUNT,
    MIN_CREDIT_SCORE,
    MIN_MONTHLY_INCOME,
)

Application = Mapping[str, Any]
CheckResult = dict[str, Any]


# --- shared helpers -------------------------------------------------------------------

def estimate_emi(requested_amount: float) -> float:
    """The new loan's estimated monthly instalment.

    Exported (rather than inlined into the DTI check) because the Validator recomputes the
    DTI arithmetic from the raw application to confirm the Executor recorded a value that
    still matches its inputs - which is how a stale result gets caught.
    """
    return requested_amount / EMI_TERM_MONTHS


def compute_dti(income: float, existing_monthly_debt: float, requested_amount: float) -> float:
    """Total monthly debt burden as a share of monthly income, including the new EMI."""
    return (existing_monthly_debt + estimate_emi(requested_amount)) / income


def _missing(name: str, label: str, threshold_display: str, *fields: str) -> CheckResult:
    """The result for a check that could not run because its input was absent.

    soft_flag, never hard_fail. This single helper is why the "application with all data
    absent" case lands on NEEDS_REVIEW instead of REJECT.
    """
    named = ", ".join(fields)
    return {
        "name": name,
        "label": label,
        "passed": False,
        "value": None,
        "value_display": "not provided",
        "threshold_display": threshold_display,
        "hard_fail": False,
        "soft_flag": True,
        "detail": f"Could not run: {named} missing from the application. Referred for review.",
        "skipped_reason": "missing_data",
    }


# --- the four rules -------------------------------------------------------------------

def check_minimum_income(app: Application) -> CheckResult:
    """HARD: monthly income must be at least MIN_MONTHLY_INCOME."""
    label = "Minimum income"
    threshold_display = f">= {MIN_MONTHLY_INCOME:,.0f} / month"
    income = app.get("income")
    if income is None:
        return _missing("minimum_income", label, threshold_display, "income")

    passed = income >= MIN_MONTHLY_INCOME
    return {
        "name": "minimum_income",
        "label": label,
        "passed": passed,
        "value": income,
        "value_display": f"{income:,.0f} / month",
        "threshold_display": threshold_display,
        "hard_fail": not passed,
        "soft_flag": False,
        "detail": (
            f"Monthly income {income:,.0f} "
            f"{'meets' if passed else 'is below'} the {MIN_MONTHLY_INCOME:,.0f} minimum."
        ),
        "skipped_reason": None,
    }


def check_debt_to_income(app: Application) -> CheckResult:
    """HARD: (existing monthly debt + estimated new EMI) / monthly income must be <= 40%."""
    label = "Debt-to-income"
    threshold_display = f"<= {MAX_DTI_RATIO:.0%}"

    absent = [
        field
        for field in ("income", "existing_monthly_debt", "requested_amount")
        if app.get(field) is None
    ]
    if absent:
        return _missing("debt_to_income", label, threshold_display, *absent)

    income = app["income"]
    existing = app["existing_monthly_debt"]
    requested = app["requested_amount"]

    # Guard the division. Zero income is already an automatic reject via the income rule,
    # and hard_fail beats soft_flag in Arbitration, so surfacing this as "cannot compute"
    # does not weaken the outcome - it just avoids a ZeroDivisionError.
    if income <= 0:
        return {
            "name": "debt_to_income",
            "label": label,
            "passed": False,
            "value": None,
            "value_display": "not computable",
            "threshold_display": threshold_display,
            "hard_fail": False,
            "soft_flag": True,
            "detail": f"Cannot compute a ratio against income of {income:,.0f}.",
            # NOT "missing_data": the income figure is present, it is just unusable as a
            # divisor. The Validator must not read this as an Executor defect.
            "skipped_reason": "not_computable",
        }

    emi = estimate_emi(requested)
    dti = compute_dti(income, existing, requested)
    passed = dti <= MAX_DTI_RATIO
    return {
        "name": "debt_to_income",
        "label": label,
        "passed": passed,
        "value": dti,
        "value_display": f"{dti:.1%}",
        "threshold_display": threshold_display,
        "hard_fail": not passed,
        "soft_flag": False,
        "detail": (
            f"({existing:,.0f} existing + {emi:,.0f} estimated EMI on {requested:,.0f} "
            f"over {EMI_TERM_MONTHS} months) / {income:,.0f} income = {dti:.1%}, "
            f"{'within' if passed else 'above'} the {MAX_DTI_RATIO:.0%} ceiling."
        ),
        "skipped_reason": None,
    }


def check_credit_score(app: Application) -> CheckResult:
    """HARD below MIN_CREDIT_SCORE. SOFT between MIN_CREDIT_SCORE and BORDERLINE_CREDIT_MAX.

    The borderline band clears the hard rule (passed=True) but raises soft_flag, so the
    application is neither rejected nor auto-approved - a human looks at it.
    """
    label = "Credit score"
    threshold_display = f">= {MIN_CREDIT_SCORE}"
    score = app.get("credit_score")
    if score is None:
        return _missing("credit_score", label, threshold_display, "credit_score")

    if score < MIN_CREDIT_SCORE:
        passed, hard_fail, soft_flag = False, True, False
        detail = f"Credit score {score} is below the {MIN_CREDIT_SCORE} minimum."
    elif score <= BORDERLINE_CREDIT_MAX:
        passed, hard_fail, soft_flag = True, False, True
        detail = (
            f"Credit score {score} clears the {MIN_CREDIT_SCORE} minimum but is borderline "
            f"({MIN_CREDIT_SCORE}-{BORDERLINE_CREDIT_MAX}). Referred for review."
        )
    else:
        passed, hard_fail, soft_flag = True, False, False
        detail = f"Credit score {score} is comfortably above the {MIN_CREDIT_SCORE} minimum."

    return {
        "name": "credit_score",
        "label": label,
        "passed": passed,
        "value": score,
        "value_display": str(score),
        "threshold_display": threshold_display,
        "hard_fail": hard_fail,
        "soft_flag": soft_flag,
        "detail": detail,
        "skipped_reason": None,
    }


def check_requested_amount(app: Application) -> CheckResult:
    """HARD: the requested amount must not exceed MAX_REQUESTED_AMOUNT."""
    label = "Requested amount"
    threshold_display = f"<= {MAX_REQUESTED_AMOUNT:,.0f}"
    requested = app.get("requested_amount")
    if requested is None:
        return _missing("requested_amount", label, threshold_display, "requested_amount")

    passed = requested <= MAX_REQUESTED_AMOUNT
    return {
        "name": "requested_amount",
        "label": label,
        "passed": passed,
        "value": requested,
        "value_display": f"{requested:,.0f}",
        "threshold_display": threshold_display,
        "hard_fail": not passed,
        "soft_flag": False,
        "detail": (
            f"Requested {requested:,.0f} "
            f"{'is within' if passed else 'exceeds'} the {MAX_REQUESTED_AMOUNT:,.0f} maximum."
        ),
        "skipped_reason": None,
    }


# --- the registry ---------------------------------------------------------------------

# The Executor dispatches through this, and the Planner may only choose names from it - so a
# model cannot invent a rule that this bank does not have.
CHECK_REGISTRY: dict[str, Callable[[Application], CheckResult]] = {
    "minimum_income": check_minimum_income,
    "debt_to_income": check_debt_to_income,
    "credit_score": check_credit_score,
    "requested_amount": check_requested_amount,
}

# Every check is mandatory on every application: there is no rule here that only applies to
# some applicants. So the Planner's fallback checklist is simply "all of them", and the
# Validator treats a missing name as a failed validation.
DEFAULT_CHECKLIST: list[str] = list(CHECK_REGISTRY)

# The applicant fields each check reads. The Validator uses this to tell a genuine data gap
# apart from an Executor defect: if a check reported "missing_data" while every field it
# needed was present in state, something is wrong with the run, not with the application.
REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "minimum_income": ("income",),
    "debt_to_income": ("income", "existing_monthly_debt", "requested_amount"),
    "credit_score": ("credit_score",),
    "requested_amount": ("requested_amount",),
}

# One line per check, shown to the Planner LLM so it can choose by meaning rather than by
# guessing what a name implies. Deliberately states WHAT each rule looks at and never the
# threshold - the model plans the checklist, it does not get to know or apply the numbers.
CHECK_DESCRIPTIONS: dict[str, str] = {
    "minimum_income": "Whether the applicant's monthly income clears the product's floor.",
    "debt_to_income": "Whether existing monthly debt plus the new loan's EMI is affordable "
                      "relative to monthly income.",
    "credit_score": "Whether the applicant's credit score is acceptable, including the "
                    "borderline band that needs a human look.",
    "requested_amount": "Whether the amount requested is within what this product lends.",
}
