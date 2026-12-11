import unittest

from src.sentiment_analysis.scraping.digikala import (
    _number,
    _expected_review_count,
    _stable_id,
    parse_review_html,
    product_id_from_url,
)


class DigikalaScraperTests(unittest.TestCase):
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
