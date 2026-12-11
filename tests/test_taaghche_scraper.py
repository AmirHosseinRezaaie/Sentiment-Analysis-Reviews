import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch, Mock

from src.sentiment_analysis.scraping.taaghche import (
    _stable_id, _visible_reviews, book_id_from_url, parse_review_html, parse_review_payload,
    scrape_reviews,
)


class TaaghcheReviewIdentityTests(unittest.TestCase):
    @patch("src.sentiment_analysis.scraping.common.get_json")
    @patch("src.sentiment_analysis.scraping.common.create_http_session")
    def test_scraper_uses_start_and_size_to_collect_all_reviews(self, create_session, get_json):
        create_session.return_value = Mock()
        get_json.side_effect = [
            {"total": 2, "commentsList": [{"id": 1, "bookId": 123, "nickname": "A", "rate": 5, "comment": "first"}]},
            {"total": 2, "commentsList": [{"id": 2, "bookId": 123, "nickname": "B", "rate": 4, "comment": "second"}]},
        ]
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "reviews.csv"
            frame = scrape_reviews("https://taaghche.com/book/123/title", output_path=destination, page_size=1)
            self.assertEqual(len(frame), 2)
            self.assertTrue(destination.exists())
        self.assertEqual(get_json.call_args_list[1].kwargs["params"]["start"], 1)

    def test_extracts_book_id_from_book_and_audiobook_urls(self):
        self.assertEqual(book_id_from_url("https://taaghche.com/book/123/title"), "123")
        self.assertEqual(book_id_from_url("https://taaghche.com/audiobook/456"), "456")

    def test_public_comments_payload_is_normalized(self):
        reviews = parse_review_payload({"commentsList": [{
            "id": 123, "bookId": 42, "nickname": "reader", "creationDate": "1405/01/01",
            "rate": 4.0, "comment": "great book", "likeCount": 2, "dislikeCount": 1,
            "repliesCount": 1, "latestReplies": [{"comment": "thanks"}],
        }]}, source_url="https://taaghche.com/book/42")
        self.assertEqual(reviews[0]["id"], "123")
        self.assertEqual(reviews[0]["stars"], 4)
        self.assertEqual(reviews[0]["replies"], "thanks")

    def test_identity_is_deterministic(self):
        self.assertEqual(
            _stable_id("reader", "1404/01/01", 4, "great book"),
            _stable_id("reader", "1404/01/01", 4, "great book"),
        )

    def test_identity_distinguishes_content(self):
        self.assertNotEqual(
            _stable_id("reader", "1404/01/01", 4, "great book"),
            _stable_id("reader", "1404/01/01", 3, "great book"),
        )

    def test_identity_normalizes_whitespace(self):
        self.assertEqual(
            _stable_id(" reader ", " date ", 4, "great  book"),
            _stable_id("reader", "date", 4, "great book"),
        )

    def test_parser_extracts_main_reviews_and_ignores_replies(self):
        html = '''
        <div class="bookComments_comment___TU8v">
          <div class="bookComments_info__x"><div><div>reader one</div></div>
            <div><div class="name">reader one</div><div><span class="icon-star-2"></span><span class="icon-star-2"></span></div></div>
          </div>
          <time>1404/01/01</time>
          <div class="bookComments_content___9Xbz">main review</div>
        </div>
        <div class="bookComments_replies__dXS_n">
          <div class="bookComments_comment___TU8v"><div class="bookComments_content___9Xbz">reply</div></div>
        </div>
        '''
        reviews = parse_review_html(html)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["comment"], "main review")
        self.assertEqual(reviews[0]["stars"], 2)

    def test_parser_reads_persian_rating_from_accessible_label(self):
        html = '''
        <div class="bookComments_comment___TU8v">
          <div class="bookComments_info__x">
            <span class="name">reader</span>
            <span aria-label="۵ از ۵ ستاره"></span>
          </div>
          <div class="bookComments_content___9Xbz">نظر نمونه</div>
        </div>
        '''
        reviews = parse_review_html(html)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["stars"], 5)

    def test_visible_review_reader_parses_only_returned_card_markup(self):
        class FakeDriver:
            def execute_script(self, script):
                return ['''<div class="bookComments_comment__x"><div class="bookComments_content__x">review</div></div>''']

        reviews = _visible_reviews(FakeDriver())
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["comment"], "review")


if __name__ == "__main__":
    unittest.main()
