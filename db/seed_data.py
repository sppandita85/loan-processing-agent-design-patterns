"""The 15 practice applications - pure literals, plus a self-check.

Each row carries an `expect` field naming the recommendation it is designed to produce.
That field is NOT a database column and is never inserted: it is the fixture's stated
intent, and `validate()` runs the real eligibility rules over every row to prove the
numbers actually deliver it.

Why bother: a fixture that does not exercise what its name claims produces a demo that
looks broken with no code defect behind it - the worst kind of bug to chase in a
classroom. Catching it at seed time turns an hour of confusion into one clear error.

DESIGNING FOR "EACH HARD RULE, FAILED IN ISOLATION"
The smoke test asserts that each hard rule can fail on its own. That is harder than it
sounds, because the rules interact: a low income does not just fail the income rule, it
also inflates the debt-to-income ratio, and a very large requested amount inflates the
instalment inside that same ratio. The four rejection rows below are tuned so exactly one
rule fails and the other three comfortably pass - see the comment on each.
"""
from __future__ import annotations

from rules.eligibility import CHECK_REGISTRY

APPROVE = "APPROVE"
REJECT = "REJECT"
NEEDS_REVIEW = "NEEDS_REVIEW"

# Names the smoke test looks rows up by, so a renamed applicant breaks the seed rather
# than silently making a test assert nothing.
CLEAR_APPROVE = "Ananya Sharma"
FAILS_INCOME_ONLY = "Sanjay Gupta"
FAILS_DTI_ONLY = "Priya Nair"
FAILS_CREDIT_ONLY = "Arjun Menon"
FAILS_AMOUNT_ONLY = "Kavita Desai"
BORDERLINE_CREDIT = "Deepak Joshi"
ALL_DATA_ABSENT = "Unnamed Walk-in"
MISSING_SOME_DATA = "Farhan Qureshi"
FAILS_EVERYTHING = "Ramesh Pillai"

APPLICATIONS: list[dict] = [
    # --- clear approvals ---------------------------------------------------------
    {
        "applicant_name": CLEAR_APPROVE, "income": 60_000, "employment_status": "salaried",
        "existing_monthly_debt": 8_000, "requested_amount": 200_000, "credit_score": 745,
        "expect": APPROVE,  # DTI 18.9%
    },
    {
        "applicant_name": "Rohit Verma", "income": 85_000, "employment_status": "salaried",
        "existing_monthly_debt": 5_000, "requested_amount": 150_000, "credit_score": 790,
        "expect": APPROVE,  # DTI 8.8%
    },
    {
        "applicant_name": "Meera Iyer", "income": 32_000, "employment_status": "self_employed",
        "existing_monthly_debt": 2_000, "requested_amount": 90_000, "credit_score": 705,
        "expect": APPROVE,  # DTI 10.9%
    },
    {
        # Boundary: requested amount sits EXACTLY on the 250,000 ceiling, which passes.
        "applicant_name": "Vikram Rao", "income": 120_000, "employment_status": "salaried",
        "existing_monthly_debt": 15_000, "requested_amount": 250_000, "credit_score": 812,
        "expect": APPROVE,  # DTI 16.0%
    },
    {
        # Boundary: credit score 681 is one point ABOVE the borderline band, so it is a
        # clean approval. Pairs with Sunita Kaur below, who sits at the other edge.
        "applicant_name": "Nikhil Shah", "income": 52_000, "employment_status": "salaried",
        "existing_monthly_debt": 6_000, "requested_amount": 160_000, "credit_score": 681,
        "expect": APPROVE,  # DTI 16.7%
    },

    # --- each hard rule, failed in isolation --------------------------------------
    {
        # INCOME ONLY. A small ask (100,000) and light existing debt keep DTI at 33.3%,
        # so the low income does not drag the ratio over the line as well.
        "applicant_name": FAILS_INCOME_ONLY, "income": 14_000,
        "employment_status": "salaried", "existing_monthly_debt": 3_000,
        "requested_amount": 100_000, "credit_score": 720,
        "expect": REJECT,
    },
    {
        # DTI ONLY, and only JUST over: 40.7% against a 40% ceiling. Income, credit and
        # amount are all comfortable, so this row isolates the ratio itself.
        "applicant_name": FAILS_DTI_ONLY, "income": 50_000,
        "employment_status": "self_employed", "existing_monthly_debt": 17_000,
        "requested_amount": 200_000, "credit_score": 730,
        "expect": REJECT,
    },
    {
        # CREDIT ONLY.
        "applicant_name": FAILS_CREDIT_ONLY, "income": 55_000,
        "employment_status": "salaried", "existing_monthly_debt": 6_000,
        "requested_amount": 150_000, "credit_score": 590,
        "expect": REJECT,  # DTI 15.5%
    },
    {
        # AMOUNT ONLY. A high income absorbs the larger instalment, so the oversized ask
        # does not also break the DTI rule.
        "applicant_name": FAILS_AMOUNT_ONLY, "income": 90_000,
        "employment_status": "salaried", "existing_monthly_debt": 5_000,
        "requested_amount": 400_000, "credit_score": 760,
        "expect": REJECT,  # DTI 13.0%
    },

    # --- borderline: soft flag only, no hard failure -------------------------------
    {
        "applicant_name": BORDERLINE_CREDIT, "income": 48_000, "employment_status": "salaried",
        "existing_monthly_debt": 4_000, "requested_amount": 120_000, "credit_score": 655,
        "expect": NEEDS_REVIEW,
    },
    {
        "applicant_name": "Anita Bose", "income": 36_000, "employment_status": "self_employed",
        "existing_monthly_debt": 3_000, "requested_amount": 100_000, "credit_score": 678,
        "expect": NEEDS_REVIEW,
    },
    {
        # Double boundary: income EXACTLY at the 15,000 floor (which passes) and a credit
        # score EXACTLY at 650 (which clears the hard rule but is borderline).
        "applicant_name": "Sunita Kaur", "income": 15_000, "employment_status": "retired",
        "existing_monthly_debt": 1_000, "requested_amount": 250_000, "credit_score": 650,
        "expect": NEEDS_REVIEW,  # DTI 34.4%
    },

    # --- incomplete data: must NEVER be rejected for it ----------------------------
    {
        # One field absent, so the debt-to-income rule cannot run. Everything else does.
        "applicant_name": MISSING_SOME_DATA, "income": 45_000,
        "employment_status": "salaried", "existing_monthly_debt": None,
        "requested_amount": 130_000, "credit_score": 700,
        "expect": NEEDS_REVIEW,
    },
    {
        # Nothing at all beyond a name. The point of this row is that it comes back
        # NEEDS_REVIEW and never REJECT - you do not decline someone because a form was
        # blank. Every check reports missing_data and raises a soft flag.
        "applicant_name": ALL_DATA_ABSENT, "income": None, "employment_status": None,
        "existing_monthly_debt": None, "requested_amount": None, "credit_score": None,
        "expect": NEEDS_REVIEW,
    },

    # --- everything wrong at once --------------------------------------------------
    {
        "applicant_name": FAILS_EVERYTHING, "income": 12_000, "employment_status": "unemployed",
        "existing_monthly_debt": 9_000, "requested_amount": 300_000, "credit_score": 540,
        "expect": REJECT,  # all four hard rules break
    },
]

# Columns actually inserted - `expect` is fixture metadata and stays out of the database.
COLUMNS = ("applicant_name", "income", "employment_status", "existing_monthly_debt",
           "requested_amount", "credit_score")


def _expected_outcome(application: dict) -> str:
    """Mirrors the arbitration ladder for a sound screening: hard fail beats soft flag."""
    results = [check(application) for check in CHECK_REGISTRY.values()]
    if any(r["hard_fail"] for r in results):
        return REJECT
    if any(r["soft_flag"] for r in results):
        return NEEDS_REVIEW
    return APPROVE


def validate() -> None:
    """Fails the seed if any row does not actually produce the outcome it claims."""
    problems = []

    if len(APPLICATIONS) != 15:
        problems.append(f"expected 15 applications, found {len(APPLICATIONS)}")

    names = [a["applicant_name"] for a in APPLICATIONS]
    if len(set(names)) != len(names):
        problems.append("applicant names must be unique - the smoke test looks rows up by name")

    for application in APPLICATIONS:
        actual = _expected_outcome(application)
        if actual != application["expect"]:
            problems.append(
                f"{application['applicant_name']}: fixture claims {application['expect']} "
                f"but the rules produce {actual}"
            )

    # The four isolation rows must break exactly one hard rule each, or the smoke test's
    # "correct reason" assertion would pass for the wrong reason.
    isolation = {
        FAILS_INCOME_ONLY: "minimum_income",
        FAILS_DTI_ONLY: "debt_to_income",
        FAILS_CREDIT_ONLY: "credit_score",
        FAILS_AMOUNT_ONLY: "requested_amount",
    }
    by_name = {a["applicant_name"]: a for a in APPLICATIONS}
    for name, expected_rule in isolation.items():
        application = by_name.get(name)
        if application is None:
            problems.append(f"missing isolation fixture: {name}")
            continue
        broken = [n for n, check in CHECK_REGISTRY.items() if check(application)["hard_fail"]]
        if broken != [expected_rule]:
            problems.append(
                f"{name} should break ONLY {expected_rule}, but breaks {broken or 'nothing'}"
            )

    if problems:
        raise AssertionError(
            "Seed data is inconsistent with the eligibility rules:\n  - "
            + "\n  - ".join(problems)
        )
