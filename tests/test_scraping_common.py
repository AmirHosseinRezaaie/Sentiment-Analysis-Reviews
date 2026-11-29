import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.sentiment_analysis.scraping.common import (
    atomic_write_csv,
    checkpoint_path,
    validate_max_reviews,
)


class ScrapingCommonTests(unittest.TestCase):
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
