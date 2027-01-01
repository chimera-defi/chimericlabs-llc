#!/usr/bin/env python3
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("provider_model_toggle", HERE / "provider_model_toggle.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

PAGE = """<!doctype html><html><body>
<div id="provider-chips"><button data-provider-chip="claude">Claude</button></div>
<svg id="provider-chart"></svg>
<script>
const drawProviders=()=>{
 const original=true;
};
function drawOutcome(){
}
</script>
</body></html>"""


def fixture_data():
    return {
        "provider_rows": [["2026-12-14", 100, 0, 0, 400, 0, 0, 0, 0]],
        "models": {
            "claude": {
                "groups": ["opus", "zero"],
                "weekly": [{"week_start": "2026-12-14", "raw": [0.75, 0]}],
            }
        },
    }


OLD_SHARE_PAGE = (
    "<script>\n"
    + MODULE.SHARE_WRITE_OLD + "\n"
    "function chartState(){\n"
    + MODULE.SHARE_CHART_LANES
    + " return p;\n}\n"
    "function applyShared(hash){\n"
    + MODULE.SHARE_APPLY_LANES
    + "}\n"
    "</script>"
)


class ProviderModelToggleTest(unittest.TestCase):
    def test_share_filter_edits_reapplies_shared_link(self):
        page = MODULE.share_filter_edits(OLD_SHARE_PAGE)
        self.assertIn(MODULE.SHARE_WRITE_NEW, page)
        self.assertNotIn(MODULE.SHARE_WRITE_OLD, page)
        self.assertIn("p.set('p',providersOn", page)
        self.assertIn("const pAsked=p.has('p')", page)
        self.assertEqual(MODULE.share_filter_edits(page), page)

    def test_positive_models_and_weekly_shares(self):
        meta = MODULE.model_meta(
            fixture_data(),
            {"devin": {"SWE 1.6": 400}},
            {"devin": {"2026-12-14": {"SWE 1.6": 300, "": 100}}},
        )
        self.assertEqual(meta["claude"]["groups"], ["opus"])
        self.assertEqual(meta["claude"]["weekly"]["2026-12-14"], [0.75])
        self.assertEqual(meta["devin"]["groups"], ["SWE 1.6"])
        self.assertEqual(meta["devin"]["weekly"]["2026-12-14"], [0.75])
        self.assertNotIn("codex", meta)

    def test_inject_is_idempotent_and_keeps_one_chart(self):
        page, count = MODULE.inject(PAGE, fixture_data())
        self.assertEqual(count, 1)
        self.assertEqual(page.count('id="provider-chart"'), 1)
        self.assertEqual(page.count("data-provider-chip="), 1)
        self.assertEqual(page.count("data-model-chip="), 1)
        self.assertIn('data-model-chip="claude:opus"', page)
        self.assertNotIn("claude:zero", page)
        self.assertNotIn('data-section="provider-model"', page)
        self.assertEqual(page.count("const drawProviders=()=>{"), 1)
        self.assertEqual(page.count("const drawProviderTotals=()=>{"), 1)
        again, again_count = MODULE.inject(page, fixture_data())
        self.assertEqual(again_count, count)
        self.assertEqual(again, page)

    def test_refresh_without_model_data_restores_original_drawer(self):
        page, _ = MODULE.inject(PAGE, fixture_data())
        stripped, count = MODULE.inject(page, {"provider_rows": [], "models": {}})
        self.assertEqual(count, 0)
        self.assertNotIn("data-model-chip", stripped)
        self.assertNotIn("MODEL_SHARES", stripped)
        self.assertIn("const drawProviders=()=>{", stripped)
        self.assertNotIn("drawProviderTotals", stripped)

    def test_nonfinite_tokens_are_ignored(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as handle:
            handle.write("week,lane,model,tokens\n2026-12-14,devin,SWE 1.6,inf\n")
            csv_path = handle.name
        try:
            self.assertEqual(MODULE.read_delegate(csv_path), ({}, {}))
        finally:
            os.unlink(csv_path)
        data = fixture_data()
        data["provider_rows"][0][4] = "inf"
        meta = MODULE.model_meta(
            data,
            {"devin": {"SWE 1.6": float("inf")}},
            {"devin": {"2026-12-14": {"SWE 1.6": float("inf")}}},
        )
        self.assertNotIn("devin", meta)

    def test_oversized_integer_tokens_are_ignored(self):
        self.assertIsNone(MODULE._finite(10**400))
        data = fixture_data()
        data["provider_rows"][0][1] = 10**400
        data["models"]["claude"]["weekly"][0]["raw"] = [10**400, 0]
        meta = MODULE.model_meta(data, {"devin": {"SWE 1.6": 10**400}}, {"devin": {"2026-12-14": {"SWE 1.6": 10**400}}})
        self.assertEqual(meta, {})

    def test_delegate_total_fallback_leaves_unknown_share_unallocated(self):
        data = fixture_data()
        data["models"] = {}
        meta = MODULE.model_meta(data, {"devin": {"SWE 1.6": 300}}, {})
        self.assertEqual(meta["devin"]["groups"], ["SWE 1.6"])
        self.assertEqual(meta["devin"]["shares"], [0.75])

    def test_malformed_model_containers_fall_back_to_delegate(self):
        data = fixture_data()
        data["models"] = ["not", "a", "mapping"]
        meta = MODULE.model_meta(data, {"devin": {"SWE 1.6": 300}}, {})
        self.assertEqual(meta["devin"]["shares"], [0.75])
        self.assertNotIn("claude", meta)
        data["models"] = {"claude": ["not", "a", "series"]}
        meta = MODULE.model_meta(data, {"devin": {"SWE 1.6": 300}}, {})
        self.assertEqual(meta["devin"]["shares"], [0.75])
        self.assertNotIn("claude", meta)
        self.assertEqual(MODULE.model_meta(["not", "a", "mapping"]), {})

    def test_non_list_model_groups_fall_back_to_delegate(self):
        data = fixture_data()
        data["models"] = {"claude": {"groups": 5, "weekly": []}}
        meta = MODULE.model_meta(data, {"devin": {"SWE 1.6": 300}}, {})
        self.assertEqual(meta["devin"]["shares"], [0.75])
        self.assertNotIn("claude", meta)


if __name__ == "__main__":
    unittest.main()
