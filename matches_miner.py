"""Mineração determinística de jogos, números quentes (Bloco 3) e coincidências
de resultados 100% sem exceção (Bloco 4) via API pública JSON da ESPN (0 tokens).
"""

import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import (
    DAYS_AHEAD,
    DAYS_BACK,
    ESPN_LEAGUES,
    FEATURED_TEAMS_KEYWORDS,
    MATCH_CACHE_FILE,
    MAX_MATCHES_PER_TEAM,
    MAX_TEAMS_TO_MINE,
)
from http_utils import fetch_json, normalize_text, parse_date

ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
BRT = timezone(timedelta(hours=-3))


def _parse_score(val: Any) -> Optional[int]:
    if val is None:
        return None
    if isinstance(val, dict):
        raw = val.get("value", val.get("displayValue"))
        try:
            return int(float(raw))
        except Exception:
            return None
    try:
        return int(float(str(val).strip()))
    except Exception:
        return None


def _is_featured_team(name: str) -> bool:
    norm = normalize_text(name)
    return any(kw in norm for kw in FEATURED_TEAMS_KEYWORDS)


def _extract_event_url(event: Dict[str, Any], league_slug: str) -> str:
    for link in event.get("links") or []:
        rels = link.get("rel") or []
        href = link.get("href") or ""
        if href and ("summary" in rels or "gamecast" in rels or "match" in href):
            return href
    event_id = event.get("id", "")
    if event_id:
        return f"https://www.espn.com.br/futebol/partida/_/jogoId/{event_id}"
    return f"https://www.espn.com.br/futebol/liga/_/nome/{league_slug}"


def _format_br_date(dt: Optional[datetime]) -> str:
    if not dt:
        return "??/??"
    return dt.astimezone(BRT).strftime("%d/%m")


def _format_br_datetime(dt: Optional[datetime]) -> str:
    if not dt:
        return "??/??"
    return dt.astimezone(BRT).strftime("%d/%m %H:%M")


class MatchCache:
    """Cache local de súmulas finalizadas para evitar baixar o mesmo jogo todo dia."""

    def __init__(self, path: Path = MATCH_CACHE_FILE):
        self.path = path
        self.data: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.data = raw
        except Exception:
            self.data = {}

    def get(self, event_id: str) -> Optional[Dict[str, Any]]:
        return self.data.get(str(event_id))

    def set(self, event_id: str, summary_obj: Dict[str, Any]) -> None:
        self.data[str(event_id)] = summary_obj

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Mantém no máximo os últimos 650 jogos em cache
        if len(self.data) > 650:
            items = sorted(
                self.data.items(),
                key=lambda kv: kv[1].get("date", ""),
                reverse=True,
            )[:650]
            self.data = dict(items)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")


def fetch_scoreboard_window() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Busca jogos recentes (últimos DAYS_BACK dias) e próximos (próximos DAYS_AHEAD dias).
    Consulta dia a dia (?dates=YYYYMMDD) porque a API da ESPN rejeita intervalos com hífen (HTTP 400).
    """
    now_utc = datetime.now(timezone.utc)
    day_strings = [
        (now_utc + timedelta(days=offset)).strftime("%Y%m%d")
        for offset in range(-DAYS_BACK, DAYS_AHEAD + 1)
    ]

    seen_events: Dict[str, Dict[str, Any]] = {}

    def _fetch_one(league: Dict[str, Any], day_str: str) -> List[Dict[str, Any]]:
        slug = league["slug"]
        url = f"{ESPN_BASE}/{slug}/scoreboard?dates={day_str}"
        data = fetch_json(url, timeout=10)
        if not data:
            return []
        parsed = []
        for ev in data.get("events") or []:
            comps = ev.get("competitions") or []
            if not comps:
                continue
            comp = comps[0]
            competitors = comp.get("competitors") or []
            if len(competitors) < 2:
                continue
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])

            home_team = home.get("team") or {}
            away_team = away.get("team") or {}
            home_name = home_team.get("displayName") or home_team.get("shortDisplayName") or ""
            away_name = away_team.get("displayName") or away_team.get("shortDisplayName") or ""
            if not home_name or not away_name:
                continue

            status_type = (comp.get("status") or {}).get("type") or {}
            completed = bool(status_type.get("completed"))
            state = (status_type.get("state") or "").lower()  # pre, in, post

            featured_count = int(_is_featured_team(home_name)) + int(_is_featured_team(away_name))
            score_weight = league["priority"] + featured_count * 6

            parsed.append({
                "event_id": str(ev.get("id", "")),
                "league_slug": slug,
                "league_name": league["name"],
                "date": ev.get("date", ""),
                "dt": parse_date(ev.get("date", "")),
                "home_id": str(home_team.get("id", "")),
                "home_name": home_name,
                "away_id": str(away_team.get("id", "")),
                "away_name": away_name,
                "home_score": _parse_score(home.get("score")),
                "away_score": _parse_score(away.get("score")),
                "completed": completed or state == "post",
                "state": state,
                "url": _extract_event_url(ev, slug),
                "weight": score_weight,
                "featured_count": featured_count,
            })
        return parsed

    with ThreadPoolExecutor(max_workers=14) as pool:
        futures = [
            pool.submit(_fetch_one, lg, dstr)
            for lg in ESPN_LEAGUES
            for dstr in day_strings
        ]
        for fut in as_completed(futures):
            for m in fut.result():
                eid = m["event_id"]
                if eid and eid not in seen_events:
                    seen_events[eid] = m

    recent_matches = [m for m in seen_events.values() if m["completed"]]
    upcoming_matches = [m for m in seen_events.values() if not m["completed"]]

    recent_matches.sort(key=lambda m: (-m["weight"], m["date"]))
    upcoming_matches.sort(key=lambda m: (-m["weight"], m["date"]))
    return recent_matches, upcoming_matches


def _parse_match_summary(raw: Dict[str, Any], event_id: str, league_slug: str) -> Optional[Dict[str, Any]]:
    """Extrai apenas o essencial da súmula da ESPN: escalações, titulares, gols e árbitro."""
    if not raw:
        return None
    header = raw.get("header") or {}
    comps = header.get("competitions") or []
    comp = comps[0] if comps else {}
    date_str = comp.get("date") or ""

    teams_info: Dict[str, Dict[str, Any]] = {}
    for c in comp.get("competitors") or []:
        t = c.get("team") or {}
        tid = str(t.get("id", ""))
        if not tid:
            continue
        teams_info[tid] = {
            "id": tid,
            "name": t.get("displayName") or t.get("shortDisplayName") or "",
            "homeAway": c.get("homeAway", ""),
            "score": _parse_score(c.get("score")),
        }

    # Escalações e estatísticas individuais
    starters_by_team: Dict[str, List[str]] = defaultdict(list)
    played_by_team: Dict[str, List[str]] = defaultdict(list)
    scorers_by_team: Dict[str, List[str]] = defaultdict(list)

    for roster_block in raw.get("rosters") or []:
        tid = str((roster_block.get("team") or {}).get("id", ""))
        if not tid:
            continue
        for entry in roster_block.get("roster") or []:
            athlete = entry.get("athlete") or {}
            name = athlete.get("displayName") or athlete.get("shortName") or ""
            if not name:
                continue
            is_starter = bool(entry.get("starter"))
            subbed_in = bool(entry.get("subbedIn"))
            if is_starter:
                starters_by_team[tid].append(name)
                played_by_team[tid].append(name)
            elif subbed_in:
                played_by_team[tid].append(name)

            # Gols via stats do jogador
            for st in entry.get("stats") or []:
                if st.get("name") in ("totalGoals", "goals"):
                    val = _parse_score(st.get("value", st.get("displayValue")))
                    if val and val > 0 and name not in scorers_by_team[tid]:
                        scorers_by_team[tid].append(name)

    # Fallback / complemento de artilheiros via keyEvents (exclui gol contra)
    for kev in raw.get("keyEvents") or []:
        is_goal = bool(kev.get("scoringPlay")) or "goal" in ((kev.get("type") or {}).get("text") or "").lower()
        type_text = ((kev.get("type") or {}).get("text") or "").lower()
        if not is_goal or "own goal" in type_text:
            continue
        tid = str((kev.get("team") or {}).get("id", ""))
        parts = kev.get("participants") or []
        if tid and parts:
            ath = (parts[0].get("athlete") or {})
            pname = ath.get("displayName") or ath.get("shortName") or ""
            if pname and pname not in scorers_by_team[tid]:
                scorers_by_team[tid].append(pname)

    # Árbitro principal e estádio
    game_info = raw.get("gameInfo") or {}
    referee = ""
    for off in game_info.get("officials") or []:
        pos = ((off.get("position") or {}).get("displayName") or "").lower()
        name = off.get("displayName") or off.get("fullName") or ""
        if name and (not referee or "referee" in pos):
            referee = name
            if "referee" in pos and "assistant" not in pos:
                break
    venue = (game_info.get("venue") or {}).get("fullName") or ""

    return {
        "event_id": str(event_id),
        "league_slug": league_slug,
        "date": date_str,
        "teams": teams_info,
        "starters": dict(starters_by_team),
        "played": dict(played_by_team),
        "scorers": dict(scorers_by_team),
        "referee": referee,
        "venue": venue,
        "url": f"https://www.espn.com.br/futebol/partida/_/jogoId/{event_id}",
    }


def _fetch_team_season_matches(
    team_id: str,
    team_name: str,
    league_slug: str,
    league_name: str,
    cache: MatchCache,
) -> List[Dict[str, Any]]:
    """Baixa todos os jogos finalizados do time na temporada da liga + suas súmulas."""
    sched_url = f"{ESPN_BASE}/{league_slug}/teams/{team_id}/schedule"
    data = fetch_json(sched_url, timeout=12)
    if not data:
        return []

    completed_events = []
    for ev in data.get("events") or []:
        comps = ev.get("competitions") or []
        if not comps:
            continue
        comp = comps[0]
        status_type = (comp.get("status") or {}).get("type") or {}
        if not status_type.get("completed"):
            continue
        competitors = comp.get("competitors") or []
        if len(competitors) < 2:
            continue

        me = next((c for c in competitors if str((c.get("team") or {}).get("id", "")) == str(team_id)), None)
        opp = next((c for c in competitors if str((c.get("team") or {}).get("id", "")) != str(team_id)), None)
        if not me or not opp:
            continue

        my_score = _parse_score(me.get("score"))
        opp_score = _parse_score(opp.get("score"))
        if my_score is None or opp_score is None:
            continue

        result = "W" if my_score > opp_score else ("D" if my_score == opp_score else "L")
        opp_name = (opp.get("team") or {}).get("displayName") or (opp.get("team") or {}).get("shortDisplayName") or ""
        ev_id = str(ev.get("id", ""))
        completed_events.append({
            "event_id": ev_id,
            "date": ev.get("date", ""),
            "dt": parse_date(ev.get("date", "")),
            "league_slug": league_slug,
            "league_name": league_name,
            "team_id": str(team_id),
            "team_name": team_name,
            "opponent": opp_name,
            "home_away": me.get("homeAway", ""),
            "my_score": my_score,
            "opp_score": opp_score,
            "result": result,
            "url": _extract_event_url(ev, league_slug),
        })

    # Ordena do mais antigo pro mais recente, pegando até os últimos MAX_MATCHES_PER_TEAM
    completed_events.sort(key=lambda x: x["date"])
    if len(completed_events) > MAX_MATCHES_PER_TEAM:
        completed_events = completed_events[-MAX_MATCHES_PER_TEAM:]

    # Busca súmulas (usa cache local para o que já foi baixado antes)
    to_fetch = [m for m in completed_events if cache.get(m["event_id"]) is None]

    def _get_summary(match_obj: Dict[str, Any]) -> Tuple[str, Optional[Dict[str, Any]]]:
        eid = match_obj["event_id"]
        url = f"{ESPN_BASE}/{league_slug}/summary?event={eid}"
        raw = fetch_json(url, timeout=12)
        parsed = _parse_match_summary(raw, eid, league_slug) if raw else None
        return eid, parsed

    if to_fetch:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [pool.submit(_get_summary, m) for m in to_fetch]
            for fut in as_completed(futs):
                eid, parsed = fut.result()
                if parsed:
                    cache.set(eid, parsed)

    # Anexa dados da súmula (escalação, artilheiros, árbitro) a cada jogo
    enriched = []
    for m in completed_events:
        s = cache.get(m["event_id"]) or {}
        tid = str(team_id)
        m["starters"] = s.get("starters", {}).get(tid, [])
        m["played"] = s.get("played", {}).get(tid, [])
        m["scorers"] = s.get("scorers", {}).get(tid, [])
        m["referee"] = s.get("referee", "")
        m["venue"] = s.get("venue", "")
        enriched.append(m)

    return enriched


def _match_proof_line(m: Dict[str, Any]) -> str:
    d = _format_br_date(m.get("dt"))
    if m["home_away"] == "home":
        score_txt = f"{m['team_name']} {m['my_score']}x{m['opp_score']} {m['opponent']} (Casa)"
    else:
        score_txt = f"{m['opponent']} {m['opp_score']}x{m['my_score']} {m['team_name']} (Fora)"
    return f"{d}: {score_txt} — {m['url']}"


def _mine_team_patterns(
    team_name: str,
    league_name: str,
    matches: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Extrai (coincidências sem exceção, números quentes/sequências) para um time."""
    coincidences: List[Dict[str, Any]] = []
    hot_numbers: List[Dict[str, Any]] = []

    if len(matches) < 6:
        return coincidences, hot_numbers

    # Filtra jogos com súmula/escalação disponível para padrões de jogadores
    with_lineup = [m for m in matches if len(m.get("starters", [])) >= 9]

    wins = [m for m in with_lineup if m["result"] == "W"]
    losses = [m for m in with_lineup if m["result"] == "L"]
    non_wins = [m for m in with_lineup if m["result"] != "W"]

    # Coleta todos os jogadores que foram titulares pelo menos 3 vezes
    starter_matches: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    scorer_matches: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for m in with_lineup:
        for p in m["starters"]:
            starter_matches[p].append(m)
        for p in m["scorers"]:
            scorer_matches[p].append(m)

    # ------------------------------------------------------------------
    # COINCIDÊNCIA TIPO 1 (Exemplo exato do Gui):
    # "Nos X jogos em que o Time NÃO VENCEU, Jogador P não foi titular em NENHUM deles"
    # ------------------------------------------------------------------
    if len(non_wins) >= 3 and len(wins) >= 4:
        for player, p_starts in starter_matches.items():
            if len(p_starts) < 4:
                continue
            starts_in_non_wins = [m for m in non_wins if player in m["starters"]]
            if len(starts_in_non_wins) == 0:
                # 0 exceções! Ele foi titular em >=4 vitórias e em 0 tropeços
                coincidences.append({
                    "score": 100 + len(non_wins) * 8 + len(p_starts) * 2,
                    "fingerprint": f"no_win_no_start:{team_name}:{league_name}:{player}",
                    "team": team_name,
                    "league": league_name,
                    "type": "Ausência nos tropeços (Titularidade)",
                    "claim": (
                        f"Nos {len(non_wins)} jogos em que o {team_name} NÃO venceu na {league_name} "
                        f"(recorte de {len(with_lineup)} jogos com súmula), **{player}** não foi titular em NENHUM deles (0/{len(non_wins)}). "
                        f"Quando ele começou jogando, o time venceu TODOS os {len(p_starts)} jogos (100% de aproveitamento, 0 exceções)."
                    ),
                    "proof_label": f"Todos os {len(non_wins)} tropeços sem {player} como titular:",
                    "proofs": [_match_proof_line(m) for m in non_wins],
                    "extra_proof_label": f"Vitórias com {player} titular ({len(p_starts)}/{len(p_starts)}):",
                    "extra_proofs": [_match_proof_line(m) for m in p_starts[:6]],
                })

    # ------------------------------------------------------------------
    # COINCIDÊNCIA TIPO 2:
    # "Nos X jogos em que o Time PERDEU, Jogador P não foi titular em NENHUM deles"
    # ------------------------------------------------------------------
    if len(losses) >= 3 and len(wins) >= 3:
        for player, p_starts in starter_matches.items():
            if len(p_starts) < 5:
                continue
            starts_in_losses = [m for m in losses if player in m["starters"]]
            if len(starts_in_losses) == 0:
                p_wins = sum(1 for m in p_starts if m["result"] == "W")
                p_draws = sum(1 for m in p_starts if m["result"] == "D")
                if p_wins >= 3:
                    coincidences.append({
                        "score": 92 + len(losses) * 7 + len(p_starts) * 2,
                        "fingerprint": f"unbeaten_starter:{team_name}:{league_name}:{player}",
                        "team": team_name,
                        "league": league_name,
                        "type": "Invencibilidade como titular",
                        "claim": (
                            f"Em TODOS os {len(p_starts)} jogos em que **{player}** foi titular pelo {team_name} na {league_name}, "
                            f"o time NÃO perdeu ({p_wins}V, {p_draws}E, 0D — 0 exceções). "
                            f"Em contrapartida, nas {len(losses)} derrotas do time no recorte, ele não começou jogando nenhuma vez."
                        ),
                        "proof_label": f"Todas as {len(losses)} derrotas (sem {player} titular):",
                        "proofs": [_match_proof_line(m) for m in losses],
                        "extra_proof_label": f"Jogos com {player} titular (0 derrotas):",
                        "extra_proofs": [_match_proof_line(m) for m in p_starts[:6]],
                    })

    # ------------------------------------------------------------------
    # COINCIDÊNCIA TIPO 3 (Talismã de gols):
    # "Sempre que Jogador P marca gol (X >= 4 jogos), o Time venceu 100% / nunca perdeu"
    # ------------------------------------------------------------------
    for player, g_matches in scorer_matches.items():
        if len(g_matches) >= 4:
            g_wins = [m for m in g_matches if m["result"] == "W"]
            g_losses = [m for m in g_matches if m["result"] == "L"]
            if len(g_wins) == len(g_matches) and len(non_wins) >= 2:
                coincidences.append({
                    "score": 95 + len(g_matches) * 6,
                    "fingerprint": f"goal_100pct_win:{team_name}:{league_name}:{player}",
                    "team": team_name,
                    "league": league_name,
                    "type": "Talismã de gols (100% de vitórias)",
                    "claim": (
                        f"Sempre que **{player}** marcou gol pelo {team_name} na {league_name} "
                        f"({len(g_matches)} jogos diferentes), o time VENCEU 100% das vezes ({len(g_matches)}V, 0E, 0D — 0 exceções)."
                    ),
                    "proof_label": f"Todos os {len(g_matches)} jogos com gol de {player}:",
                    "proofs": [_match_proof_line(m) for m in g_matches],
                })
            elif len(g_matches) >= 5 and len(g_losses) == 0 and len(losses) >= 2:
                g_draws = len(g_matches) - len(g_wins)
                coincidences.append({
                    "score": 85 + len(g_matches) * 5,
                    "fingerprint": f"goal_unbeaten:{team_name}:{league_name}:{player}",
                    "team": team_name,
                    "league": league_name,
                    "type": "Talismã de gols (Invicto)",
                    "claim": (
                        f"O {team_name} nunca perdeu quando **{player}** balançou as redes na {league_name}: "
                        f"{len(g_matches)} jogos ({len(g_wins)}V, {g_draws}E, 0D — 0 exceções)."
                    ),
                    "proof_label": f"Todos os {len(g_matches)} jogos com gol de {player}:",
                    "proofs": [_match_proof_line(m) for m in g_matches],
                })

    # ------------------------------------------------------------------
    # COINCIDÊNCIA TIPO 4 (Árbitro):
    # ------------------------------------------------------------------
    ref_matches: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for m in matches:
        if m.get("referee"):
            ref_matches[m["referee"]].append(m)
    for ref, r_list in ref_matches.items():
        if len(r_list) >= 3:
            r_wins = sum(1 for m in r_list if m["result"] == "W")
            if r_wins == len(r_list) and len(non_wins) >= 3:
                coincidences.append({
                    "score": 82 + len(r_list) * 5,
                    "fingerprint": f"ref_100pct:{team_name}:{league_name}:{ref}",
                    "team": team_name,
                    "league": league_name,
                    "type": "Padrão com árbitro",
                    "claim": (
                        f"Com o árbitro **{ref}** no apito pela {league_name}, o {team_name} tem 100% de aproveitamento: "
                        f"{len(r_list)} vitórias em {len(r_list)} jogos (0 exceções)."
                    ),
                    "proof_label": f"Jogos do {team_name} apitados por {ref}:",
                    "proofs": [_match_proof_line(m) for m in r_list],
                })
            elif r_wins == 0 and len(wins) >= 4:
                coincidences.append({
                    "score": 84 + len(r_list) * 5,
                    "fingerprint": f"ref_0win:{team_name}:{league_name}:{ref}",
                    "team": team_name,
                    "league": league_name,
                    "type": "Padrão com árbitro (Jejum)",
                    "claim": (
                        f"O {team_name} NÃO venceu nenhum dos {len(r_list)} jogos apitados por **{ref}** "
                        f"na {league_name} (0V — 0 exceções)."
                    ),
                    "proof_label": f"Jogos do {team_name} apitados por {ref}:",
                    "proofs": [_match_proof_line(m) for m in r_list],
                })

    # ------------------------------------------------------------------
    # COINCIDÊNCIA TIPO 5 (Mando de campo: Casa / Fora 100%):
    # ------------------------------------------------------------------
    home_m = [m for m in matches if m["home_away"] == "home"]
    away_m = [m for m in matches if m["home_away"] == "away"]
    for side_label, side_list, other_list in [
        ("em casa", home_m, away_m),
        ("fora de casa", away_m, home_m),
    ]:
        if len(side_list) >= 5:
            s_wins = sum(1 for m in side_list if m["result"] == "W")
            s_losses = sum(1 for m in side_list if m["result"] == "L")
            o_non_wins = sum(1 for m in other_list if m["result"] != "W")
            o_losses = sum(1 for m in other_list if m["result"] == "L")
            if s_wins == len(side_list) and o_non_wins >= 2:
                coincidences.append({
                    "score": 86 + len(side_list) * 3,
                    "fingerprint": f"side_100win:{team_name}:{league_name}:{side_label}",
                    "team": team_name,
                    "league": league_name,
                    "type": f"100% {side_label}",
                    "claim": (
                        f"O {team_name} venceu TODOS os {len(side_list)} jogos que disputou **{side_label}** "
                        f"na {league_name} no recorte ({len(side_list)}V, 0E, 0D — 0 exceções)."
                    ),
                    "proof_label": f"Jogos {side_label}:",
                    "proofs": [_match_proof_line(m) for m in side_list],
                })
            elif s_losses == 0 and o_losses >= 3 and len(side_list) >= 6:
                s_draws = len(side_list) - s_wins
                coincidences.append({
                    "score": 78 + len(side_list) * 2,
                    "fingerprint": f"side_unbeaten:{team_name}:{league_name}:{side_label}",
                    "team": team_name,
                    "league": league_name,
                    "type": f"Invicto {side_label}",
                    "claim": (
                        f"O {team_name} segue INVICTO **{side_label}** na {league_name}: "
                        f"{len(side_list)} jogos ({s_wins}V, {s_draws}E, 0D), enquanto já perdeu {o_losses} vezes do outro lado."
                    ),
                    "proof_label": f"Últimos jogos {side_label}:",
                    "proofs": [_match_proof_line(m) for m in side_list[-6:]],
                })

    # ------------------------------------------------------------------
    # BLOCO 3 — NÚMEROS QUENTES (Sequências ativas exatas)
    # ------------------------------------------------------------------
    rev = list(reversed(matches))

    # Sequência de vitórias
    win_streak = []
    for m in rev:
        if m["result"] == "W":
            win_streak.append(m)
        else:
            break
    if len(win_streak) >= 4:
        hot_numbers.append({
            "score": 80 + len(win_streak) * 4,
            "fingerprint": f"streak_win:{team_name}:{league_name}:{len(win_streak)}",
            "text": (
                f"**{team_name}** soma **{len(win_streak)} vitórias seguidas** na {league_name} "
                f"(último: {_match_proof_line(win_streak[0])})"
            ),
            "url": win_streak[0]["url"],
        })

    # Sequência invicta
    unbeaten_streak = []
    for m in rev:
        if m["result"] != "L":
            unbeaten_streak.append(m)
        else:
            break
    if len(unbeaten_streak) >= 6 and len(unbeaten_streak) > len(win_streak):
        u_w = sum(1 for m in unbeaten_streak if m["result"] == "W")
        u_d = len(unbeaten_streak) - u_w
        hot_numbers.append({
            "score": 75 + len(unbeaten_streak) * 3,
            "fingerprint": f"streak_unbeaten:{team_name}:{league_name}:{len(unbeaten_streak)}",
            "text": (
                f"**{team_name}** está **invicto há {len(unbeaten_streak)} jogos** na {league_name} "
                f"({u_w}V, {u_d}E — último: {_match_proof_line(unbeaten_streak[0])})"
            ),
            "url": unbeaten_streak[0]["url"],
        })

    # Jejum de vitórias
    winless_streak = []
    for m in rev:
        if m["result"] != "W":
            winless_streak.append(m)
        else:
            break
    if len(winless_streak) >= 4:
        hot_numbers.append({
            "score": 78 + len(winless_streak) * 4,
            "fingerprint": f"streak_winless:{team_name}:{league_name}:{len(winless_streak)}",
            "text": (
                f"**{team_name}** amarga **jejum de {len(winless_streak)} jogos sem vencer** na {league_name} "
                f"(último: {_match_proof_line(winless_streak[0])})"
            ),
            "url": winless_streak[0]["url"],
        })

    # Clean sheets consecutivos
    cs_streak = []
    for m in rev:
        if m["opp_score"] == 0:
            cs_streak.append(m)
        else:
            break
    if len(cs_streak) >= 3:
        hot_numbers.append({
            "score": 72 + len(cs_streak) * 4,
            "fingerprint": f"streak_cs:{team_name}:{league_name}:{len(cs_streak)}",
            "text": (
                f"**{team_name}** não sofre gol há **{len(cs_streak)} jogos seguidos** na {league_name} "
                f"(último: {_match_proof_line(cs_streak[0])})"
            ),
            "url": cs_streak[0]["url"],
        })

    # Artilheiro em sequência (marcou nos últimos 3+ jogos seguidos)
    if rev and rev[0].get("scorers"):
        for scorer in rev[0]["scorers"]:
            sc_streak = []
            for m in rev:
                if scorer in m.get("scorers", []):
                    sc_streak.append(m)
                else:
                    break
            if len(sc_streak) >= 3:
                hot_numbers.append({
                    "score": 90 + len(sc_streak) * 5,
                    "fingerprint": f"player_streak:{team_name}:{scorer}:{len(sc_streak)}",
                    "text": (
                        f"**{scorer} ({team_name})** marcou gol nos últimos **{len(sc_streak)} jogos seguidos** "
                        f"na {league_name} (último: {_match_proof_line(sc_streak[0])})"
                    ),
                    "url": sc_streak[0]["url"],
                })

    # Mantém no máximo as 2 melhores coincidências por time (variando tipo e jogador/árbitro)
    coincidences.sort(key=lambda c: -c["score"])
    dedup_coinc: List[Dict[str, Any]] = []
    seen_types = set()
    seen_subjects = set()
    for c in coincidences:
        subject = c["fingerprint"].rsplit(":", 1)[-1]
        if subject in seen_subjects:
            continue
        if c["type"] in seen_types and len(dedup_coinc) >= 1:
            continue
        dedup_coinc.append(c)
        seen_types.add(c["type"])
        seen_subjects.add(subject)
        if len(dedup_coinc) >= 2:
            break

    return dedup_coinc, hot_numbers


def mine_all_matches() -> Dict[str, Any]:
    """Orquestra busca de jogos, mineração de coincidências (Bloco 4) e números quentes (Bloco 3)."""
    recent, upcoming = fetch_scoreboard_window()
    cache = MatchCache()

    # Seleciona os times de maior destaque que jogam nos jogos recentes/próximos
    # Priorizando ligas nacionais (amostra maior de jogos para Bloco 4)
    domestic_slugs = {"bra.1", "eng.1", "esp.1", "ita.1", "ger.1", "fra.1"}
    team_candidates: Dict[str, Dict[str, Any]] = {}

    for match_list in (upcoming, recent):
        for m in match_list:
            slug = m["league_slug"]
            lname = m["league_name"]
            for tid_key, tname_key in (("home_id", "home_name"), ("away_id", "away_name")):
                tid = m[tid_key]
                tname = m[tname_key]
                if not tid or not tname:
                    continue
                is_feat = _is_featured_team(tname)
                if not is_feat and slug not in ("bra.1", "uefa.champions", "conmebol.libertadores"):
                    continue
                priority = m["weight"] + (15 if slug in domestic_slugs else 0) + (10 if is_feat else 0)
                existing = team_candidates.get(tid)
                # Se já existe mas agora apareceu na liga nacional, prefere liga nacional (mais jogos!)
                if existing is None or (slug in domestic_slugs and existing["league_slug"] not in domestic_slugs) or priority > existing["priority"]:
                    team_candidates[tid] = {
                        "team_id": tid,
                        "team_name": tname,
                        "league_slug": slug,
                        "league_name": lname,
                        "priority": priority,
                    }

    selected_teams = sorted(team_candidates.values(), key=lambda x: -x["priority"])[:MAX_TEAMS_TO_MINE]

    all_coincidences: List[Dict[str, Any]] = []
    all_hot_numbers: List[Dict[str, Any]] = []

    for tc in selected_teams:
        season_matches = _fetch_team_season_matches(
            team_id=tc["team_id"],
            team_name=tc["team_name"],
            league_slug=tc["league_slug"],
            league_name=tc["league_name"],
            cache=cache,
        )
        coinc, hots = _mine_team_patterns(tc["team_name"], tc["league_name"], season_matches)
        all_coincidences.extend(coinc)
        all_hot_numbers.extend(hots)

    cache.save()

    all_coincidences.sort(key=lambda c: -c["score"])
    all_hot_numbers.sort(key=lambda h: -h["score"])

    # Lista de nomes de times em destaque para buscar notícias específicas (Bloco 2)
    spotlight_teams = [tc["team_name"] for tc in selected_teams[:8]]

    return {
        "recent_matches": recent[:18],
        "upcoming_matches": upcoming[:18],
        "spotlight_teams": spotlight_teams,
        "coincidences": all_coincidences,
        "hot_numbers": all_hot_numbers,
        "teams_mined": len(selected_teams),
    }
