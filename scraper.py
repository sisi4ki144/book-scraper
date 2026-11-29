"""Scraper for https://books.toscrape.com — a sandbox website built for scraping practice."""

from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from typing import Iterator
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://books.toscrape.com/"
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}

log = logging.getLogger(__name__)


@dataclass
class Book:
    title: str
    price: float
    rating: int
    in_stock: bool
    url: str
    image_url: str
    category: str = ""
    # Filled only with --details
    upc: str = ""
    stock_count: int | None = None
    reviews: int | None = None
    description: str = ""

    def as_row(self) -> dict:
        return asdict(self)


@dataclass
class ScraperConfig:
    delay: float = 0.3          # seconds between listing pages (be polite)
    workers: int = 5            # parallel requests for detail pages
    timeout: float = 15
    max_pages: int | None = None
    headers: dict = field(default_factory=lambda: {
        "User-Agent": "Mozilla/5.0 (portfolio book scraper; +https://github.com/sisi4ki144)",
    })


class BookScraper:
    def __init__(self, config: ScraperConfig | None = None):
        self.config = config or ScraperConfig()
        self.session = requests.Session()
        self.session.headers.update(self.config.headers)
        retry = Retry(total=4, backoff_factor=0.8, status_forcelist=(429, 500, 502, 503, 504))
        self.session.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=self.config.workers))

    # ---------- HTTP ----------
    def _soup(self, url: str) -> BeautifulSoup:
        response = self.session.get(url, timeout=self.config.timeout)
        response.raise_for_status()
        response.encoding = "utf-8"  # the site declares no charset, so prices would show as "Â£"
        return BeautifulSoup(response.text, "html.parser")

    # ---------- Categories ----------
    def categories(self) -> dict[str, str]:
        """{'Travel': 'https://books.toscrape.com/catalogue/category/books/travel_2/index.html', ...}"""
        soup = self._soup(BASE_URL)
        links = soup.select("div.side_categories ul li ul li a")
        return {a.get_text(strip=True): urljoin(BASE_URL, a["href"]) for a in links}

    def find_category(self, name: str) -> tuple[str, str]:
        cats = self.categories()
        for cat_name, url in cats.items():
            if cat_name.lower() == name.lower():
                return cat_name, url
        available = ", ".join(sorted(cats))
        raise ValueError(f"Category '{name}' not found. Available: {available}")

    # ---------- Listing pages ----------
    def _iter_listing(self, start_url: str, category: str = "") -> Iterator[Book]:
        url: str | None = start_url
        page = 0
        while url:
            page += 1
            if self.config.max_pages and page > self.config.max_pages:
                break
            log.info("Page %d: %s", page, url)
            soup = self._soup(url)

            for pod in soup.select("article.product_pod"):
                yield self._parse_pod(pod, url, category)

            next_link = soup.select_one("li.next a")
            url = urljoin(url, next_link["href"]) if next_link else None
            if url:
                time.sleep(self.config.delay)

    @staticmethod
    def _parse_pod(pod, page_url: str, category: str) -> Book:
        link = pod.select_one("h3 a")
        rating_class = next(c for c in pod.select_one("p.star-rating")["class"] if c != "star-rating")
        price_text = pod.select_one("p.price_color").get_text(strip=True)
        return Book(
            title=link["title"],
            price=float(re.sub(r"[^\d.]", "", price_text)),
            rating=RATINGS.get(rating_class, 0),
            in_stock="In stock" in pod.select_one("p.availability").get_text(),
            url=urljoin(page_url, link["href"]),
            image_url=urljoin(page_url, pod.select_one("img")["src"]),
            category=category,
        )

    # ---------- Detail pages ----------
    def _fill_details(self, book: Book) -> Book:
        soup = self._soup(book.url)
        table = {
            row.th.get_text(strip=True): row.td.get_text(strip=True)
            for row in soup.select("table.table-striped tr")
        }
        book.upc = table.get("UPC", "")
        match = re.search(r"\((\d+) available\)", table.get("Availability", ""))
        book.stock_count = int(match.group(1)) if match else 0
        book.reviews = int(table.get("Number of reviews", "0") or 0)

        crumbs = soup.select("ul.breadcrumb li a")
        if len(crumbs) >= 3:
            book.category = crumbs[2].get_text(strip=True)

        desc = soup.select_one("#product_description + p")
        book.description = desc.get_text(strip=True) if desc else ""
        return book

    def fill_details(self, books: list[Book]) -> list[Book]:
        done = 0
        with ThreadPoolExecutor(max_workers=self.config.workers) as pool:
            futures = {pool.submit(self._fill_details, b): b for b in books}
            for future in as_completed(futures):
                book = futures[future]
                try:
                    future.result()
                except requests.RequestException as exc:
                    log.warning("Could not load details for '%s': %s", book.title, exc)
                done += 1
                if done % 50 == 0 or done == len(books):
                    log.info("Details: %d/%d", done, len(books))
        return books

    # ---------- Public API ----------
    def scrape(self, category: str | None = None, details: bool = False) -> list[Book]:
        if category:
            cat_name, url = self.find_category(category)
            books = list(self._iter_listing(url, cat_name))
        else:
            books = list(self._iter_listing(urljoin(BASE_URL, "catalogue/page-1.html")))
        log.info("Found %d books", len(books))

        if details:
            self.fill_details(books)
        return books
