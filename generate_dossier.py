#!/usr/bin/env python3
"""Gera o Dossiê Diário de Pautas de Futebol (output/dossie_hoje.md) com 0 tokens de IA.

Uso:
    python3 generate_dossier.py             # Gera o dossiê e atualiza data/historico.json
    python3 generate_dossier.py --dry-run   # Gera o dossiê sem gravar no histórico
"""

import argparse
import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from config import DOSSIER_FILE
from history import HistoryManager
from matches_miner import _format_br_date, _format_br_datetime, mine_all_matches
from news_collector import collect_all_news

BRT = timezone(timedelta(hours=-3))


def _render_news_bullets(items: List[Dict[str, Any]]) -> List[str]:
    if not items:
        return ["- _(Nenhum item novo coletado nesta fonte hoje.)_"]
    lines = []
    for it in items:
        src = it.get("source") or "Fonte"
        title = it.get("title") or ""
        summary = it.get("summary") or ""
        url = it.get("url") or ""
        if summary:
            lines.append(f"- **[{src}]** {title} — {summary} | Link: {url}")
        else:
            lines.append(f"- **[{src}]** {title} | Link: {url}")
    return lines


def _build_markdown(
    match_data: Dict[str, Any],
    news_data: Dict[str, List[Dict[str, Any]]],
    coincidences: List[Dict[str, Any]],
    hot_numbers: List[Dict[str, Any]],
) -> str:
    now_brt = datetime.now(BRT)
    date_label = now_brt.strftime("%d/%m/%Y às %H:%M (BRT)")

    lines: List[str] = [
        f"# DOSSIÊ DIÁRIO DE PAUTAS — FUTEBOL ({date_label})",
        "",
        "> **Instrução para o curador (Grok Bot):** Todos os dados, jogos, estatísticas, coincidências e links abaixo foram coletados e verificados automaticamente fora da IA. **Não faça buscas externas em portais ou sites de estatística** — faça apenas a curadoria editorial, escolha as melhores pautas para cada um dos 5 blocos e escreva os ganchos/ângulos usando exclusivamente os fatos e links abaixo.",
        "",
        "---",
        "",
        "## BLOCO 1 — CANDIDATAS A HISTÓRIA CURIOSA OU INUSITADA DO DIA",
        "",
        "### Reportagens, curiosidades e discussões em destaque",
    ]
    lines.extend(_render_news_bullets(news_data.get("curious_stories", [])))

    if news_data.get("wikipedia_otd"):
        lines.extend(["", "### Efemérides de hoje na história do futebol (Wikipedia)"])
        lines.extend(_render_news_bullets(news_data["wikipedia_otd"]))

    # ------------------------------------------------------------------
    # BLOCO 2
    # ------------------------------------------------------------------
    lines.extend([
        "",
        "---",
        "",
        "## BLOCO 2 — JOGOS GRANDES & ASSUNTOS EM ALTA",
        "",
        "### Jogos recentes (últimos dias)",
    ])
    recent = match_data.get("recent_matches") or []
    if recent:
        for m in recent:
            d = _format_br_date(m.get("dt"))
            lines.append(
                f"- **[{m['league_name']} | {d}]** {m['home_name']} **{m['home_score']}x{m['away_score']}** {m['away_name']} | Ficha: {m['url']}"
            )
    else:
        lines.append("- _(Sem jogos recentes nas ligas monitoradas.)_")

    lines.extend(["", "### Próximos jogos grandes"])
    upcoming = match_data.get("upcoming_matches") or []
    if upcoming:
        for m in upcoming:
            d = _format_br_datetime(m.get("dt"))
            lines.append(
                f"- **[{m['league_name']} | {d}]** {m['home_name']} x {m['away_name']} | Link: {m['url']}"
            )
    else:
        lines.append("- _(Sem jogos futuros na janela monitorada.)_")

    lines.extend(["", "### Histórias e bastidores dos times dos jogos grandes"])
    lines.extend(_render_news_bullets(news_data.get("spotlight_news", [])))

    lines.extend(["", "### Principais notícias de hoje nos portais (ge, ESPN, UOL, Lance, O Globo)"])
    lines.extend(_render_news_bullets(news_data.get("trending_news", [])))

    if news_data.get("youtube_buzz"):
        lines.extend(["", "### Destaques do futebol internacional (BBC Sport e The Guardian)"])
        lines.extend(_render_news_bullets(news_data["youtube_buzz"]))

    # ------------------------------------------------------------------
    # BLOCO 3
    # ------------------------------------------------------------------
    lines.extend([
        "",
        "---",
        "",
        "## BLOCO 3 — NÚMEROS QUENTES (MARCAS, SEQUÊNCIAS, TABUS E OPTA)",
        "",
        "### Sequências exatas verificadas via súmulas da temporada (0% erro)",
    ])
    if hot_numbers:
        for h in hot_numbers[:10]:
            lines.append(f"- {h['text']}")
    else:
        lines.append("- _(Nenhuma sequência extrema nova fora do histórico hoje.)_")

    lines.extend(["", "### Recordes, tabus e marcas nos portais brasileiros"])
    lines.extend(_render_news_bullets(news_data.get("stats_news", [])))

    if news_data.get("reddit_stats"):
        lines.extend(["", "### Estatísticas internacionais (Opta / Squawka / Transfermarkt / FBref)"])
        lines.extend(_render_news_bullets(news_data["reddit_stats"]))

    # ------------------------------------------------------------------
    # BLOCO 4
    # ------------------------------------------------------------------
    lines.extend([
        "",
        "---",
        "",
        "## BLOCO 4 — COINCIDÊNCIAS DE RESULTADOS (100% VERIFICADAS, ZERO EXCEÇÕES)",
        "",
        f"_(Mineradas automaticamente cruzando escalações, gols, árbitros e resultados de {match_data.get('teams_mined', 0)} times em destaque na temporada atual. Todas têm **0 exceções** no recorte.)_",
        "",
    ])
    if coincidences:
        for idx, c in enumerate(coincidences[:8], start=1):
            lines.append(f"### Coincidência #{idx} — {c['team']} ({c['league']}) | {c['type']}")
            lines.append(f"- **Padrão comprovado (0 exceções):** {c['claim']}")
            lines.append(f"- **{c['proof_label']}**")
            for p in c.get("proofs") or []:
                lines.append(f"  - {p}")
            if c.get("extra_proofs"):
                lines.append(f"- **{c['extra_proof_label']}**")
                for ep in c["extra_proofs"]:
                    lines.append(f"  - {ep}")
            lines.append("")
    else:
        lines.append("- _(Nenhuma coincidência nova sem exceções encontrada hoje para os times minerados.)_")

    # ------------------------------------------------------------------
    # BLOCO 5
    # ------------------------------------------------------------------
    lines.extend([
        "",
        "---",
        "",
        "## BLOCO 5 — HISTÓRIAS EVERGREEN (ATEMPORAIS)",
        "",
        "### 5A. Candidatas de Efeito Borboleta (quase transferências, testes reprovados, lesões que mudaram tudo)",
    ])
    lines.extend(_render_news_bullets(news_data.get("butterfly_stories", [])))

    lines.extend([
        "",
        "### 5B. Histórias curiosas de jogadores (qualquer época)",
    ])
    lines.extend(_render_news_bullets(news_data.get("player_stories", [])))

    lines.append("")
    return "\n".join(lines)


def _upload_to_gist_if_configured(content: str) -> bool:
    gist_id = os.environ.get("GIST_ID", "").strip()
    gist_token = os.environ.get("GIST_TOKEN", "").strip()
    if not gist_id or not gist_token:
        return False

    url = f"https://api.github.com/gists/{gist_id}"
    payload = json.dumps({
        "description": f"Dossiê Diário de Pautas de Futebol — atualizado em {datetime.now(BRT).strftime('%d/%m/%Y %H:%M BRT')}",
        "files": {
            "dossie_hoje.md": {"content": content},
        },
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        method="PATCH",
        headers={
            "Authorization": f"Bearer {gist_token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "coletor-pautas-futebol",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return 200 <= resp.status < 300
    except Exception as exc:
        print(f"[AVISO] Falha ao atualizar Gist: {exc}")
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera o dossiê diário de pautas de futebol sem gastar tokens.")
    parser.add_argument("--dry-run", action="store_true", help="Não grava os itens coletados no historico.json")
    parser.add_argument("--debug", action="store_true", help="Mostra logs detalhados de requisições HTTP")
    args = parser.parse_args()
    if args.debug:
        os.environ["DEBUG_HTTP"] = "1"

    t0 = time.time()
    history = HistoryManager()

    print("[1/3] Minerando jogos, escalações, números quentes e coincidências (ESPN API)...")
    match_data = mine_all_matches()

    # Filtra coincidências e números quentes contra o histórico
    fresh_coinc = [
        c for c in match_data.get("coincidences", [])
        if not history.is_seen(fingerprint=c["fingerprint"])
    ]
    # Se todas já foram vistas, libera as top 3 como fallback para não deixar o Bloco 4 vazio
    if not fresh_coinc and match_data.get("coincidences"):
        fresh_coinc = match_data["coincidences"][:3]

    fresh_hots = [
        h for h in match_data.get("hot_numbers", [])
        if not history.is_seen(fingerprint=h["fingerprint"])
    ]
    if not fresh_hots and match_data.get("hot_numbers"):
        fresh_hots = match_data["hot_numbers"][:5]

    print(
        f"      Jogos recentes: {len(match_data['recent_matches'])} | "
        f"Próximos: {len(match_data['upcoming_matches'])} | "
        f"Times minerados: {match_data['teams_mined']} | "
        f"Coincidências (0 exceções): {len(fresh_coinc)} | "
        f"Sequências: {len(fresh_hots)}"
    )

    print("[2/3] Coletando notícias, curiosidades, Opta/Reddit e evergreen (RSS + APIs públicas)...")
    news_data = collect_all_news(match_data.get("spotlight_teams", []), history)

    print("[3/3] Montando output/dossie_hoje.md...")
    md = _build_markdown(match_data, news_data, fresh_coinc, fresh_hots)
    DOSSIER_FILE.parent.mkdir(parents=True, exist_ok=True)
    DOSSIER_FILE.write_text(md, encoding="utf-8")

    # Registra os itens principais no histórico para evitar repetição amanhã
    if not args.dry_run:
        for block_key in ("curious_stories", "butterfly_stories", "player_stories", "stats_news", "reddit_stats", "spotlight_news"):
            for it in news_data.get(block_key, [])[:6]:
                history.mark_seen(url=it.get("url", ""), title=it.get("title", ""), block=block_key)
        for c in fresh_coinc[:5]:
            history.mark_seen(fingerprint=c["fingerprint"], title=c["claim"][:120], block="coincidences")
        for h in fresh_hots[:5]:
            history.mark_seen(fingerprint=h["fingerprint"], title=h["text"][:120], block="hot_numbers")
        history.save()

    gist_ok = _upload_to_gist_if_configured(md)
    elapsed = time.time() - t0
    est_tokens = max(1, len(md) // 4)

    print(f"\nConcluído em {elapsed:.1f}s!")
    print(f"Arquivo gerado: {DOSSIER_FILE}")
    print(f"Tamanho: {len(md):,} caracteres (~{est_tokens:,} tokens estimados para o Grok Bot)")
    if os.environ.get("GIST_ID"):
        print(f"Upload para GitHub Gist: {'OK' if gist_ok else 'FALHOU'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
