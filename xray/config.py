"""Client config, simulation size and the stated assumptions.

Everything here is synthetic. The leak mix is a design assumption, not a measured rate.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CLIENT = {
    "name": "AgentMail",
    "employees": 60000,
    "adoption": 0.70,          # share of bookings that go through the managed program
    "regions": ["NA", "EMEA", "APAC"],
    "synthetic": True,
}

SIM = {
    "seed": 7,
    "travelers": 4000,          # traveling employees simulated (sample of the 60,000)
    "start": "2025-12-01",
    "end": "2026-11-30",
    "trips_per_traveler": 4.2,  # mean trips per traveler per year
}

# Planted leak mix targets (assumptions; README says so).
LEAK_MIX = {
    "hotel_spend_leaked": (0.40, 0.50),
    "air_spend_leaked": (0.10, 0.15),
}

# Savings math (assumptions, labelled in the UI and README).
REALIZATION = {"low": 0.50, "base": 0.65, "high": 0.80}   # share of rate gap actually captured
COUNTERFACTUAL_BAND = {"low": 1.05, "base": 1.00, "high": 0.95}  # in-program price multipliers

LEAK_TYPES = {
    "L1": "Air booked direct with the airline",
    "L2": "Hotel booked on the brand's site",
    "L3": "Hotel booked through an OTA",
    "L4": "Program flight, hotel booked elsewhere",
    "L5": "Booked through a regional agency",
    "L9": "Program hotel without the negotiated rate",
}

ROOT_CAUSES = {
    "loyalty": "Loyalty status / member rate",
    "last_minute": "Last-minute booking",
    "price": "Found it cheaper outside",
    "content_gap": "No program content in that market",
    "attachment_gap": "Hotel not attached to the program flight",
    "regional_agency": "Country not on the global program",
    "rate_not_loaded": "Negotiated rate not loaded or not shown",
}

LLM = {
    "small_model": "claude-haiku-5-5",
    "explain_model": "claude-sonnet-5-5",
    "max_spend_usd": 20.0,
    "price_per_mtok": {  # input, output (USD per million tokens)
        "claude-haiku-5-5": (0.10, 0.50),
        "claude-sonnet-5-5": (2.00, 10.00),
    },
    "workers": 8,
}


def data_dir(run: str = "default") -> Path:
    return ROOT / "data" / run


VERSION_NOTES = {
    0: "First end-to-end version.",
    1: ("Regional-agency charges on the card feed are flagged as leaks even when the agency's invoice "
        "can't be tied to a traveler, and invoice traveler names that collide across the company are "
        "narrowed to employees based in the agency's country."),
    "miss": ("the regional agency's invoice names the traveler "
             "(often family name first, no staff number), the name matched several employees, so the "
             "invoice never joined a traveler and its card charge was treated as an agency fee."),
}

WEAK_SPOT_REASONS = {
    "L1": "direct tickets whose card line arrives without the airline addendum (no ticket number or route), so they look like airline fees",
    "L2": "hotel stays whose card line can't be placed in a city and dates",
    "L3": "OTA charges with no expense entry to give city and dates",
    "L4": "hotel charges that land outside the flight's trip window",
    "L5": "agency invoices that can't be tied to a traveler",
    "L9": "program stays booked without a rate code",
}
