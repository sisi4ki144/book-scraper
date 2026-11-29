# Book Scraper → CSV / Excel

A Python web scraper that collects all books from [books.toscrape.com](https://books.toscrape.com)
(a sandbox website made for scraping practice) and exports them to **CSV** and a **formatted Excel report**.

📥 **Sample output:** [`sample/all_books.xlsx`](sample/all_books.xlsx) · [`sample/all_books.csv`](sample/all_books.csv) — 1000 books, scraped in ~90 seconds.

## Features

- Scrapes **all pages** automatically (follows pagination) or a **single category**
- `--details` mode opens every book page for **stock quantity, UPC, reviews, description**
- Parallel requests for detail pages (`ThreadPoolExecutor`) + polite delay between listing pages
- Automatic **retries with backoff** on network errors and 429/5xx responses
- **Filters:** minimum rating, maximum price, in-stock only
- **Excel report** (openpyxl):
  - styled header, frozen first row, auto-filter, column widths, £ price format
  - clickable links to book pages and images
  - **Summary** sheet with stats per category + bar chart
- CSV in UTF-8 with BOM — opens correctly in Excel with special characters
- Clear CLI with `--help`, logging and progress

## Usage

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt

python main.py                                   # all books -> output/books_<date>.xlsx + .csv
python main.py --details                         # + stock, UPC, reviews, description
python main.py -c Travel --details               # one category
python main.py --min-rating 4 --max-price 20     # filters
python main.py --in-stock -f xlsx --name report  # only Excel, custom file name
python main.py --categories                      # list all categories
python main.py --help
```

## Output columns

| Column | Description |
|---|---|
| Title | Book title |
| Category | Category (from breadcrumbs in `--details` mode, or the chosen category) |
| Price (£) | Price as a number |
| Rating | 1–5 stars |
| In stock | Yes / No |
| Stock qty, Reviews, UPC, Description | Only with `--details` |
| URL, Image URL | Links to the book page and cover |

## Tech stack

Python 3.10+ · requests · BeautifulSoup4 · openpyxl · argparse · concurrent.futures

## Project structure

```
main.py        — command-line interface, filters
scraper.py     — HTTP session with retries, listing + detail page parsing
exporters.py   — CSV and Excel (with summary sheet and chart)
sample/        — example output
```

## Adapting to another website

The parsing logic is isolated in `scraper.py` (`_parse_pod` and `_fill_details`), so the same structure
can be reused for online shops, catalogues, job boards, real-estate listings, etc.
Always check the website's terms of use and `robots.txt` before scraping.
