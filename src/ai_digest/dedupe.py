from __future__ import annotations

import hashlib
import re
import unicodedata
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ai_digest.models import Article, StateData

TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "source",
}


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower() or "https"
    hostname = (parts.hostname or "").lower()
    port = parts.port
    netloc = hostname
    if port and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
        netloc = f"{hostname}:{port}"
    path = re.sub(r"/{2,}", "/", parts.path or "/")
    if path != "/":
        path = path.rstrip("/")
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in TRACKING_PARAMS
    ]
    query.sort()
    return urlunsplit((scheme, netloc, path, urlencode(query), ""))


def normalize_title(title: str) -> str:
    normalized = unicodedata.normalize("NFKC", title).casefold()
    normalized = re.sub(r"[^\w\s]", " ", normalized, flags=re.UNICODE)
    return " ".join(normalized.split())


def stable_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def article_hashes(article: Article) -> tuple[str, str]:
    return stable_hash(canonicalize_url(article.url)), stable_hash(normalize_title(article.title))


def _titles_similar(left: str, right: str, threshold: float) -> bool:
    if not left or not right:
        return False
    if left == right:
        return True
    return SequenceMatcher(None, left, right).ratio() >= threshold


def deduplicate_articles(
    articles: list[Article], state: StateData, *, title_threshold: float = 0.9
) -> list[Article]:
    sent_urls = {entry.url_hash for entry in state.entries}
    sent_titles = {entry.title_hash for entry in state.entries}
    kept: list[Article] = []
    seen_urls: set[str] = set()
    seen_titles: list[str] = []

    ranked = sorted(
        articles,
        key=lambda article: (article.priority, article.published_at),
        reverse=True,
    )
    for article in ranked:
        article.url = canonicalize_url(article.url)
        normalized_title = normalize_title(article.title)
        url_hash, title_hash = article_hashes(article)
        if url_hash in sent_urls or title_hash in sent_titles or url_hash in seen_urls:
            continue
        if any(_titles_similar(normalized_title, other, title_threshold) for other in seen_titles):
            continue
        kept.append(article)
        seen_urls.add(url_hash)
        seen_titles.append(normalized_title)
    return kept

