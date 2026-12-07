"""Privacy gate. Runs locally before anything else.

- Employee IDs and card account numbers become deterministic HMAC tokens (joins still work).
- Traveler / guest / cardmember names are dropped. Where a feed has only a name
  (the regional agency's invoices), the name is resolved to an employee token locally
  against the HR directory, then dropped.
- Free text (expense comments) is scrubbed of names, emails, phone numbers and
  long digit runs before it can reach any model.
- `assert_no_pii` is called on every prompt before it is sent (or looked up in cache).
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import os
import re
import secrets
import unicodedata
from pathlib import Path

from . import refdata as R

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
LONG_DIGITS_RE = re.compile(r"\b\d{12,19}\b")
EMP_ID_RE = re.compile(r"\bE\d{6}\b")


class PIILeak(Exception):
    pass


def _key(run_dir: Path) -> bytes:
    env = os.environ.get("XRAY_HMAC_KEY")
    if env:
        return env.encode()
    kf = run_dir / ".hmac_key"
    if not kf.exists():
        kf.write_text(secrets.token_hex(32))
    return kf.read_text().strip().encode()


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower().strip()


class Gate:
    def __init__(self, run_dir: Path):
        self.key = _key(run_dir)
        self.directory = []          # tokenized directory (no names)
        self.name_index = {}         # folded name variants -> raw employee id (local only)
        self._names = set()          # raw names, for scrubbing/assertions
        self._last_names = set()
        self._first_names = set()
        self.home_country = {}       # raw employee id -> country (local only)
        self._pii_re = None

    def token(self, kind: str, raw: str) -> str:
        if not raw:
            return ""
        return kind + "_" + hmac.new(self.key, f"{kind}:{raw}".encode(), hashlib.sha256).hexdigest()[:12]

    # ---------- directory ----------
    def load_directory(self, path: Path):
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                first, last = r["FIRST_NAME"], r["LAST_NAME"]
                self._names.add(f"{first} {last}")
                self._last_names.add(last)
                self._first_names.add(first)
                self.home_country[r["EMPLOYEE_ID"]] = R.AIRPORTS.get(r["HOME_AIRPORT"], ("", ""))[1]
                nick = R.NICKNAMES.get(first)
                variants = {f"{first} {last}", f"{last} {first}", f"{last}/{first}", f"{last}, {first}"}
                if nick:
                    variants |= {f"{nick} {last}", f"{last} {nick}", f"{last}/{nick}"}
                for v in variants:
                    self.name_index.setdefault(fold(v), set()).add(r["EMPLOYEE_ID"])
                self.directory.append({
                    "emp": self.token("emp", r["EMPLOYEE_ID"]),
                    "region": r["REGION"], "home_airport": r["HOME_AIRPORT"],
                    "cost_center": r["COST_CENTER"], "lob": r["LINE_OF_BUSINESS"],
                })
        names = sorted(self._names | self._last_names, key=len, reverse=True)
        alt = "|".join(re.escape(n) for n in names if len(n) >= 3)
        self._pii_re = re.compile(rf"\b(?:{alt})\b", re.IGNORECASE)
        first_alt = "|".join(re.escape(n) for n in sorted(self._first_names, key=len, reverse=True) if len(n) >= 3)
        self._first_re = re.compile(rf"\b(?:{first_alt})\b")
        nick_alt = "|".join(re.escape(n) for n in set(R.NICKNAMES.values()) if len(n) >= 3)
        self._nick_re = re.compile(rf"\b(?:{nick_alt})\b")

    def resolve_name(self, name: str, home_country: str | None = None) -> tuple[str, str]:
        """Local name -> employee token. Returns (token, method).
        home_country narrows same-name collisions to employees based in the agency's country."""
        key = fold(re.sub(r"\s+(MR|MS|MX|MRS)$", "", name.strip(), flags=re.I))
        ids = self.name_index.get(key)
        if ids and len(ids) == 1:
            return self.token("emp", next(iter(ids))), "name"
        if ids and home_country:
            local = [i for i in ids if self.home_country.get(i) == home_country]
            if len(local) == 1:
                return self.token("emp", local[0]), "name+country"
        if ids:
            return "", "ambiguous_name"
        return "", "unresolved"

    # ---------- free text ----------
    def scrub(self, text: str) -> str:
        if not text:
            return ""
        t = EMAIL_RE.sub("[EMAIL]", text)
        t = PHONE_RE.sub("[PHONE]", t)
        t = LONG_DIGITS_RE.sub("[NUMBER]", t)
        t = EMP_ID_RE.sub("[EMPLOYEE_ID]", t)
        if self._pii_re is not None:
            t = self._pii_re.sub("[PERSON]", t)
            t = self._first_re.sub("[PERSON]", t)
            t = self._nick_re.sub("[PERSON]", t)
        t = re.sub(r"(\[PERSON\]\s*){2,}", "[PERSON] ", t)
        return t.strip()

    def assert_no_pii(self, text: str):
        problems = []
        if EMAIL_RE.search(text):
            problems.append("email")
        if LONG_DIGITS_RE.search(text):
            problems.append("card-like number")
        if EMP_ID_RE.search(text):
            problems.append("raw employee id")
        if self._pii_re is not None:
            m = self._pii_re.search(text)
            if m:
                problems.append(f"name '{m.group(0)}'")
        if problems:
            raise PIILeak("PII in prompt: " + ", ".join(problems))
