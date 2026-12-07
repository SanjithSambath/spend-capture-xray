"""Privacy gate tests: no raw personal or payment data may reach a model prompt."""
import csv
import re
import unittest

from xray import pipeline, simulate
from xray.config import data_dir
from xray.llm import LLM
from xray.privacy import Gate, PIILeak

RUN = "test_privacy"


class RecordingLLM(LLM):
    """Offline LLM that keeps every prompt the pipeline builds."""
    def __init__(self, gate, offline=True):
        super().__init__(gate, offline=True)
        self.cache = {}  # force every call to build and log a prompt


class PrivacyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        simulate.main(["--travelers", "300", "--seed", "11", "--run", RUN])
        cls.result = pipeline.run(RUN, 1, offline=True, workers=2, shards=4, llm_cls=RecordingLLM)
        cls.prompts = cls.result["_llm"].prompt_log
        with open(data_dir(RUN) / "raw" / "hr_directory.csv", encoding="utf-8") as f:
            cls.people = list(csv.DictReader(f))

    def test_prompts_were_built(self):
        self.assertGreater(len(self.prompts), 5)

    def test_no_raw_pii_in_any_prompt(self):
        blob = "\n".join(self.prompts)
        for p in self.people:
            self.assertNotIn(p["EMAIL"], blob)
            self.assertNotIn(p["CARD_ACCOUNT_NO"], blob)
            self.assertNotIn(p["EMPLOYEE_ID"], blob)
            self.assertIsNone(re.search(rf"\b{re.escape(p['FIRST_NAME'])} {re.escape(p['LAST_NAME'])}\b", blob, re.I),
                              f"full name {p['FIRST_NAME']} {p['LAST_NAME']} in a prompt")
            self.assertIsNone(re.search(rf"\b{re.escape(p['LAST_NAME'])}\b", blob, re.I),
                              f"last name {p['LAST_NAME']} in a prompt")
        self.assertIsNone(re.search(r"\b\d{12,19}\b", blob), "card-like number in a prompt")
        self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", blob), "email in a prompt")

    def test_scrub_and_assert(self):
        g = Gate(data_dir(RUN))
        g.load_directory(data_dir(RUN) / "raw" / "hr_directory.csv")
        p = self.people[0]
        text = f"approved by {p['FIRST_NAME']} {p['LAST_NAME']}; cc {p['EMAIL']} ph +1 415 555 0101 card {p['CARD_ACCOUNT_NO']}"
        s = g.scrub(text)
        for bad in (p["FIRST_NAME"], p["LAST_NAME"], p["EMAIL"], p["CARD_ACCOUNT_NO"], "555"):
            self.assertNotIn(bad, s)
        g.assert_no_pii(s)  # scrubbed text passes
        with self.assertRaises(PIILeak):
            g.assert_no_pii(text)


if __name__ == "__main__":
    unittest.main()
