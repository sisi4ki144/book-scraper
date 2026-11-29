"""Command-line interface.

Examples:
    python main.py                                  # all 1000 books -> output/books.xlsx + .csv
    python main.py --category Travel --details      # one category with stock, UPC, description
    python main.py --min-rating 4 --max-price 20    # filters
    python main.py --categories                     # list available categories
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

import exporters
from scraper import BookScraper, ScraperConfig


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Scrape books from books.toscrape.com into CSV / Excel.")
    p.add_argument("-c", "--category", help="scrape only this category, e.g. 'Travel'")
    p.add_argument("-d", "--details", action="store_true", help="also open every book page (stock, UPC, reviews, description)")
    p.add_argument("--min-rating", type=int, choices=range(1, 6), metavar="1-5", help="keep books rated at least N stars")
    p.add_argument("--max-price", type=float, help="keep books cheaper than or equal to this price")
    p.add_argument("--in-stock", action="store_true", help="keep only books in stock")
    p.add_argument("--pages", type=int, help="limit the number of listing pages (for quick tests)")
    p.add_argument("-f", "--format", choices=("xlsx", "csv", "both"), default="both", help="output format (default: both)")
    p.add_argument("-o", "--output", default="output", help="output folder (default: ./output)")
    p.add_argument("--name", help="output file name without extension (default: books_<date>)")
    p.add_argument("--workers", type=int, default=5, help="parallel requests for detail pages (default: 5)")
    p.add_argument("--categories", action="store_true", help="print available categories and exit")
    p.add_argument("-q", "--quiet", action="store_true", help="less logging")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    scraper = BookScraper(ScraperConfig(max_pages=args.pages, workers=args.workers))

    if args.categories:
        for name in scraper.categories():
            print(name)
        return 0

    started = time.perf_counter()
    try:
        books = scraper.scrape(category=args.category, details=args.details)
    except ValueError as exc:  # unknown category
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    # Filters
    if args.min_rating:
        books = [b for b in books if b.rating >= args.min_rating]
    if args.max_price is not None:
        books = [b for b in books if b.price <= args.max_price]
    if args.in_stock:
        books = [b for b in books if b.in_stock]

    if not books:
        print("No books match the given filters.")
        return 1

    books.sort(key=lambda b: (b.category, b.title))

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = args.name or f"books_{datetime.now():%Y-%m-%d}"

    saved = []
    if args.format in ("csv", "both"):
        path = out_dir / f"{name}.csv"
        exporters.to_csv(books, path)
        saved.append(path)
    if args.format in ("xlsx", "both"):
        path = out_dir / f"{name}.xlsx"
        exporters.to_excel(books, path, with_details=args.details)
        saved.append(path)

    elapsed = time.perf_counter() - started
    print(f"\n✔ {len(books)} books saved in {elapsed:.1f}s:")
    for path in saved:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
