import unittest
import csv
import tempfile
import json
import io
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, patch
from pathlib import Path

from src.sentiment_analysis.scraping.manager import (
    UnsupportedWebsiteError,
    default_output_path,
    detect_website,
    normalize_product_url,
    classify_input_csv,
    format_classification_report,
    read_input_csv,
    run_batch,
)


class DetectWebsiteTests(unittest.TestCase):
    def test_supported_domains_and_subdomains(self):
        cases = {
            "https://basalam.com/shop/product/123": "basalam",
            "www.basalam.com/shop/product/123": "basalam",
            "https://taaghche.com/book/123/title": "taaghche",
            "https://www.trustpilot.com/review/example.com": "trustpilot",
            "https://uk.trustpilot.com/review/example.com": "trustpilot",
            "https://www.digikala.com/product/dkp-21660239/galaxy-a57": "digikala",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(detect_website(url), expected)

    def test_rejects_lookalike_domains(self):
        for url in ("https://basalam.com.example.org/item", "https://nottrustpilot.com/review/x"):
            with self.subTest(url=url):
                with self.assertRaises(UnsupportedWebsiteError):
                    detect_website(url)

    def test_rejects_invalid_or_empty_urls(self):
        for url in ("", "   ", "ftp://basalam.com/item", "https:///missing-host"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    detect_website(url)

    def test_normalizes_product_urls_and_removes_fragments(self):
        self.assertEqual(
            normalize_product_url("www.basalam.com/product/123#reviews"),
            "https://www.basalam.com/product/123",
        )
        self.assertEqual(
            normalize_product_url("https://taaghche.com/book/123?ref=share#comments"),
            "https://taaghche.com/book/123?ref=share",
        )
        self.assertEqual(
            normalize_product_url("https://www.digikala.com/product/dkp-21660239/galaxy-a57#reviews"),
            "https://www.digikala.com/product/dkp-21660239/galaxy-a57",
        )

    def test_digikala_requires_a_product_identifier(self):
        with self.assertRaisesRegex(ValueError, "شناسه dkp"):
            normalize_product_url("https://www.digikala.com/category/mobile/")

    def test_trustpilot_requires_a_company_review_page(self):
        with self.assertRaisesRegex(ValueError, "الگوی /review/"):
            normalize_product_url("https://trustpilot.com/")
        self.assertEqual(
            normalize_product_url("https://www.trustpilot.com/review/example.com"),
            "https://www.trustpilot.com/review/example.com",
        )

    def test_default_output_is_stable_and_unique_per_url(self):
        first = default_output_path("https://basalam.com/product/123")
        same = default_output_path("https://basalam.com/product/123")
        other = default_output_path("https://basalam.com/product/456")
        self.assertEqual(first, same)
        self.assertNotEqual(first, other)
        self.assertIn("data/basalam/products", first.as_posix())

    def test_invalid_review_limit_is_rejected_before_loading_a_scraper(self):
        from src.sentiment_analysis.scraping.manager import extract_reviews

        with patch("src.sentiment_analysis.scraping.manager.importlib.import_module") as loader:
            with self.assertRaisesRegex(ValueError, "بزرگ‌تر از صفر"):
                extract_reviews("https://basalam.com/product/123", max_reviews=0)
        loader.assert_not_called()

    def test_dispatches_each_supported_website_to_its_own_scraper(self):
        from src.sentiment_analysis.scraping.manager import extract_reviews

        cases = (
            ("https://basalam.com/product/1", ".basalam"),
            ("https://taaghche.com/book/123", ".taaghche"),
            ("https://www.trustpilot.com/review/example.com", ".trustpilot"),
            ("https://www.digikala.com/product/dkp-123/", ".digikala"),
        )
        for url, expected_module in cases:
            fake_frame = [url]
            scraper = Mock(return_value=fake_frame)
            fake_module = SimpleNamespace(scrape_reviews=scraper)
            with self.subTest(url=url), patch(
                "src.sentiment_analysis.scraping.manager.importlib.import_module",
                return_value=fake_module,
            ) as loader:
                result = extract_reviews(url, headless=True, max_reviews=25)

            self.assertIs(result, fake_frame)
            loader.assert_called_once_with(expected_module, package="src.sentiment_analysis.scraping")
            scraper.assert_called_once()
            self.assertEqual(scraper.call_args.args[0], url.rstrip("/"))
            self.assertTrue(scraper.call_args.kwargs["headless"])
            self.assertEqual(scraper.call_args.kwargs["max_reviews"], 25)

    def test_passes_rating_safety_options_only_to_trustpilot(self):
        fake_frame = ["review"]
        scraper = Mock(return_value=fake_frame)
        fake_module = SimpleNamespace(scrape_reviews=scraper)
        with patch("src.sentiment_analysis.scraping.manager.importlib.import_module", return_value=fake_module):
            from src.sentiment_analysis.scraping.manager import extract_reviews

            result = extract_reviews(
                "https://www.trustpilot.com/review/example.com",
                minimum_rating_coverage=0.9,
                max_reviews=1200,
            )

        self.assertIs(result, fake_frame)
        scraper.assert_called_once_with(
            "https://www.trustpilot.com/review/example.com",
            output_path=default_output_path("https://www.trustpilot.com/review/example.com", "trustpilot"),
            headless=False,
            minimum_rating_coverage=0.9,
            max_reviews=1200,
        )

    def test_passes_shared_options_to_basalam_and_taaghche(self):
        from src.sentiment_analysis.scraping.manager import extract_reviews

        for url, expected_module in (
            ("https://basalam.com/product/1", ".basalam"),
            ("https://taaghche.com/book/1", ".taaghche"),
            ("https://www.digikala.com/product/dkp-123/", ".digikala"),
        ):
            scraper = Mock(return_value=["review"])
            fake_module = SimpleNamespace(scrape_reviews=scraper)
            with self.subTest(url=url), patch(
                "src.sentiment_analysis.scraping.manager.importlib.import_module",
                return_value=fake_module,
            ) as loader:
                extract_reviews(url, output_path="reviews.csv", headless=True, max_reviews=50)
            loader.assert_called_once_with(expected_module, package="src.sentiment_analysis.scraping")
            scraper.assert_called_once_with(
                url.rstrip("/"),
                output_path="reviews.csv",
                headless=True,
                max_reviews=50,
            )


class BatchManagerTests(unittest.TestCase):
    def test_reads_utf8_bom_csv_and_requires_url_column(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "input.csv"
            path.write_text("\ufeffurl\nhttps://basalam.com/product/1\n", encoding="utf-8")
            self.assertEqual(read_input_csv(path), ["https://basalam.com/product/1"])
            path.write_text("link\nhttps://basalam.com/product/1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "column named 'url'"):
                read_input_csv(path)
            path.write_text("url,website\nhttps://basalam.com/product/1,basalam\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exactly one column"):
                read_input_csv(path)

    def test_classifies_mixed_site_urls_without_a_website_column(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "links.csv"
            path.write_text(
                "url\n"
                "https://basalam.com/product/1\n"
                "https://taaghche.com/book/123/title\n"
                "https://www.trustpilot.com/review/example.com\n"
                "https://www.digikala.com/product/dkp-123/\n",
                encoding="utf-8",
            )

            links = classify_input_csv(path)

        self.assertEqual(
            [link.website for link in links],
            ["basalam", "taaghche", "trustpilot", "digikala"],
        )
        self.assertTrue(all(link.error is None for link in links))
        report = format_classification_report(links)
        self.assertIn("BASALAM", report)
        self.assertIn("TAAGHCHE", report)
        self.assertIn("TRUSTPILOT", report)
        self.assertIn("DIGIKALA", report)
        self.assertIn("valid=4 | invalid=0", report)

    def test_classification_reports_unsupported_sites_and_invalid_content_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "links.csv"
            path.write_text(
                "url\nhttps://unknown.example/product/1\nhttps://www.digikala.com/category/mobile/\n",
                encoding="utf-8",
            )

            links = classify_input_csv(path)

        self.assertIsNone(links[0].website)
        self.assertIsNotNone(links[0].error)
        self.assertEqual(links[1].website, "digikala")
        self.assertIsNone(links[1].normalized_url)
        self.assertIsNotNone(links[1].error)
        report = format_classification_report(links)
        self.assertIn("INVALID (unsupported)", report)
        self.assertIn("INVALID (digikala)", report)

    def test_cli_classify_only_does_not_start_batch_scraping(self):
        from app.main import main

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "links.csv"
            path.write_text("url\nhttps://basalam.com/product/1\n", encoding="utf-8")
            arguments = [
                "sentiment-project", "scrape-url", "--input-csv", str(path), "--classify-only"
            ]
            output = io.StringIO()
            with patch("sys.argv", arguments), patch(
                "src.sentiment_analysis.scraping.manager.run_batch"
            ) as run_batch, redirect_stdout(output):
                exit_code = main()

        self.assertEqual(exit_code, 0)
        self.assertIn("BASALAM", output.getvalue())
        run_batch.assert_not_called()

    def test_batch_dispatches_and_resumes_completed_urls(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_path = root / "links.csv"
            input_path.write_text(
                "url\nhttps://basalam.com/product/1\nhttps://www.digikala.com/product/dkp-123/\n",
                encoding="utf-8",
            )

            def scrape(url, *, output_path, **kwargs):
                import pandas as pd

                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                frame = pd.DataFrame([
                    {"id": "fa-1", "comment": "کیفیت عالی"},
                    {"id": "en-1", "comment": "Great quality"},
                ])
                frame.to_csv(output_path, index=False, encoding="utf-8-sig")
                return frame

            with patch("src.sentiment_analysis.scraping.manager.extract_reviews", side_effect=scrape) as mocked:
                result = run_batch(input_path, output_dir=root / "output", delay_seconds=0)
                self.assertEqual(result, {
                    "total": 2, "success": 2, "failed": 0, "skipped": 0,
                    "reviews": 4, "reviews_fa": 2, "reviews_en": 2,
                })
                self.assertEqual(mocked.call_count, 2)

            with patch("src.sentiment_analysis.scraping.manager.extract_reviews") as mocked:
                result = run_batch(input_path, output_dir=root / "output", delay_seconds=0)
                self.assertEqual(result["success"], 0)
                self.assertEqual(result["skipped"], 2)
                mocked.assert_not_called()

            state_path = root / "output" / "batch_state.json"
            payload = json.loads(state_path.read_text(encoding="utf-8"))
            rows = payload["items"]
            self.assertEqual([row["status"] for row in rows], ["success", "success"])
            self.assertEqual(payload["counts"]["success"], 2)
            with (root / "output" / "reviews_fa.csv").open(encoding="utf-8-sig", newline="") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 2)
            with (root / "output" / "reviews_en.csv").open(encoding="utf-8-sig", newline="") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 2)

    def test_language_detection_uses_review_text_and_ignores_metadata(self):
        from src.sentiment_analysis.scraping.manager import _review_language

        self.assertEqual(_review_language({"name": "John", "comment": "کیفیت خیلی خوب"}), "fa")
        self.assertEqual(_review_language({"name": "علی", "comment": "Excellent product"}), "en")
        self.assertIsNone(_review_language({"name": "John", "comment": "12345"}))

    def test_json_state_is_loaded_and_saved_atomically(self):
        from src.sentiment_analysis.scraping.manager import _atomic_write_state, _load_state

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "state.json"
            rows = [{"url": "https://basalam.com/product/1", "status": "success"}]
            _atomic_write_state(path, rows)
            loaded = _load_state(path)

        self.assertEqual(loaded[rows[0]["url"]]["status"], "success")

    def test_default_state_migrates_legacy_csv_checkpoint(self):
        from src.sentiment_analysis.scraping.manager import _load_state

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_path = root / "links.csv"
            input_path.write_text("url\nhttps://basalam.com/product/1\n", encoding="utf-8")
            output_path = root / "output" / "basalam.csv"
            output_path.parent.mkdir(parents=True)
            output_path.write_text("id,comment\n1,ok\n", encoding="utf-8")
            legacy_path = root / "output" / "batch_state.csv"
            with legacy_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["url", "website", "status", "output_path", "reviews_count"])
                writer.writeheader()
                writer.writerow({
                    "url": "https://basalam.com/product/1", "website": "basalam",
                    "status": "success", "output_path": str(output_path), "reviews_count": "1",
                })

            with patch("src.sentiment_analysis.scraping.manager.extract_reviews") as scraper:
                result = run_batch(input_path, output_dir=root / "output", delay_seconds=0)
                scraper.assert_not_called()

            self.assertEqual(result["skipped"], 1)
            self.assertTrue((root / "output" / "batch_state.json").is_file())
            self.assertEqual(_load_state(root / "output" / "batch_state.json")["https://basalam.com/product/1"]["status"], "success")

    def test_one_invalid_url_does_not_stop_following_urls(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_path = root / "links.csv"
            input_path.write_text(
                "url\nhttps://not-supported.example/item\nhttps://basalam.com/product/1\n",
                encoding="utf-8",
            )

            def scrape(url, *, output_path, **kwargs):
                import pandas as pd

                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                frame = pd.DataFrame([{"id": "1", "comment": "نظر فارسی"}])
                frame.to_csv(output_path, index=False, encoding="utf-8-sig")
                return frame

            with patch("src.sentiment_analysis.scraping.manager.extract_reviews", side_effect=scrape) as mocked:
                result = run_batch(input_path, output_dir=root / "output", delay_seconds=0)
            self.assertEqual(result["failed"], 1)
            self.assertEqual(result["success"], 1)
            mocked.assert_called_once()


if __name__ == "__main__":
    unittest.main()
