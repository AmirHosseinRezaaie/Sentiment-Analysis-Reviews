# Trustpilot dataset status

**Status: quarantined / awaiting an approved re-scrape.**

The three legacy CSV exports contained 1,200 rows each, and every stored star rating was `0`. The cleaned export also assigned `sentiment=0` to every row. Those values do not represent verified Trustpilot ratings and must not be treated as negative reviews.

The original files are preserved unchanged in `quarantine/legacy-2025/`. The active `cleaned_reviews.csv` contains only its column header so downstream workflows cannot silently train on the invalid rows. The dataset audit marks this active file as empty and continues to report the quarantined source defects.

## Approved recovery path

Use the shared scraper after obtaining an access method permitted by Trustpilot:

```bash
python -m app.main scrape-url "https://www.trustpilot.com/review/www.fashionnova.com" --headless --max-reviews 1200 --minimum-rating-coverage 0.95
```

The scraper supports the current and legacy review-card selectors, validates rating coverage, and only replaces its output after the complete extraction passes validation. A bot-block response is treated as a hard stop. The scraper must not be modified to evade that restriction.

After a successful raw extraction, rerun the Trustpilot notebook from the beginning to produce the cleaned dataset, then run `python scripts/audit_datasets.py` and verify that the active dataset has valid 1-5 star ratings, no invalid labels, and sufficient examples in both binary classes. Three-star reviews remain neutral and are excluded from binary training.

## Why the original ratings were not reconstructed

The archived exports do not contain rating metadata or stable Trustpilot review IDs from which the missing ratings could be recovered. Assigning ratings from review text, reviewer names, or sentiment labels would fabricate ground truth.
