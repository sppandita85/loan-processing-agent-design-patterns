-- Loan screening schema. Applied by `python -m db.seed` against a freshly created
-- loan_processing_db, so no IF NOT EXISTS guards are needed here.

-- ---------------------------------------------------------------------------
-- Loan applications.
--
-- Every applicant figure is NULLABLE. That is deliberate, not lax: real applications
-- arrive incomplete, and the screener's handling of missing data is something this
-- project has to demonstrate. A NOT NULL here would make that untestable.
--
-- `income` is MONTHLY income - the debt-to-income rule compares a monthly instalment
-- against it. See config/rules.py.
--
-- `recommendation` is NOT seeded. It starts NULL and is written at runtime by the
-- arbitration node, so that screening is a genuine test rather than a read of an
-- answer someone typed in earlier.
--
-- status: new -> screened (the graph ran) -> decided (an officer acted)
-- ---------------------------------------------------------------------------
CREATE TABLE applications (
    application_id        SERIAL PRIMARY KEY,
    applicant_name        TEXT        NOT NULL,
    income                NUMERIC(14, 2),
    employment_status     TEXT,
    existing_monthly_debt NUMERIC(14, 2),
    requested_amount      NUMERIC(14, 2),
    credit_score          INTEGER,
    submitted_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    status                TEXT        NOT NULL DEFAULT 'new'
                                      CHECK (status IN ('new', 'screened', 'decided')),
    recommendation        TEXT        CHECK (recommendation IN
                                             ('APPROVE', 'REJECT', 'NEEDS_REVIEW'))
);

CREATE INDEX applications_status_idx ON applications (status);

-- ---------------------------------------------------------------------------
-- The loan officer's decision. ONE row per application (UNIQUE + upsert), holding the
-- CURRENT decision only. The full history lives in screening_audit_log.
--
--   officer_action  approved   - the officer agreed with the recommendation
--                   rejected   - the officer declined the loan
--                   overridden - the officer disagreed with the recommendation
--   final_decision  what actually happens to the loan, regardless of what was recommended
--   recommendation  what the agent suggested AT THE TIME, kept so a later change to the
--                   rules cannot rewrite history about what the officer was shown
-- ---------------------------------------------------------------------------
CREATE TABLE officer_decisions (
    decision_id     SERIAL PRIMARY KEY,
    application_id  INTEGER     NOT NULL UNIQUE REFERENCES applications (application_id),
    recommendation  TEXT        NOT NULL,
    officer_action  TEXT        NOT NULL CHECK (officer_action IN
                                                ('approved', 'rejected', 'overridden')),
    final_decision  TEXT        NOT NULL CHECK (final_decision IN ('APPROVE', 'REJECT')),
    note            TEXT,
    officer_name    TEXT        NOT NULL,
    decided_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Append-only audit trail. Separate from officer_decisions because that table is
-- upserted and therefore only ever shows the latest decision, while an audit log must
-- retain superseded ones: an application approved, then reopened and rejected, must
-- leave BOTH entries readable. Nothing in this project ever UPDATEs or DELETEs here.
--
-- action: screened | approved | rejected | overridden
-- ---------------------------------------------------------------------------
CREATE TABLE screening_audit_log (
    audit_id        SERIAL PRIMARY KEY,
    application_id  INTEGER     NOT NULL REFERENCES applications (application_id),
    action          TEXT        NOT NULL,
    detail          TEXT,
    actor           TEXT        NOT NULL DEFAULT 'system',
    occurred_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX screening_audit_log_application_idx
    ON screening_audit_log (application_id, audit_id);
