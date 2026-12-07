"""One-time: ask a small model for realistic, messy card descriptors per hotel brand and city.

Writes xray/merchant_variants.json, which the simulator samples from (and caches forever).
Prompts contain only brand and city names. Needs ANTHROPIC_API_KEY (or .env).

    uv run python scripts/gen_merchant_variants.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from xray import refdata as R  # noqa: E402
from xray.config import LLM as CFG  # noqa: E402
from xray.llm import LLM  # noqa: E402
from xray.simulate import VARIANTS_FILE  # noqa: E402


class NoGate:
    def assert_no_pii(self, text):
        pass


SYSTEM = ("You write realistic corporate-card merchant descriptors (the SE name a card network shows) "
          "for hotel charges. Real ones are uppercase, at most 25 characters, often truncated, sometimes "
          "with a store number, a city abbreviation, or a property nickname. Return 6 distinct variants.")
SCHEMA = {"type": "object", "properties": {"variants": {"type": "array", "items": {"type": "string"}}},
          "required": ["variants"], "additionalProperties": False}


def main():
    llm = LLM(NoGate())
    if llm.mode == "off" or llm.client is None:
        sys.exit("No API key found (ANTHROPIC_API_KEY or .env).")
    out = json.loads(VARIANTS_FILE.read_text()) if VARIANTS_FILE.exists() else {}
    cities = sorted({v[0] for v in R.AIRPORTS.values()})
    for code, (brand, *_rest) in R.CHAINS.items():
        for city in cities:
            key = f"hotel|{brand}|{city}"
            if key in out:
                continue
            res = llm.json(CFG["small_model"], SYSTEM, f"Brand: {brand}. City: {city}.", SCHEMA)
            if res:
                out[key] = [v.upper()[:25] for v in res["variants"] if v.strip()][:6]
    VARIANTS_FILE.write_text(json.dumps(out, indent=1, sort_keys=True))
    print(f"{len(out)} brand/city keys · spend ${llm.spend:.3f}")


if __name__ == "__main__":
    main()
