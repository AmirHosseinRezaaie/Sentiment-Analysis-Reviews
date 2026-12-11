import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.sentiment_analysis.scraping.manager import (
    UnsupportedWebsiteError,
    default_output_path,
    detect_website,
    normalize_product_url,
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

    def test_dispatches_url_to_matching_scraper(self):
        fake_frame = ["review"]
        fake_module = SimpleNamespace(scrape_reviews=lambda url, **kwargs: fake_frame)
        with patch("src.sentiment_analysis.scraping.manager.importlib.import_module", return_value=fake_module) as loader:
            from src.sentiment_analysis.scraping.manager import extract_reviews

            result = extract_reviews("https://taaghche.com/book/123")

        self.assertIs(result, fake_frame)
        loader.assert_called_once_with(".taaghche", package="src.sentiment_analysis.scraping")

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


if __name__ == "__main__":
    unittest.main()
