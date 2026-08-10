"""Generates BUILD_PHASES.pdf - the six build phases in plain language.

A hand-out for a non-technical audience: what each phase does and what you can see when
it works. Rerun it whenever the phase statuses change.

Usage:
    pip install reportlab      # NOT in requirements.txt - this is a documentation tool,
    python scripts/make_phase_pdf.py   # not something the screener needs to run
"""
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageTemplate,
                                PageBreak, Paragraph, Spacer, Table, TableStyle)

from pathlib import Path

OUT = str(Path(__file__).resolve().parent.parent / "BUILD_PHASES.pdf")

INK = colors.HexColor("#1a2233")
MUTED = colors.HexColor("#5b6472")
ACCENT = colors.HexColor("#1f4e79")
DONE = colors.HexColor("#1b7a45")
TODO = colors.HexColor("#8a6d1f")
RULE = colors.HexColor("#d4d9e0")
BAND = colors.HexColor("#eef2f7")

ss = getSampleStyleSheet()

title = ParagraphStyle("title", parent=ss["Title"], fontName="Helvetica-Bold",
                       fontSize=21, leading=25, textColor=INK, alignment=TA_LEFT,
                       spaceAfter=2)
subtitle = ParagraphStyle("subtitle", parent=ss["Normal"], fontName="Helvetica",
                          fontSize=10.5, leading=15, textColor=MUTED, spaceAfter=14)
h2 = ParagraphStyle("h2", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=13,
                    leading=17, textColor=ACCENT, spaceBefore=15, spaceAfter=6)
body = ParagraphStyle("body", parent=ss["Normal"], fontName="Helvetica", fontSize=10,
                      leading=14.5, textColor=INK, spaceAfter=7)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=13, bulletIndent=3, spaceAfter=3.5)
small = ParagraphStyle("small", parent=body, fontSize=9, leading=13, textColor=MUTED)
cell = ParagraphStyle("cell", parent=body, fontSize=9.2, leading=12.8, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold")
phase_h = ParagraphStyle("phase_h", parent=ss["Normal"], fontName="Helvetica-Bold",
                         fontSize=12, leading=15, textColor=colors.white)
label = ParagraphStyle("label", parent=body, fontName="Helvetica-Bold", fontSize=9.5,
                       leading=13, textColor=MUTED, spaceAfter=2)

story = []


def para(text, style=body):
    story.append(Paragraph(text, style))


def bullets(items, style=bullet):
    for item in items:
        story.append(Paragraph(item, style, bulletText="•"))


def phase_block(number, name, status, done, activities, outcome):
    """One phase: coloured header bar, the activities, then the visible outcome."""
    colour = DONE if done else TODO
    header = Table(
        [[Paragraph(f"Phase {number} &nbsp;&mdash;&nbsp; {name}", phase_h),
          Paragraph(f'<font color="white"><b>{status}</b></font>',
                    ParagraphStyle("s", parent=cell, alignment=2, textColor=colors.white))]],
        colWidths=[112 * mm, 45 * mm])
    header.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colour),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    inner = [Paragraph("What we do", label)]
    for item in activities:
        inner.append(Paragraph(item, bullet, bulletText="•"))
    inner.append(Spacer(1, 4))
    inner.append(Paragraph("What you can see when it works", label))
    inner.append(Paragraph(outcome, small))

    box = Table([[inner]], colWidths=[157 * mm])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BAND),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(KeepTogether([header, box, Spacer(1, 11)]))


# ---------------------------------------------------------------- front matter
para("Loan Application Screener", title)
para("How we build it, one phase at a time &mdash; a plain-language guide<br/>"
     "Agentic AI training project &nbsp;&bull;&nbsp; 10 August 2026", subtitle)

para("What we are building", h2)
para("A computer assistant that reads a loan application and checks it against the bank's "
     "lending rules. It then suggests one of three answers: <b>Approve</b>, <b>Reject</b>, "
     "or <b>Needs Review</b>.")
para("The assistant never actually decides anything. It only makes a suggestion, and shows "
     "its full working. A human loan officer reads that suggestion and makes the real "
     "decision. This is deliberate: a machine should not be the last word on whether "
     "someone gets a loan.")

para("The four helpers (we call them agents)", h2)
para("The work is split between four small programs. Each one has a single job, and they "
     "run one after another, passing their results along:")

agents = [
    ["1. Planner", "Decides <b>which</b> rules to check for this application. It makes the "
                   "to-do list; it does not tick anything off."],
    ["2. Executor", "Actually runs each rule and writes down the result, including the real "
                    "numbers, so the working can be seen."],
    ["3. Validator", "Double-checks the work: did every rule run? Did it use the data we "
                     "actually had? Is the maths right?"],
    ["4. Arbitration", "Adds it all up into one suggestion, using fixed rules. This one is "
                       "plain, ordinary code &mdash; no artificial intelligence involved."],
]
table = Table([[Paragraph(a, cellb), Paragraph(b, cell)] for a, b in agents],
              colWidths=[32 * mm, 125 * mm])
table.setStyle(TableStyle([
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LINEBELOW", (0, 0), (-1, -2), 0.5, RULE),
    ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ("LEFTPADDING", (0, 0), (0, -1), 0),
]))
story.append(table)
story.append(Spacer(1, 6))

para("Two ideas worth holding on to", h2)
bullets([
    "<b>The AI helps, but never decides.</b> The language model writes the to-do list and "
    "explains things in readable English. It is never allowed to judge whether a rule "
    "passed, and never allowed to pick the final suggestion. Those are fixed rules in code.",
    "<b>If the AI stops working, the screening still runs.</b> There is a sensible backup "
    "for every step that uses it. The suggestion that comes out is exactly the same &mdash; "
    "only the wording of the explanation changes.",
])

# ---------------------------------------------------------------- the phases
# Page 1 is the overview; the phases start cleanly on page 2. Without this break the first
# phase block cannot fit in what is left of page 1 and leaves a large gap behind it.
story.append(PageBreak())
para("The six build phases", ParagraphStyle("h2top", parent=h2, spaceBefore=0))
para("Each phase produces something you can run and look at. We stop and review at the end "
     "of every one before starting the next.", small)
story.append(Spacer(1, 4))

phase_block(
    1, "The skeleton", "DONE", True,
    ["Set up the project folders and install the software libraries we need.",
     "Write down the 'shared notebook' &mdash; the list of facts the four helpers pass "
     "between each other (the applicant's income, the results, the final suggestion).",
     "Create the four helpers as empty shells that do nothing yet.",
     "Connect them in order: Planner, then Executor, then Validator, then Arbitration.",
     "Add a small command that runs one made-up application through the whole chain."],
    "Running the command prints the route taken: <b>planner &rarr; executor &rarr; validator "
    "&rarr; arbitration</b>. Nothing is judged yet &mdash; every helper simply announces "
    "itself, so we can prove the plumbing works before adding anything real.")

phase_block(
    2, "The lending rules", "DONE", True,
    ["Write the bank's four rules in one small file, as plain numbers: a minimum income of "
     "15,000 a month; total debt no more than 40% of income; a credit score of at least "
     "650; and a maximum loan of 250,000.",
     "Keep those numbers separate from the code that uses them, so anyone can change the "
     "policy without touching the programming.",
     "Teach the Executor to run each rule and record the real figures, not just pass or fail.",
     "Teach Arbitration to turn those results into one suggestion, using simple 'if this, "
     "then that' logic that anyone can read.",
     "Handle the awkward cases: a missing figure, a score sitting right on the boundary, an "
     "application with nothing filled in at all."],
    "A good applicant now gets <b>Approve</b>, a poor one gets <b>Reject</b>, and a "
    "borderline one gets <b>Needs Review</b> &mdash; each with the actual sums shown, such "
    "as \"(21,000 existing + 3,333 estimated instalment) / 60,000 income = 40.6%, above the "
    "40% ceiling\". Importantly, an application with missing information is never rejected; "
    "it goes to a human instead.")

phase_block(
    3, "Bringing in the AI", "DONE", True,
    ["Connect to the language model running on this machine, with a strict time limit so a "
     "stuck model can never freeze the system.",
     "Let the Planner ask the AI which checks to run &mdash; while never showing it the "
     "bank's actual thresholds.",
     "Add two safety nets: if the AI invents a rule that does not exist, throw it away; if "
     "it forgets a rule that does exist, put it back.",
     "Have the Validator confirm the work in code, then ask the AI only to explain that "
     "conclusion in readable English.",
     "Make sure everything keeps working when the AI is switched off entirely."],
    "The AI now writes the plan and the explanations. On the very first real run it forgot "
    "to check the credit score &mdash; the safety net caught it, put it back, and said so "
    "openly. We also proved that unplugging the AI completely changes none of the "
    "suggestions, only the wording.")

phase_block(
    4, "Storing the data", "DONE", True,
    ["Create a database to hold applications and decisions.",
     "Design the tables: one for applicants, one for the officer's current decision, and one "
     "permanent history that can never be edited or erased.",
     "Load 15 realistic practice applications &mdash; some clearly good, some clearly bad "
     "(with each rule broken on its own), and a few genuinely borderline.",
     "Deliberately leave the suggestion out of the practice data, so it has to be worked "
     "out fresh each time and the system is genuinely being tested.",
     "Make sure a database that is switched off produces a clear message, not a wall of "
     "technical errors."],
    "A single command fills the database with the 15 practice applications, and the screener "
    "can read a real application instead of a made-up one.")

phase_block(
    5, "The screen the loan officer uses", "DONE", True,
    ["Build a web page listing the applications waiting to be reviewed.",
     "Show the suggestion clearly at the top, with the reason for it.",
     "Show every check that ran, side by side: the applicant's actual figure against the "
     "bank's limit, and whether it passed.",
     "Show which helpers ran, and what the AI contributed, so nothing is hidden.",
     "Add the three buttons the officer needs: Approve, Override, or Reject &mdash; with "
     "Override requiring a written reason.",
     "Save every decision to the database, and add it to the permanent history."],
    "A loan officer can open the page, read the suggestion together with all its working, "
    "disagree with it if they wish, and record their own decision. Nothing about the "
    "suggestion is a mystery.")

phase_block(
    6, "Testing it properly", "DONE", True,
    ["Write an automatic test that runs the whole system against the real database and the "
     "real AI.",
     "Check that a strong application is approved, and that breaking each rule on its own "
     "produces a rejection naming the right rule.",
     "Check that a borderline credit score goes to Needs Review.",
     "Check that an officer's decision is saved properly and also recorded in the permanent "
     "history.",
     "Switch the AI off and confirm the system still produces the very same suggestions.",
     "Write the short guides explaining how to run and change the project."],
    "One command runs every test and prints <b>SMOKE TEST PASSED</b>. That is the signal "
    "the project is finished and genuinely works.")

# ---------------------------------------------------------------- closing
para("Where we are today", h2)
para("<b>All six phases are finished.</b> The screener reads a real application from the "
     "database, applies all four lending rules, checks its own work, and produces a "
     "suggestion with full reasoning. A loan officer can open the screen, see every figure "
     "behind that suggestion, and approve it, reject it, or overrule it &mdash; with every "
     "decision kept in a permanent history.")
para("The automatic test passes all 47 of its checks. Among them is the one that matters "
     "most: with the AI switched off completely, every single suggestion comes out exactly "
     "the same. The AI makes the explanations easier to read. It does not decide who gets "
     "a loan.")

commands = [
    ["python -m db.seed", "Loads the 15 practice applications."],
    ["python -m scripts.smoke_test", "Runs every test. Should print SMOKE TEST PASSED."],
    ["streamlit run ui/app.py", "Opens the loan officer's screen in a browser."],
]
cmd_table = Table([[Paragraph(f'<font face="Courier">{c}</font>', cell), Paragraph(d, cell)]
                   for c, d in commands], colWidths=[62 * mm, 95 * mm])
cmd_table.setStyle(TableStyle([
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LINEBELOW", (0, 0), (-1, -2), 0.5, RULE),
    ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ("LEFTPADDING", (0, 0), (0, -1), 0),
]))
# Kept together so the table can never orphan onto a page without its heading.
story.append(KeepTogether([
    Paragraph("Try it yourself", h2),
    Paragraph("Three commands, once the database and the AI are running:", small),
    cmd_table,
]))


# ---------------------------------------------------------------- render
def decorate(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(26 * mm, 16 * mm, 184 * mm, 16 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(26 * mm, 11 * mm, "Loan Application Screener - build phases")
    canvas.drawRightString(184 * mm, 11 * mm, f"Page {doc.page}")
    canvas.restoreState()


doc = BaseDocTemplate(OUT, pagesize=A4, title="Loan Application Screener - Build Phases",
                      author="Agentic AI training", leftMargin=26 * mm, rightMargin=26 * mm,
                      topMargin=20 * mm, bottomMargin=22 * mm)
frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
doc.addPageTemplates([PageTemplate(id="main", frames=[frame], onPage=decorate)])
doc.build(story)
print("wrote", OUT)
