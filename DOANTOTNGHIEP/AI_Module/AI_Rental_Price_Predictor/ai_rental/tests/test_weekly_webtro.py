import importlib.util
import os
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


crawler = load_module("crawl_webtro", "crawlers/crawl_webtro.py")
retrain = load_module("retrain_weekly", "automation/retrain_weekly.py")


class WebtroCrawlerTest(unittest.TestCase):
    def test_maps_supported_listing_without_pii(self):
        record = crawler.to_raw_record({
            "id": 42,
            "title": "Phòng mới",
            "description": "Có điều hòa",
            "price": 3_500_000,
            "area": 25,
            "districtName": "Quận Cầu Giấy",
            "wardName": "Phường Dịch Vọng",
            "categoryCode": "BOARDING_HOUSE",
            "amenityNames": ["Wifi"],
            "parkingAvailable": True,
            "publishedAt": "2026-12-01T12:00:00Z",
            "ownerEmail": "must-not-leak@example.com",
        }, "2026-12-04T00:00:00+00:00")
        self.assertEqual("webtro://listing/42", record["source_url"])
        self.assertEqual("01/12/2026", record["posted_date"])
        self.assertEqual("Cầu Giấy", record["district"])
        self.assertIn("Wifi", record["description"])
        self.assertNotIn("ownerEmail", record)

    def test_skips_unsupported_category(self):
        self.assertIsNone(crawler.to_raw_record({
            "id": 1, "price": 1, "area": 1, "categoryCode": "HOMESTAY"
        }, "now"))


class QualityGateTest(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "RETRAIN_MIN_TEMPORAL_R2": "0.45",
            "RETRAIN_MAX_R2_DROP": "0.03",
            "RETRAIN_MAX_ERROR_INCREASE_RATIO": "1.05",
            "RETRAIN_MIN_SAMPLES": "500",
            "RETRAIN_MIN_SAMPLE_RATIO": "0.90",
        }, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_accepts_non_degraded_lightgbm(self):
        old = {"n_samples": 1000, "metrics_temporal": {"R2": .60, "MAE": .60, "RMSE": .83}}
        new = {"model_type": "LightGBM", "n_samples": 1100,
               "metrics_temporal": {"R2": .61, "MAE": .59, "RMSE": .82}}
        self.assertTrue(retrain.evaluate_quality(old, new)["accepted"])

    def test_rejects_degraded_candidate(self):
        old = {"n_samples": 1000, "metrics_temporal": {"R2": .60, "MAE": .60, "RMSE": .83}}
        new = {"model_type": "LightGBM", "n_samples": 800,
               "metrics_temporal": {"R2": .50, "MAE": .75, "RMSE": 1.0}}
        result = retrain.evaluate_quality(old, new)
        self.assertFalse(result["accepted"])
        self.assertGreaterEqual(len(result["reasons"]), 3)


if __name__ == "__main__":
    unittest.main()
