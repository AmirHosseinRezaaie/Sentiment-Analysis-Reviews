import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch, Mock

from src.sentiment_analysis.scraping.basalam import (
    _normalize, _review_id, parse_review_cards, parse_review_payload, product_id_from_url,
    scrape_reviews,
)


class FakeElement:
    def __init__(self, text="", elements=None):
        self.text = text
        self.elements = elements or {}

    def find_elements(self, by, selector):
        return self.elements.get(selector, [])


class FakeSection(FakeElement):
    pass


class FakeDriver:
    def execute_script(self, script, section):
        return [{"name": "reviewer", "date": "1404/01/01", "comment": "good product", "stars": 5}]


class BasalamReviewIdentityTests(unittest.TestCase):
    @patch("src.sentiment_analysis.scraping.common.get_json")
    @patch("src.sentiment_analysis.scraping.common.create_http_session")
    def test_scraper_walks_public_offset_pages_and_saves_final_csv(self, create_session, get_json):
        create_session.return_value = Mock()
        get_json.side_effect = [
            {"has_next": True, "reviews": [{"id": 1, "star": 5, "description": "first", "user": {"name": "A"}}]},
            {"has_next": False, "reviews": [{"id": 2, "star": 4, "description": "second", "user": {"name": "B"}}]},
        ]
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "reviews.csv"
            frame = scrape_reviews("https://basalam.com/shop/product/123", output_path=destination, page_size=1)
            self.assertEqual(len(frame), 2)
            self.assertTrue(destination.exists())
            self.assertFalse(destination.with_name("reviews.partial.csv").exists())
        self.assertEqual(get_json.call_args_list[1].kwargs["params"]["offset"], 1)

    def test_extracts_product_id_from_supported_url_shapes(self):
        self.assertEqual(product_id_from_url("https://basalam.com/shop/product/12345"), "12345")
        self.assertEqual(product_id_from_url("https://basalam.com/p/12345"), "12345")

    def test_public_api_payload_is_normalized_without_treating_replies_as_reviews(self):
        reviews = parse_review_payload({"reviews": [{
            "id": 12, "star": 5, "description": "نظر خوب", "createdAt": "2026-12-10",
            "user": {"id": 7, "name": "کاربر"}, "likeCount": 3,
            "answers": [{"description": "پاسخ فروشنده"}],
        }]}, product_id="123")
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["stars"], 5)
        self.assertEqual(reviews[0]["seller_reply"], "پاسخ فروشنده")
        self.assertEqual(reviews[0]["likes"], 3)

    def test_review_id_is_stable_across_processes(self):
        first = _review_id("کاربر", "۱۴۰۴/۰۱/۰۱", 5, "نظر نمونه")
        second = _review_id("کاربر", "۱۴۰۴/۰۱/۰۱", 5, "نظر نمونه")
        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)

    def test_review_id_changes_when_review_content_changes(self):
        first = _review_id("کاربر", "۱۴۰۴/۰۱/۰۱", 5, "نظر نمونه")
        second = _review_id("کاربر", "۱۴۰۴/۰۱/۰۱", 4, "نظر نمونه")
        self.assertNotEqual(first, second)

    def test_review_id_normalizes_whitespace(self):
        self.assertEqual(
            _review_id(" user ", " date ", 5, "a  review"),
            _review_id("user", "date", 5, "a review"),
        )

    def test_normalize_collapses_multiline_text(self):
        self.assertEqual(_normalize(" first\n  second "), "first second")

    def test_fast_dom_parser_extracts_all_fields_in_one_script_call(self):
        reviews = parse_review_cards(FakeSection(), FakeDriver())
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["امتیاز"], 5)
        self.assertEqual(reviews[0]["متن نظر"], "good product")

    def test_review_card_fields_are_extracted(self):
        card = FakeElement(elements={
            ".Rqze5j": [FakeElement("reviewer")],
            "time": [FakeElement("1404/01/01")],
            ".nkJy9o": [FakeElement("good product")],
            ".bs-rating__star--active": [FakeElement() for _ in range(5)],
        })
        section = FakeSection(elements={
            'div[data-testid*="review"]': [card],
        })
        reviews = parse_review_cards(section)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["نام کاربر"], "reviewer")
        self.assertEqual(reviews[0]["امتیاز"], 5)
        self.assertEqual(reviews[0]["متن نظر"], "good product")


if __name__ == "__main__":
    unittest.main()
