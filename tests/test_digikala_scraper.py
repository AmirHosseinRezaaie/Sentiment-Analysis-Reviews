import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch, Mock

from src.sentiment_analysis.scraping.digikala import (
    _number,
    _expected_review_count,
    _stable_id,
    parse_review_html,
    parse_review_payload,
    product_id_from_url,
    scrape_reviews,
)


class DigikalaScraperTests(unittest.TestCase):
    @patch("src.sentiment_analysis.scraping.common.get_json")
    @patch("src.sentiment_analysis.scraping.common.create_http_session")
    def test_scraper_walks_api_pager_until_reported_last_page(self, create_session, get_json):
        create_session.return_value = Mock()
        get_json.side_effect = [
            {"data": {"comments": [{"id": 1, "body": "first", "rate": 5}], "pager": {"current_page": 1, "total_pages": 2}}},
            {"data": {"comments": [{"id": 2, "body": "second", "rate": 4}], "pager": {"current_page": 2, "total_pages": 2}}},
        ]
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "reviews.csv"
            frame = scrape_reviews("https://digikala.com/product/dkp-123/", output_path=destination)
            self.assertEqual(len(frame), 2)
            self.assertTrue(destination.exists())
        self.assertEqual(get_json.call_args_list[1].kwargs["params"]["page"], 2)

    def test_public_comments_payload_preserves_metadata_and_unknown_rating(self):
        reviews = parse_review_payload({"data": {"comments": [{
            "id": 77, "body": "متن نظر", "created_at": "1405/09/20", "rate": 0,
            "user_name": "خریدار", "is_buyer": True,
            "reactions": {"likes": 4, "dislikes": 1},
            "purchased_item": {"seller": {"title": "فروشنده"}, "color": {"title": "آبی"}},
        }]}}, product_id="123", source_url="https://digikala.com/product/dkp-123/")
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["id"], "77")
        self.assertIsNone(reviews[0]["stars"])
        self.assertEqual(reviews[0]["seller"], "فروشنده")
        self.assertEqual(reviews[0]["likes"], 4)

    def test_public_comments_payload_accepts_string_user_and_pro_con_values(self):
        reviews = parse_review_payload({"data": {"comments": [{
            "id": 78, "body": "متن", "user": "anonymous", "advantages": ["باتری خوب"],
            "disadvantages": [{"title": "قیمت بالا"}],
        }]}}, product_id="123")
        self.assertEqual(reviews[0]["name"], "")
        self.assertEqual(reviews[0]["pros"], "باتری خوب")
        self.assertEqual(reviews[0]["cons"], "قیمت بالا")

    def test_extracts_product_id_from_canonical_url(self):
        self.assertEqual(
            product_id_from_url("https://www.digikala.com/product/dkp-21660239/galaxy-a57/"),
            "21660239",
        )

    def test_rejects_non_product_url(self):
        with self.assertRaises(ValueError):
            product_id_from_url("https://www.digikala.com/category/mobile/")

    def test_persian_numbers_are_parsed(self):
        self.assertEqual(_number("۴۴"), 44)
        self.assertEqual(_number("1٬234"), 1234)
        self.assertIsNone(_number("نامشخص"))

    def test_review_identity_is_stable_and_product_scoped(self):
        first = _stable_id("123", "buyer", "۱۴۰۵/۰۹/۰۱", 5, "نظر نمونه")
        self.assertEqual(first, _stable_id("123", "buyer", "۱۴۰۵/۰۹/۰۱", 5, "نظر نمونه"))
        self.assertNotEqual(first, _stable_id("456", "buyer", "۱۴۰۵/۰۹/۰۱", 5, "نظر نمونه"))

    def test_parser_extracts_full_review_and_metadata(self):
        html = """
        <div class="flex items-start w-full mt-1">
          <div class="flex flex-col gap-2 grow">
            <div class="flex justify-between">
              <p class="text-body1-strong-compact text-neutral-650">buyer one</p>
              <div class="text-caption whitespace-nowrap">۱۴۰۵/۰۹/۰۱</div>
              <div class="Badge"><p>خریدار</p></div>
            </div>
            <div class="flex gap-1 flex-col">
              <div class="inline-flex flex-nowrap relative">
                <div class="absolute inset-0" aria-label="۴ از ۵ ستاره" style="width: 80%;">
                  <div aria-hidden="true"></div><div aria-hidden="true"></div>
                  <div aria-hidden="true"></div><div aria-hidden="true"></div>
                  <div aria-hidden="true"></div>
                </div>
              </div>
              <p class="text-body-1 text-neutral-900 mb-1 break-words">متن کامل دیدگاه با جزئیات</p>
            </div>
            <button aria-label="مفید بود">۱۲</button>
            <button aria-label="مفید نبود">۲</button>
          </div>
        </div>
        """
        reviews = parse_review_html(html, product_id="21660239")
        self.assertEqual(len(reviews), 1)
        review = reviews[0]
        self.assertEqual(review["stars"], 4)
        self.assertEqual(review["comment"], "متن کامل دیدگاه با جزئیات")
        self.assertEqual(review["name"], "buyer one")
        self.assertEqual(review["likes"], 12)
        self.assertEqual(review["dislikes"], 2)
        self.assertTrue(review["is_verified_buyer"])

    def test_missing_rating_is_not_fabricated(self):
        html = """
        <div class="flex items-start w-full mt-1">
          <p class="text-body1-strong-compact">anonymous</p>
          <p class="text-body-1">متن بدون امتیاز</p>
        </div>
        """
        review = parse_review_html(html, product_id="1")[0]
        self.assertIsNone(review["stars"])

    def test_decorative_star_fill_width_is_not_mistaken_for_rating(self):
        html = """
        <div class="flex items-start w-full mt-1">
          <p class="text-body1-strong-compact">buyer</p>
          <div class="absolute inset-0" style="width: 100%;"></div>
          <p class="text-body-1">review text</p>
        </div>
        """
        review = parse_review_html(html, product_id="1")[0]
        self.assertIsNone(review["stars"])

    def test_reads_expected_review_count_from_product_review_summary(self):
        class FakeDriver:
            def execute_script(self, script):
                return "۳۶۹"

        self.assertEqual(_expected_review_count(FakeDriver()), 369)


if __name__ == "__main__":
    unittest.main()
