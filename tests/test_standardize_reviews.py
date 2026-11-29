import unittest

import pandas as pd

from src.sentiment_analysis.preprocessing.standardize import normalize_persian_text, standardize_frame


class ReviewStandardizationTests(unittest.TestCase):
    def test_persian_text_normalizes_arabic_letters_and_whitespace(self):
        self.assertEqual(normalize_persian_text("  كتاب  عربي ي  "), "کتاب عربی ی")

    def test_standardization_derives_labels_from_valid_ratings(self):
        frame = pd.DataFrame(
            [
                {"نام کاربر": "مریم", "امتیاز": "۵", "متن نظر": "  كيفيت   عالی ", "sentiment": "0"},
                {"name": "علی", "stars": "1", "comment": "بد بود"},
                {"name": "رضا", "stars": "3", "comment": "معمولی"},
                {"name": "مهمان", "stars": "نامشخص", "comment": "نامعتبر"},
                {"name": "", "stars": "4", "comment": ""},
            ]
        )
        result = standardize_frame(frame, source_hint="test")

        self.assertEqual(result.loc[0, "comment"], "کیفیت عالی")
        self.assertEqual(int(result.loc[0, "sentiment"]), 1)
        self.assertEqual(int(result.loc[1, "sentiment"]), 0)
        self.assertFalse(bool(result.loc[2, "is_usable_for_training"]))
        self.assertTrue(pd.isna(result.loc[3, "stars"]))
        self.assertFalse(bool(result.loc[4, "is_usable_for_training"]))

    def test_duplicate_text_is_flagged_and_excluded_from_training(self):
        frame = pd.DataFrame(
            [
                {"stars": "5", "comment": "نظر یکسان"},
                {"stars": "5", "comment": "  نظر   یکسان "},
            ]
        )
        result = standardize_frame(frame)
        self.assertFalse(bool(result.loc[0, "is_duplicate"]))
        self.assertTrue(bool(result.loc[1, "is_duplicate"]))
        self.assertFalse(bool(result.loc[1, "is_usable_for_training"]))

    def test_identical_text_from_different_products_is_not_a_duplicate(self):
        frame = pd.DataFrame(
            [
                {"source": "basalam", "source_url": "https://basalam.com/product/1", "stars": "5", "comment": "نظر مستقل"},
                {"source": "basalam", "source_url": "https://basalam.com/product/2", "stars": "5", "comment": "نظر مستقل"},
            ]
        )
        result = standardize_frame(frame)
        self.assertFalse(result["is_duplicate"].any())


if __name__ == "__main__":
    unittest.main()
