"""Output builders: highlighted original, brief, checklist and client questions.

The brief and checklist are built ONLY from Confirmed points. Everything else
is written as "To be confirmed".
"""
from __future__ import annotations

import html
from typing import List, Optional

import pandas as pd

from analyzer import find_quote
from models import (
    AREAS, CONFIRMED, DEFAULT_QUESTION_LIMIT, LABEL_ORDER, MISSING, PRIORITY_NAMES, TBC,
    UNCLEAR, Point,
)

# --------------------------------------------------------------------------
# Highlighted original request
# --------------------------------------------------------------------------
_STYLE = {
    CONFIRMED: ("#bfe5bf", "✓"),
    UNCLEAR: ("#ffe08a", "?"),
}


def sort_points(points: List[Point], text: str = "") -> List[Point]:
    """Confirmed first, then Unclear, then Missing; inside a label, by position."""
    def position(p: Point) -> int:
        for q in p.quotes:
            span = find_quote(q, text)
            if span:
                return span[0]
        return 10**9
    return sorted(points, key=lambda p: (LABEL_ORDER[p.label], position(p), p.category))


def highlight_html(text: str, points: List[Point], selected_uid: Optional[str] = None) -> str:
    """Return safe HTML of the request with quotes highlighted.

    All text is escaped, so pasted HTML or scripts are shown as plain text.
    """
    spans = []
    for p in points:
        if p.source != "request" or p.label == MISSING:
            continue
        for q in p.quotes:
            span = find_quote(q, text)
            if span:
                spans.append((span[0], span[1], p.label, p.uid))
    spans.sort(key=lambda s: (s[3] != selected_uid, s[0]))   # selected point wins overlaps
    chosen = []
    for s in spans:
        if all(s[1] <= c[0] or s[0] >= c[1] for c in chosen):
            chosen.append(s)
    chosen.sort()

    out, pos = [], 0
    for start, end, label, uid in chosen:
        out.append(html.escape(text[pos:start]))
        colour, mark = _STYLE[label]
        extra = ";outline:2px solid #16365c;font-weight:700" if uid == selected_uid else ""
        out.append(
            f'<mark title="{label}" style="background:{colour};color:#111;padding:0 2px;'
            f'border-radius:3px{extra}">{html.escape(text[start:end])}'
            f'<sup style="font-size:0.7em">{mark}</sup></mark>')
        pos = end
    out.append(html.escape(text[pos:]))
    return ('<div style="white-space:pre-wrap;border:1px solid rgba(128,128,128,.45);'
            'border-radius:8px;padding:12px;line-height:1.6">' + "".join(out) + "</div>")


# --------------------------------------------------------------------------
# Brief
# --------------------------------------------------------------------------
def _confirmed(points: List[Point], category: str) -> List[Point]:
    return [p for p in points if p.label == CONFIRMED and p.category == category]


def _line(p: Point) -> str:
    quote = f" (client: “{p.quotes[0]}”)" if p.quotes else ""
    origin = " [client reply]" if p.source == "client reply" else ""
    return f"- {p.text}{quote}{origin}"


def build_brief(points: List[Point]) -> str:
    """Editable Markdown brief that contains confirmed details only."""
    sections = [
        ("Deliverables", "Deliverable"),
        ("Pages / screens", "Pages"),
        ("Features", "Features"),
        ("Content and materials", "Content"),
        ("Deadline and milestones", "Deadline"),
        ("Budget", "Budget"),
        ("Hosting, responsibilities and approvals", "Responsibilities"),
        ("Design and style", "Design"),
        ("Definition of done", "Definition of done"),
    ]
    lines = ["# Project brief (draft)", "",
             "_Built only from details the client confirmed in writing. "
             f"Anything not confirmed says “{TBC}”._", ""]
    for title, category in sections:
        lines.append(f"## {title}")
        items = _confirmed(points, category)
        lines.extend(_line(p) for p in items) if items else lines.append(f"- {TBC}")
        lines.append("")
    constraints = _confirmed(points, "Constraints")
    lines.append("## Technical constraints")
    lines.extend(_line(p) for p in constraints) if constraints else lines.append("- None stated by the client")
    lines.append("")

    open_items = [p for p in points if p.label == UNCLEAR]
    lines.append("## Needs the client's answer (not part of the confirmed scope)")
    if open_items:
        for p in open_items:
            quote = "; ".join(f"“{q}”" for q in p.quotes)
            detail = f" — {p.text}" if p.category == "Conflict" else ""
            lines.append(f"- {p.category}: {quote}{detail}")
    else:
        lines.append("- No unclear wording found")
    missing = [p for p in points if p.label == MISSING]
    if missing:
        lines.append(f"- Decisions not stated at all: {', '.join(p.category for p in missing)}")
    lines.append("")
    lines.append("**Status: DRAFT. Items marked “To be confirmed” must be answered before work starts.**")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Checklist
# --------------------------------------------------------------------------
CHECKLIST_COLUMNS = ["Done", "Item", "Status", "Evidence"]


def build_checklist(points: List[Point]) -> pd.DataFrame:
    """One row per confirmed item; areas with nothing confirmed read “To be confirmed”."""
    rows = []
    for area in AREAS:
        items = _confirmed(points, area.category)
        if items:
            for p in items:
                rows.append([False, p.text, "Confirmed",
                             f"“{p.quotes[0]}”" if p.quotes else ""])
        else:
            rows.append([False, f"{area.title}: {TBC}", TBC, ""])
    for p in _confirmed(points, "Constraints"):
        rows.append([False, p.text, "Confirmed", f"“{p.quotes[0]}”" if p.quotes else ""])
    return pd.DataFrame(rows, columns=CHECKLIST_COLUMNS)


def _truthy(value) -> bool:
    return False if pd.isna(value) else bool(value)


def checklist_text(df: pd.DataFrame) -> str:
    lines = []
    for _, row in df.iterrows():
        if not str(row.get("Item", "")).strip():
            continue
        box = "x" if _truthy(row.get("Done")) else " "
        lines.append(f"- [{box}] {row['Item']} ({row['Status']})")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Client questions
# --------------------------------------------------------------------------
QUESTION_COLUMNS = ["Include", "Priority", "Question"]


def build_questions(points: List[Point], limit: int = DEFAULT_QUESTION_LIMIT) -> pd.DataFrame:
    """Prioritised questions: blocks starting work first, then deadline/cost, then polish."""
    seen, items = set(), []
    for p in points:
        if p.label == CONFIRMED or not p.question or p.question in seen:
            continue
        seen.add(p.question)
        items.append(p)
    items.sort(key=lambda p: (p.rank, 0 if p.category == "Conflict" else 1,
                              LABEL_ORDER[p.label]))
    rows = [[i < limit, PRIORITY_NAMES.get(p.rank, "Medium"), p.question]
            for i, p in enumerate(items)]
    return pd.DataFrame(rows, columns=QUESTION_COLUMNS)


TONES = ["Friendly", "Formal", "Short"]


def question_message(df: pd.DataFrame, tone: str = "Friendly") -> str:
    chosen = [str(r["Question"]).strip() for _, r in df.iterrows()
              if _truthy(r.get("Include")) and str(r.get("Question", "")).strip()]
    if not chosen:
        return "No questions selected."
    body = "\n".join(f"{i}. {q}" for i, q in enumerate(chosen, 1))
    if tone == "Formal":
        return ("Dear client,\n\nTo prepare an accurate scope, I need the following "
                f"clarifications:\n\n{body}\n\nKind regards")
    if tone == "Short":
        return f"Quick questions before I start:\n{body}"
    return ("Hi! Before I start, could you please clarify a few things so we both expect "
            f"the same result?\n\n{body}\n\nThank you!")