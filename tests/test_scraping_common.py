import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

import pandas as pd

from src.sentiment_analysis.scraping.common import (
    atomic_write_csv,
    checkpoint_path,
    create_chrome_driver,
    validate_max_reviews,
    get_json,
)


class ScrapingCommonTests(unittest.TestCase):
    @patch("src.sentiment_analysis.scraping.common.time.sleep")
    def test_get_json_retries_server_errors_then_returns_json(self, _sleep):
        session = Mock()
        response = Mock()
        response.status_code = 200
        response.headers = {}
        response.json.return_value = {"ok": True}
        session.get.side_effect = [Mock(status_code=503, headers={}), response]
        self.assertEqual(get_json(session, "https://example.test/reviews", retries=1), {"ok": True})
        self.assertEqual(session.get.call_count, 2)

    @patch("selenium.webdriver.Chrome")
    def test_configured_chromedriver_path_is_used(self, chrome):
        from selenium.webdriver.chrome.service import Service

        driver = Mock()
        chrome.return_value = driver
        with patch.dict("os.environ", {"CHROMEDRIVER_PATH": "C:/drivers/chromedriver.exe"}):
            result = create_chrome_driver(headless=True, wait_seconds=5)

        self.assertIs(result, driver)
        service = chrome.call_args.kwargs["service"]
        self.assertIsInstance(service, Service)
        self.assertEqual(service.path, "C:/drivers/chromedriver.exe")
        driver.implicitly_wait.assert_called_once_with(0)
        driver.set_page_load_timeout.assert_called_once_with(30)

    def test_atomic_write_creates_parent_and_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "nested" / "reviews.csv"
            atomic_write_csv(pd.DataFrame([{"id": "1", "comment": "hello"}]), destination)
            frame = pd.read_csv(destination)
            self.assertEqual(frame.loc[0, "comment"], "hello")
            self.assertEqual(list(destination.parent.glob("*.tmp")), [])

    def test_checkpoint_uses_a_separate_partial_file(self):
        self.assertEqual(
            checkpoint_path(Path("reviews.csv")),
            Path("reviews.partial.csv"),
        )

    def test_max_reviews_must_be_positive(self):
        for value in (0, -1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_max_reviews(value)
        validate_max_reviews(None)
        validate_max_reviews(10)


if __name__ == "__main__":
    unittest.main()
