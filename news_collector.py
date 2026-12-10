"""Coletor de notícias, histórias curiosas, stats/Opta e pautas evergreen (0 tokens)."""

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Dict, List

from config import (
    BUTTERFLY_EFFECT_QUERIES,
    CURIOUS_STORY_QUERIES,
    DIRECT_RSS_FEEDS,
    FOOTBALL_KEYWORDS,
    INTL_STATS_QUERIES,
    NON_FOOTBALL_BLOCKLIST,
    PLAYER_STORY_QUERIES,
    STATS_NEWS_QUERIES,
)
from history import HistoryManager
from http_utils import (
    are_similar_titles,
    fetch_json,
    fetch_text,
    google_news_rss_url,
    normalize_text,
    parse_rss_or_atom,
    truncate,
)


def _is_football_related(text: str) -> bool:
    norm = normalize_text(text)
    if any(normalize_text(bad) in norm for bad in NON_FOOTBALL_BLOCKLIST):
        return False
    return any(re.search(rf"\b{re.escape(normalize_text(kw))}\b", norm) for kw in FOOTBALL_KEYWORDS)


def _deduplicate_items(
    items: List[Dict[str, Any]],
    history: HistoryManager,
    limit: int,
    allow_seen: bool = False,
) -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    seen_urls = set()

    for it in items:
        title = (it.get("title") or "").strip()
        url = (it.get("url") or "").strip()
        if not title or not url:
            continue
        norm_url = url.lower()
        if norm_url in seen_urls:
            continue
        if not allow_seen and history.is_seen(url=url, title=title):
            continue
        if any(are_similar_titles(title, kept["title"]) for kept in result):
            continue
        seen_urls.add(norm_url)
        result.append(it)
        if len(result) >= limit:
            break
    return result


def _fetch_rss(url: str, source_name: str, require_football_filter: bool = False) -> List[Dict[str, Any]]:
    xml_text = fetch_text(url, timeout=12)
    if not xml_text:
        return []
    items = parse_rss_or_atom(xml_text, default_source=source_name)
    # Sempre descarta termos da blocklist (NFL, NBA, Jiu-Jitsu, bicheiro, etc.)
    items = [
        it for it in items
        if not any(normalize_text(bad) in normalize_text(f"{it['title']} {it['summary']}") for bad in NON_FOOTBALL_BLOCKLIST)
    ]
    if require_football_filter:
        items = [it for it in items if _is_football_related(f"{it['title']} {it['summary']}")]
    return items


def _fetch_reddit(feed: Dict[str, str]) -> List[Dict[str, Any]]:
    # Reddit exige User-Agent descritivo
    headers = {"User-Agent": "python:coletor-pautas-futebol:v1.0 (personal editorial tool)"}
    data = fetch_json(feed["url"], timeout=12, extra_headers=headers)
    if not data:
        return []
    children = (data.get("data") or {}).get("children") or []
    items: List[Dict[str, Any]] = []
    for ch in children:
        post = ch.get("data") or {}
        if post.get("stickied") or post.get("over_18"):
            continue
        title = (post.get("title") or "").strip()
        permalink = post.get("permalink") or ""
        ext_url = post.get("url") or ""
        score = int(post.get("score") or 0)
        flair = (post.get("link_flair_text") or "").strip()
        if not title or score < 80:
            continue
        # Ignora match threads e daily discussions
        low = title.lower()
        if any(skip in low for skip in ("match thread", "post match thread", "daily discussion", "free talk", "megathread", "fala zezé")):
            continue
        reddit_link = f"https://www.reddit.com{permalink}" if permalink else ext_url
        summary = f"({score} upvotes" + (f" | {flair}" if flair else "") + ")"
        if post.get("selftext"):
            summary += " " + truncate(post["selftext"].replace("\n", " "), 150)
        items.append({
            "title": title,
            "summary": truncate(summary, 200),
            "url": reddit_link,
            "external_url": ext_url,
            "source": feed["name"],
            "score": score,
            "flair": flair,
            "published_dt": None,
        })
    return items


def _fetch_wikipedia_on_this_day() -> List[Dict[str, Any]]:
    """Busca efemérides de futebol na Wikipedia (PT e EN) na data de hoje."""
    now = datetime.now(timezone.utc)
    mm = f"{now.month:02d}"
    dd = f"{now.day:02d}"
    items: List[Dict[str, Any]] = []

    football_terms_pt = ("futebol", "copa do mundo", "libertadores", "campeonato brasileiro", "seleção brasileira", "gol", "estádio", "fifa", "flamengo", "palmeiras", "corinthians", "pelé", "maradona")
    football_terms_en = ("football", "soccer", "world cup", "uefa", "fifa", "champions league", "premier league", "copa américa", "goal", "stadium")

    for lang, terms in (("pt", football_terms_pt), ("en", football_terms_en)):
        url = f"https://{lang}.wikipedia.org/api/rest_v1/feed/onthisday/events/{mm}/{dd}"
        data = fetch_json(url, timeout=10, extra_headers={"User-Agent": "ColetorPautasFutebol/1.0 (contact: local)"})
        if not data:
            continue
        for ev in data.get("events") or []:
            text = (ev.get("text") or "").strip()
            year = ev.get("year", "")
            low = text.lower()
            if not any(re.search(rf"\b{re.escape(t)}\b", low) for t in terms):
                continue
            pages = ev.get("pages") or []
            page_url = ""
            if pages:
                page_url = ((pages[0].get("content_urls") or {}).get("desktop") or {}).get("page") or ""
            if not page_url:
                page_url = f"https://{lang}.wikipedia.org/wiki/{now.day}_de_{now.month}" if lang == "pt" else f"https://en.wikipedia.org/wiki/{mm}_{dd}"
            items.append({
                "title": f"[Efeméride {dd}/{mm}/{year}] {truncate(text, 160)}",
                "summary": f"Aconteceu em {dd}/{mm}/{year} (Wikipedia {lang.upper()}).",
                "url": page_url,
                "source": f"Wikipedia ({lang.upper()})",
                "published_dt": None,
            })
    return items


def _fetch_youtube_channels() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for ch in YOUTUBE_CHANNELS:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['channel_id']}"
        parsed = _fetch_rss(url, source_name=f"YouTube/{ch['name']}")
        items.extend(parsed[:5])
    return items


def collect_all_news(spotlight_teams: List[str], history: HistoryManager) -> Dict[str, List[Dict[str, Any]]]:
    """Coleta em paralelo todos os insumos de notícias, histórias, stats e evergreen."""
    day_idx = datetime.now(timezone.utc).timetuple().tm_yday

    # Rotaciona queries de histórias e evergreen por dia do ano para variar sempre
    curious_q = [
        CURIOUS_STORY_QUERIES[day_idx % len(CURIOUS_STORY_QUERIES)],
        CURIOUS_STORY_QUERIES[(day_idx + 1) % len(CURIOUS_STORY_QUERIES)],
    ]
    butterfly_q = [
        BUTTERFLY_EFFECT_QUERIES[day_idx % len(BUTTERFLY_EFFECT_QUERIES)],
        BUTTERFLY_EFFECT_QUERIES[(day_idx + 1) % len(BUTTERFLY_EFFECT_QUERIES)],
    ]
    player_q = [
        PLAYER_STORY_QUERIES[day_idx % len(PLAYER_STORY_QUERIES)],
        PLAYER_STORY_QUERIES[(day_idx + 1) % len(PLAYER_STORY_QUERIES)],
    ]

    # Query dinâmica focada nos times dos jogos grandes da semana (Bloco 2)
    spotlight_queries = []
    if spotlight_teams:
        # Divide em 2 grupos de até 4 times para a busca ficar limpa
        for i in range(0, min(len(spotlight_teams), 8), 4):
            chunk = spotlight_teams[i : i + 4]
            or_clause = " OR ".join(f'"{t}"' for t in chunk)
            spotlight_queries.append(
                f"({or_clause}) (história OR bastidores OR polêmica OR lesão OR titular OR recorde) "
                f"(site:ge.globo.com OR site:espn.com.br OR site:uol.com.br OR site:lance.com.br) when:3d"
            )

    buckets: Dict[str, List[Dict[str, Any]]] = {
        "trending_news": [],
        "spotlight_news": [],
        "youtube_buzz": [],
        "stats_news": [],
        "reddit_stats": [],
        "curious_stories": [],
        "butterfly_stories": [],
        "player_stories": [],
        "wikipedia_otd": [],
    }

    tasks = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        # 1. Feeds RSS diretos dos portais (BR + BBC/Guardian)
        for feed in DIRECT_RSS_FEEDS:
            needs_filter = feed["name"] in ("UOL Esporte", "O Globo", "Lance!")
            if feed["category"] == "stories":
                target = "curious_stories"
            elif feed["category"] == "intl":
                target = "youtube_buzz"  # Reutilizado para destaques internacionais (BBC/Guardian)
            else:
                target = "trending_news"
            tasks.append((target, pool.submit(_fetch_rss, feed["url"], feed["name"], needs_filter)))

        # 2. Notícias dinâmicas dos times em destaque
        for q in spotlight_queries:
            tasks.append(("spotlight_news", pool.submit(_fetch_rss, google_news_rss_url(q), "Google News (Jogos Grandes)", True)))

        # 3. Números quentes / recordes / tabus (Google News PT-BR + Opta/FBref EN)
        for q in STATS_NEWS_QUERIES:
            tasks.append(("stats_news", pool.submit(_fetch_rss, google_news_rss_url(q), "Google News (Números)", True)))
        for q in INTL_STATS_QUERIES:
            tasks.append(("reddit_stats", pool.submit(_fetch_rss, google_news_rss_url(q, hl="en-US", gl="US", ceid="US:en"), "Stats/Opta (EN)", False)))

        # 4. Histórias curiosas (Bloco 1)
        for q in curious_q:
            tasks.append(("curious_stories", pool.submit(_fetch_rss, google_news_rss_url(q), "Google News (Histórias)", True)))

        # 5. Evergreen: Efeito Borboleta (Bloco 5A)
        for q in butterfly_q:
            tasks.append(("butterfly_stories", pool.submit(_fetch_rss, google_news_rss_url(q), "Google News (Efeito Borboleta)", True)))

        # 6. Evergreen: História curiosa de jogador (Bloco 5B)
        for q in player_q:
            tasks.append(("player_stories", pool.submit(_fetch_rss, google_news_rss_url(q), "Google News (Jogadores)", True)))

        # 7. Wikipedia Efemérides
        wiki_fut = pool.submit(_fetch_wikipedia_on_this_day)

        for bucket_name, fut in tasks:
            try:
                buckets[bucket_name].extend(fut.result() or [])
            except Exception:
                pass

        try:
            buckets["wikipedia_otd"].extend(wiki_fut.result() or [])
        except Exception:
            pass

    # Filtra histórias especiais que apareceram nos feeds de notícias principais para enriquecer Bloco 1
    story_hints = ("história", "bastidores", "curios", "emocion", "bizarro", "inacreditável", "superação", "relembre", "sonho", "drama")
    for it in buckets["trending_news"]:
        if any(h in it["title"].lower() for h in story_hints):
            buckets["curious_stories"].insert(0, it)

    # Deduplica tudo contra o histórico mantendo o dossiê enxuto (~4k–6k tokens)
    return {
        "trending_news": _deduplicate_items(buckets["trending_news"], history, limit=14),
        "spotlight_news": _deduplicate_items(buckets["spotlight_news"], history, limit=8),
        "youtube_buzz": _deduplicate_items(buckets["youtube_buzz"], history, limit=8),
        "stats_news": _deduplicate_items(buckets["stats_news"], history, limit=7),
        "reddit_stats": _deduplicate_items(buckets["reddit_stats"], history, limit=6),
        "curious_stories": _deduplicate_items(buckets["curious_stories"], history, limit=9),
        "butterfly_stories": _deduplicate_items(buckets["butterfly_stories"], history, limit=7),
        "player_stories": _deduplicate_items(buckets["player_stories"], history, limit=7),
        "wikipedia_otd": _deduplicate_items(buckets["wikipedia_otd"], history, limit=4, allow_seen=True),
    }
