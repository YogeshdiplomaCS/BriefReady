"""Shared data models, constants and settings for BriefReady.

Everything the other modules agree on lives here: the Point model, the labels,
the decision areas that every brief should settle, and the vague-wording rules.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path
from dataclasses import dataclass
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------
# Labels and limits
# --------------------------------------------------------------------------
CONFIRMED, UNCLEAR, MISSING = "Confirmed", "Unclear", "Missing"
LABELS = (CONFIRMED, UNCLEAR, MISSING)
LABEL_ORDER = {CONFIRMED: 0, UNCLEAR: 1, MISSING: 2}

MAX_REQUEST_CHARS = 5000
MAX_REPLY_CHARS = 3000
DEFAULT_QUESTION_LIMIT = 5
TBC = "To be confirmed"

PRIORITY_NAMES = {1: "High", 2: "Medium", 3: "Low"}

# Categories a point may belong to.
CATEGORIES = [
    "Deliverable", "Pages", "Features", "Content", "Deadline", "Budget",
    "Responsibilities", "Design", "Definition of done", "Constraints",
    "Scope", "Conflict",
]


# --------------------------------------------------------------------------
# Point: one reviewed statement about the request
# --------------------------------------------------------------------------
class Point(BaseModel):
    """One reviewed item. Confirmed and Unclear points must carry a quote."""

    uid: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    category: str
    label: Literal["Confirmed", "Unclear", "Missing"]
    text: str
    quotes: List[str] = Field(default_factory=list)
    source: str = "request"          # request | client reply | checklist
    question: Optional[str] = None   # question to ask the client, if any
    rank: int = 2                    # 1 = blocks starting work, 3 = polish
    note: str = ""


class AIPoint(BaseModel):
    """Shape we accept from the language model (validated before use)."""

    category: str
    label: Literal["Confirmed", "Unclear"]
    text: str
    quote: str


# --------------------------------------------------------------------------
# Decision areas every brief should settle
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Area:
    category: str
    title: str
    question: str
    rank: int


AREAS = [
    Area("Deliverable", "Deliverable",
         "What exactly should be delivered (for example a website, app, logo or report)?", 1),
    Area("Pages", "Pages / screens",
         "How many pages or screens are needed, and which ones?", 1),
    Area("Features", "Features",
         "What must users be able to do (for example contact form, login, payments)?", 1),
    Area("Content", "Content",
         "Who will provide the text, images and logo, and by when?", 1),
    Area("Deadline", "Deadline",
         "What is the delivery date, and are there any milestones?", 2),
    Area("Budget", "Budget",
         "What is the budget or payment arrangement?", 2),
    Area("Definition of done", "Definition of done",
         "What must be true for you to accept the work as finished?", 2),
    Area("Responsibilities", "Hosting and approvals",
         "Who handles hosting, the domain and final approval?", 3),
    Area("Design", "Design and style",
         "Can you share examples of the style you like (links or screenshots)?", 3),
]
AREA_BY_CATEGORY = {a.category: a for a in AREAS}

# Areas that only make sense for web or app style work.
WEB_WORDS = (
    "website", "web site", "web app", "web application", "app", "landing page",
    "portfolio", "online store", "store", "blog", "dashboard", "portal",
    "platform", "software", "system", "ecommerce", "e-commerce", "site",
)


# --------------------------------------------------------------------------
# Vague wording: (regex, category, question template, rank)
# {term} in the question is replaced by the exact words found in the request.
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class VagueRule:
    pattern: str
    category: str
    question: str
    rank: int


VAGUE_RULES = [
    VagueRule(r"\bmodern\b|\blatest\b|\btrendy\b", "Design",
              "What does “{term}” mean for you? Please share 2–3 example sites or screenshots.", 3),
    VagueRule(r"\bprofessional\b|\bclean\b|\bnice\b|\bbeautiful\b|\battractive\b|\bstylish\b|"
              r"\bsleek\b|\belegant\b|\buser[- ]friendly\b|\bintuitive\b|\bcreative\b|\bunique\b|"
              r"\binnovative\b|\bminimal(?:ist)?\b|\bpremium\b|\bhigh[- ]quality\b|\bcool\b|"
              r"\bfancy\b|\beye[- ]catching\b|\bimpressive\b|\bawesome\b", "Design",
              "What does “{term}” look like to you? Can you share an example you like?", 3),
    VagueRule(r"\bASAP\b|\bas soon as possible\b|\bquickly\b|\bquick\b|\bsoon\b|\burgent(?:ly)?\b|"
              r"\bimmediately\b|\bright away\b|\bat the earliest\b|\bfast turnaround\b",
              "Deadline",
              "What exact date does “{term}” mean, and is there a hard deadline?", 2),
    VagueRule(r"\bcheap(?:ly)?\b|\baffordable\b|\blow[- ]budget\b|\btight budget\b|"
              r"\bbudget[- ]friendly\b|\breasonable (?:price|cost|rate)\b", "Budget",
              "What is the actual amount behind “{term}”?", 2),
    VagueRule(r"\bsimple\b|\bbasic\b|\bsmall\b|\beasy\b|\blightweight\b|\bstandard\b|\busual\b|"
              r"\bnormal\b|\bseveral\b|\ba few\b|\ba bit\b", "Scope",
              "What should “{term}” include, and what should be left out?", 1),
    VagueRule(r"\betc\.?(?=\W|$)|\band so on\b|\band more\b|\band everything\b", "Scope",
              "What else is included beyond the listed items (“{term}”)?", 1),
    VagueRule(r"\bsecure\b|\bscalable\b|\brobust\b|\boptimi[sz]ed\b|\bhigh[- ]performance\b|"
              r"\breliable\b", "Constraints",
              "What measurable target does “{term}” mean (for example users, load time)?", 3),
]
# “like Amazon” style references (capitalised name) are handled in analyzer.py.


# --------------------------------------------------------------------------
# Settings: environment variables first, then Streamlit secrets
# --------------------------------------------------------------------------
ENV_PATH = Path(__file__).resolve().with_name(".env")   # the .env file next to this file
_env_cache: dict = {"stamp": None, "values": {}}


def _read_env_file() -> dict:
    """Read KEY=VALUE lines from .env (comments and quotes are handled)."""
    try:
        stamp = (str(ENV_PATH), ENV_PATH.stat().st_mtime)
    except OSError:
        return {}
    if _env_cache["stamp"] == stamp:
        return _env_cache["values"]
    values = {}
    for line in ENV_PATH.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.replace("export ", "").strip()
        val = val.strip()
        if val[:1] in "\"'" and val[-1:] == val[:1] and len(val) >= 2:
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].strip()
        values[key] = val
    _env_cache.update(stamp=stamp, values=values)
    return values


def get_setting(name: str, default: Optional[str] = None) -> Optional[str]:
    """Look a setting up in: environment variable, .env file, Streamlit secrets."""
    value = os.environ.get(name)
    if value:
        return value
    value = _read_env_file().get(name)
    if value:
        return value
    try:                      # .streamlit/secrets.toml (used on Streamlit Cloud)
        import streamlit as st
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return default