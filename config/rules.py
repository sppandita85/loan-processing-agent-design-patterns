"""The eligibility policy - THRESHOLDS ONLY.

This is the one file to edit to change what the bank will lend against. It holds numbers and
nothing else: no logic, no conditionals, no imports. The code that applies these numbers
lives next door in `rules/eligibility.py`.

The split is deliberate. "Where do I change the minimum credit score?" should have a
one-file answer that a non-programmer can act on.

    IMPORTANT: `income` throughout this project is MONTHLY income.
    The debt-to-income rule compares a *monthly* EMI against it, so a mix of annual and
    monthly figures would silently make every DTI check pass. The 15,000 floor below is a
    monthly floor.
"""
from __future__ import annotations

# --- Hard rules: failing any one of these is an automatic REJECT ---------------------

# Minimum monthly income the applicant must earn.
MIN_MONTHLY_INCOME = 15_000.0

# Maximum share of monthly income that may go to debt, existing plus the new loan's EMI.
# 0.40 == 40%.
MAX_DTI_RATIO = 0.40

# Credit scores below this are an automatic reject.
MIN_CREDIT_SCORE = 650

# The largest loan this product will consider at all.
MAX_REQUESTED_AMOUNT = 250_000.0

# --- Soft rule: flagging this routes to NEEDS_REVIEW, it never rejects ---------------

# A score from MIN_CREDIT_SCORE to this value (both inclusive) clears the hard rule but is
# borderline: good enough not to reject, not good enough to auto-approve. A human decides.
BORDERLINE_CREDIT_MAX = 680

# --- Arithmetic assumptions -----------------------------------------------------------

# The new loan's monthly EMI is estimated as requested_amount / EMI_TERM_MONTHS.
# Deliberately crude: no interest, no amortisation. A real screener would take the term and
# rate from the product, but a simple, visible division keeps the DTI arithmetic something a
# student can verify in their head.
EMI_TERM_MONTHS = 60
