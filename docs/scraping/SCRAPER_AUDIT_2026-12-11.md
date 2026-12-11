# Four-site scraper audit — 2026-12-11

## Scope and method

The Basalam, Digikala, Taaghche and Trustpilot scraper implementations and their unit tests were reviewed. Public product/book pages and read-only review responses were inspected. Live endpoint checks were run for Basalam product `43948177`, Digikala product `21660239`, and Taaghche book `233571`. No login, CAPTCHA bypass, private endpoint, or write operation was used.

## Current extraction paths

| Site | Current source | Pagination | Browser required |
| --- | --- | --- | --- |
| Basalam | `GET https://services.basalam.com/web/v1/review/product/{id}/reviews` | `limit`, `offset`, `has_next` | No |
| Digikala | `GET https://api.digikala.com/v1/product/{id}/comments/?page={n}` | `data.pager.current_page`, `total_pages` | No |
| Taaghche | `GET https://get.taaghche.com/v2/book/{id}/comments` with `trackingData=110160240`, `start`, `size` | Offset-based; response `total` | No |
| Trustpilot | Public company review page rendered in Chrome | Next-page link | Yes |

## Live observations

- **Basalam:** the inspected product page's API response returned 12 public review records (`result_count=12`) and `total_count=14`; `has_next=false`. The count fields are not interchangeable: the scraper follows `has_next` and stores only returned public review objects. Replies are kept as seller replies, not separate reviews.
- **Digikala:** the inspected product returned 20 records on page 1 and reported 370 total items across 19 pages. A complete live run collected all 370 records successfully. Review IDs, buyer flag, seller, variant and reactions are retained when present.
- **Taaghche:** the inspected book page returned two visible review cards. Its public JSON endpoint returned `total=2`; testing `start=0,size=1` and `start=1,size=1` returned distinct records, confirming offset pagination. The scraper now follows the returned total.
- **Trustpilot:** the public review page returned HTTP 403 to the external page-inspection service. A local Selenium smoke test could not start because the cached ChromeDriver supports Chrome 139 while the installed browser is newer; the driver download endpoint also returned 403. Therefore current Trustpilot markup and live extraction could not be verified in this environment. The scraper remains browser-based, has expanded selectors, explicit bot-block detection, and refuses to replace the final CSV when the visible total exceeds the extracted records.

## Reliability behavior

- Shared HTTP requests use finite timeouts and bounded retries for transient network failures, 429 and 5xx responses. 4xx responses are surfaced; access restrictions are not bypassed.
- Basalam, Digikala and Taaghche write atomic partial checkpoints after each successful page and only replace the final CSV after a successful extraction.
- Missing ratings remain null; values outside 1–5 are not coerced into valid ratings.
- Duplicate records are removed by source review ID (or a deterministic fallback identity).
- `--max-reviews` intentionally truncates collection and must not be interpreted as a complete scrape.

## Verification

- `python -m unittest discover -s tests -v`: **82 tests passed**.
- Live smoke tests: Basalam 12 rows, Digikala limited run 40 rows, Taaghche 2 rows.
- Full live Digikala sample run: **370 rows across 19 API pages**.
- Trustpilot live run remains unverified for the environment limitations above.

The three API-backed scrapers do not require Chrome/ChromeDriver. Trustpilot still requires a Chrome/ChromeDriver pair compatible with the installed browser and a network path permitted by Trustpilot.
