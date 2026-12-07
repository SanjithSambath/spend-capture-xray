"""Thin LLM client: strict JSON output, disk cache, spend cap, privacy assertion.

Every prompt goes through Gate.assert_no_pii before cache lookup or sending.
With no API key, cache misses return None and callers use their deterministic fallback.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path

from .config import LLM as CFG, ROOT

CACHE_FILE = ROOT / "cache" / "llm_cache.jsonl"


class BudgetExceeded(Exception):
    pass


def _api_key() -> str | None:
    for var in ("XRAY_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"):
        if os.environ.get(var):
            return os.environ[var]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith(("ANTHROPIC_API_KEY=", "XRAY_ANTHROPIC_API_KEY=")):
                return line.split("=", 1)[1].strip().strip('"')
    return None


class LLM:
    def __init__(self, gate, offline: bool = False):
        self.gate = gate
        self.lock = threading.Lock()
        self.cache = {}
        self.calls = 0
        self.cache_hits = 0
        self.fallbacks = 0
        self.spend = 0.0
        self.tokens_in = 0
        self.tokens_out = 0
        self.prompt_log: list[str] = []   # every prompt built (tests scan this)
        key = None if offline else _api_key()
        self.client = None
        if key:
            import anthropic
            # Explicit base_url: never inherit a proxy from the environment.
            base = os.environ.get("XRAY_ANTHROPIC_BASE_URL", "https://api.anthropic.com")
            self.client = anthropic.Anthropic(api_key=key, base_url=base, max_retries=3, timeout=120)
        CACHE_FILE.parent.mkdir(exist_ok=True)
        if CACHE_FILE.exists():
            for line in CACHE_FILE.read_text().splitlines():
                try:
                    row = json.loads(line)
                    self.cache[row["k"]] = row["v"]
                except Exception:
                    pass

    @property
    def mode(self) -> str:
        if self.client:
            return "live"
        return "cache-only" if self.cache else "off"

    def stats(self) -> dict:
        return {"mode": self.mode, "calls": self.calls, "cache_hits": self.cache_hits,
                "fallbacks": self.fallbacks, "spend_usd": round(self.spend, 4),
                "tokens_in": self.tokens_in, "tokens_out": self.tokens_out,
                "prompts_checked_for_pii": len(self.prompt_log)}

    def json(self, model: str, system: str, user: str, schema: dict, *, effort: str = "low",
             max_tokens: int = 8000):
        """Return parsed JSON matching schema, or None if unavailable (caller falls back)."""
        self.gate.assert_no_pii(system + "\n" + user)
        with self.lock:
            self.prompt_log.append(system + "\n" + user)
        k = hashlib.sha256(json.dumps([model, system, user, schema], sort_keys=True).encode()).hexdigest()
        with self.lock:
            if k in self.cache:
                self.cache_hits += 1
                return self.cache[k]
        if not self.client:
            with self.lock:
                self.fallbacks += 1
            return None
        with self.lock:
            if self.spend >= CFG["max_spend_usd"]:
                self.fallbacks += 1
                raise BudgetExceeded(f"LLM spend cap ${CFG['max_spend_usd']} reached")
        try:
            resp = self.client.messages.create(
                model=model, max_tokens=max_tokens, system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            )
        except Exception as ex:  # network / API errors: fall back, keep going
            with self.lock:
                self.fallbacks += 1
            print(f"[llm] {type(ex).__name__}: {str(ex)[:200]}")
            return None
        if resp.stop_reason not in ("end_turn", "stop_sequence"):
            with self.lock:
                self.fallbacks += 1
            return None
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        try:
            out = json.loads(text)
        except json.JSONDecodeError:
            with self.lock:
                self.fallbacks += 1
            return None
        pin, pout = CFG["price_per_mtok"].get(model, (3.0, 15.0))
        u = resp.usage
        cost = (u.input_tokens * pin + u.output_tokens * pout) / 1e6
        with self.lock:
            self.calls += 1
            self.spend += cost
            self.tokens_in += u.input_tokens
            self.tokens_out += u.output_tokens
            self.cache[k] = out
            with open(CACHE_FILE, "a") as f:
                f.write(json.dumps({"k": k, "v": out, "model": model, "t": time.time()}) + "\n")
        return out
