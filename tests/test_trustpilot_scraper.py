import unittest

from src.sentiment_analysis.scraping.trustpilot import (
    _parse_rating,
    _rating_from_alt,
    _raise_if_access_blocked,
    _stable_id,
    _validate_rating_coverage,
    parse_review_html,
    _expected_review_count,
)


class TrustpilotParsingHelpersTests(unittest.TestCase):
    def test_extracts_expected_total_from_pagination_summary(self):
        self.assertEqual(_expected_review_count("<p>Read 181-200 Reviews out of 1,234</p>"), 1234)

    def test_rating_is_parsed_from_accessible_alt_text(self):
        self.assertEqual(_rating_from_alt("Rated 5 out of 5 stars"), 5)
        self.assertEqual(_rating_from_alt("Rated 3 stars"), 3)
        self.assertEqual(_rating_from_alt("5 out of 5 stars"), 5)
        self.assertEqual(_rating_from_alt("Rated ۴ out of 5 stars"), 4)

    def test_unknown_or_invalid_rating_is_not_zero(self):
        self.assertIsNone(_rating_from_alt("Rating unavailable"))
        self.assertIsNone(_rating_from_alt("Rated 0 out of 5 stars"))

    def test_data_attribute_rating_accepts_only_values_from_one_to_five(self):
        for rating in range(1, 6):
            self.assertEqual(_parse_rating(rating), rating)
        for rating in (0, 6, -1, None, "", "unknown", "4.5"):
            self.assertIsNone(_parse_rating(rating))

    def test_review_identity_is_deterministic(self):
        self.assertEqual(
            _stable_id("customer", "2026-01-01", 5, "good"),
            _stable_id("customer", "2026-01-01", 5, "good"),
        )

    def test_parser_extracts_rating_and_preserves_unknown_rating(self):
        html = '''
        <article data-service-review-card-paper>
          <span data-consumer-name-typography>Reviewer A</span>
          <time datetime="2026-01-02">2 days ago</time>
          <img alt="Rated 4 out of 5 stars" />
          <p data-service-review-text-typography>Great service</p>
        </article>
        <article data-service-review-card-paper>
          <span data-consumer-name-typography>Reviewer B</span>
          <p data-service-review-text-typography>No rating supplied</p>
        </article>
        '''
        reviews = parse_review_html(html)
        self.assertEqual(reviews[0]["stars"], 4)
        self.assertIsNone(reviews[1]["stars"])

    def test_parser_rejects_invalid_data_attribute_and_uses_valid_alt_fallback(self):
        html = '''
        <article data-service-review-card-paper>
          <span data-consumer-name-typography>Reviewer C</span>
          <div data-service-review-rating="0"></div>
          <img alt="Rated 5 out of 5 stars" />
          <p data-service-review-text-typography>Valid fallback</p>
        </article>
        <article data-service-review-card-paper>
          <span data-consumer-name-typography>Reviewer D</span>
          <div data-service-review-rating="6"></div>
          <p data-service-review-text-typography>Invalid rating</p>
        </article>
        '''
        reviews = parse_review_html(html)
        self.assertEqual(reviews[0]["stars"], 5)
        self.assertIsNone(reviews[1]["stars"])

    def test_parser_reads_rating_from_accessible_label(self):
        html = '''
        <article data-service-review-card-paper>
          <span data-consumer-name-typography>Reviewer E</span>
          <div aria-label="Rated 2 out of 5 stars"></div>
          <p data-service-review-text-typography>Accessible rating</p>
        </article>
        '''
        reviews = parse_review_html(html)
        self.assertEqual(reviews[0]["stars"], 2)

    def test_parser_supports_legacy_trustpilot_review_card_markup(self):
        html = '''
        <div data-testid="service-review-card-v2">
          <span class="styles_consumerInfoWrapper__6HN5O">Reviewer F</span>
          <div class="styles_datesWrapper__jszhG">Yesterday</div>
          <div class="CDS_StarRating_starRating__614d2e">
            <img alt="Rated 1 out of 5 stars" />
          </div>
          <p class="styles_reviewContent__tuXiN">Legacy card markup</p>
        </div>
        '''
        reviews = parse_review_html(html)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["stars"], 1)
        self.assertEqual(reviews[0]["comment"], "Legacy card markup")

    def test_scraper_detects_explicit_trustpilot_bot_block(self):
        with self.assertRaisesRegex(RuntimeError, "blocked this automated request"):
            _raise_if_access_blocked(
                '{"message":"Your request has been blocked as it has been identified as coming from a bot"}'
            )

    def test_scraper_allows_normal_review_page(self):
        _raise_if_access_blocked("<html><body>Customer reviews</body></html>")

    def test_rating_coverage_rejects_unknown_or_missing_ratings(self):
        reviews = [{"stars": 5}, {"stars": None}, {"stars": 0}]
        with self.assertRaisesRegex(RuntimeError, "rating coverage is 33.3%"):
            _validate_rating_coverage(reviews, 0.95)

    def test_rating_coverage_accepts_valid_ratings(self):
        coverage = _validate_rating_coverage([{"stars": 5}, {"stars": 2}], 0.95)
        self.assertEqual(coverage, 1.0)

    def test_rating_coverage_rejects_empty_extracts(self):
        with self.assertRaisesRegex(RuntimeError, "no review cards"):
            _validate_rating_coverage([], 0.95)


if __name__ == "__main__":
    unittest.main()
