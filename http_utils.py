"""Utilitários HTTP, parsing de RSS/Atom e limpeza de texto (apenas stdlib Python)."""

import gzip
import html
import json
import os
import re
import ssl
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip",
}

_SSL_CONTEXT = ssl.create_default_context()


def fetch_bytes(url: str, timeout: int = 12, extra_headers: Optional[Dict[str, str]] = None) -> Optional[bytes]:
    headers = dict(DEFAULT_HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CONTEXT) as resp:
            raw = resp.read()
            encoding = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in encoding or (len(raw) >= 2 and raw[:2] == b"\x1f\x8b"):
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            elif "deflate" in encoding:
                try:
                    raw = zlib.decompress(raw)
                except Exception:
                    try:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    except Exception:
                        pass
            return raw
    except Exception as exc:
        if os.environ.get("DEBUG_HTTP"):
            print(f"[DEBUG_HTTP] Falha em {url[:90]}: {exc}")
        return None


def fetch_text(url: str, timeout: int = 12, extra_headers: Optional[Dict[str, str]] = None) -> Optional[str]:
    raw = fetch_bytes(url, timeout=timeout, extra_headers=extra_headers)
    if raw is None:
        return None
    for enc in ("utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def fetch_json(url: str, timeout: int = 12, extra_headers: Optional[Dict[str, str]] = None) -> Optional[Any]:
    text = fetch_text(url, timeout=timeout, extra_headers=extra_headers)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<script[^>]*>.*?</script>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def truncate(text: str, max_len: int = 200) -> str:
    text = (text or "").strip()
    if len(text) <= max_len:
        return text
    cut = text[: max_len - 1].rsplit(" ", 1)[0]
    return (cut or text[: max_len - 1]).rstrip(".,;:- ") + "…"


def normalize_text(text: str) -> str:
    text = (text or "").lower().strip()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def title_tokens(title: str) -> set:
    stopwords = {
        "a", "o", "e", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
        "para", "por", "com", "um", "uma", "os", "as", "que", "se", "ao", "aos", "sobre",
        "the", "of", "in", "to", "for", "and", "on", "with", "at", "from", "by", "an",
        "ge", "uol", "espn", "globo", "lance", "trivela", "futebol",
    }
    return {t for t in normalize_text(title).split() if len(t) > 2 and t not in stopwords}


def are_similar_titles(t1: str, t2: str, threshold: float = 0.55) -> bool:
    s1 = title_tokens(t1)
    s2 = title_tokens(t2)
    if not s1 or not s2:
        return False
    inter = len(s1 & s2)
    smaller = min(len(s1), len(s2))
    if smaller > 0 and (inter / smaller) >= 0.75:
        return True
    union = len(s1 | s2)
    return (inter / union) >= threshold


def parse_date(date_str: str) -> Optional[datetime]:
    if not date_str:
        return None
    date_str = date_str.strip()
    try:
        dt = parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        iso = date_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def google_news_rss_url(query: str, hl: str = "pt-BR", gl: str = "BR", ceid: str = "BR:pt-419") -> str:
    params = urllib.parse.urlencode({"q": query, "hl": hl, "gl": gl, "ceid": ceid})
    return f"https://news.google.com/rss/search?{params}"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def parse_rss_or_atom(xml_text: str, default_source: str = "") -> List[Dict[str, Any]]:
    """Faz parse de feeds RSS 2.0 e Atom (incluindo Google News e YouTube)."""
    if not xml_text:
        return []
    try:
        root = ET.fromstring(xml_text.encode("utf-8", errors="replace"))
    except ET.ParseError:
        return []

    items: List[Dict[str, Any]] = []
    root_name = _local_name(root.tag).lower()

    if root_name == "rss" or root.find("channel") is not None:
        channel = root.find("channel")
        if channel is None:
            return []
        for elem in channel.findall("item"):
            title = strip_html(elem.findtext("title") or "")
            link = (elem.findtext("link") or "").strip()
            desc = strip_html(elem.findtext("description") or "")
            pub = elem.findtext("pubDate") or ""
            source_elem = elem.find("source")
            source = strip_html(source_elem.text) if (source_elem is not None and source_elem.text) else default_source

            # Google News costuma colocar " - Nome do Portal" no final do título
            if source and title.endswith(f" - {source}"):
                title = title[: -len(f" - {source}")].strip()
            # Descrição do Google News muitas vezes só repete o título
            if desc and normalize_text(desc).startswith(normalize_text(title)[:40]):
                desc = ""

            if title and link:
                items.append({
                    "title": title,
                    "summary": truncate(desc, 220),
                    "url": link,
                    "source": source or default_source,
                    "published_dt": parse_date(pub),
                })
    else:
        # Atom (ex.: YouTube RSS)
        for elem in root:
            if _local_name(elem.tag) != "entry":
                continue
            title = ""
            link = ""
            summary = ""
            pub = ""
            for child in elem:
                cname = _local_name(child.tag)
                if cname == "title" and child.text:
                    title = strip_html(child.text)
                elif cname == "link":
                    href = child.attrib.get("href", "")
                    if href and not link:
                        link = href
                elif cname in ("summary", "content") and child.text and not summary:
                    summary = strip_html(child.text)
                elif cname == "group":
                    for sub in child:
                        if _local_name(sub.tag) == "description" and sub.text and not summary:
                            summary = strip_html(sub.text)
                elif cname in ("published", "updated") and child.text and not pub:
                    pub = child.text
            if title and link:
                items.append({
                    "title": title,
                    "summary": truncate(summary, 180),
                    "url": link,
                    "source": default_source,
                    "published_dt": parse_date(pub),
                })

    return items
