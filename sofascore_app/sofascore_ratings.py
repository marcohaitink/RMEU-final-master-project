#!/usr/bin/env python3
"""
Scrape Sofascore player match ratings for a season (default: Serie A 2026/27).

Pipeline
  1. /unique-tournament/{ut}/season/{season}/events/round/{n}  -> every event id
  2. keep finished events only
  3. /event/{id}/lineups                                         -> per-player stats incl. rating
  4. write one row per player who received a rating

Output columns join back to your clubs manifest via team_id (crosswalk below).

Usage
  pip install curl_cffi          # strongly recommended: plain requests usually gets 403
  python sofascore_ratings.py                          # all finished rounds
  python sofascore_ratings.py --rounds 14-15           # a subset
  python sofascore_ratings.py --all-stats              # every stat column, not just ratings
  python sofascore_ratings.py --refresh                # ignore cached lineups

Cached raw JSON lives in ./cache/ so reruns only fetch new matches.
"""
import argparse, csv, json, random, sys, time
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://www.sofascore.com/api/v1"
UT_SERIE_A = 23
SEASON_2026_27 = 95836

# Sofascore team id -> manifest team name (clubs.csv "team" column)
SOFA_TO_MANIFEST = {
    2699: "Lazio", 2697: "Inter", 2692: "Milan", 2702: "Roma", 2704: "Como",
    2801: "Frosinone", 2687: "Juventus", 2685: "Bologna", 2714: "Napoli",
    2686: "Atalanta", 2713: "Genoa", 2719: "Cagliari", 2696: "Torino",
    2729: "Monza", 2689: "Lecce", 2693: "Fiorentina", 2793: "Sassuolo",
    2690: "Parma", 2688: "Venezia", 2695: "Udinese",
}

# ---------------------------------------------------------------- HTTP
try:
    from curl_cffi import requests as _http
    _SESSION = _http.Session(impersonate="chrome")
except ImportError:  # fallback; Sofascore often blocks this
    import requests as _http
    _SESSION = _http.Session()
    print("warning: curl_cffi not installed, falling back to requests (expect 403s)", file=sys.stderr)

_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.sofascore.com/",
    "Origin": "https://www.sofascore.com",
})


def get_json(path, delay, retries=4):
    url = BASE + path
    for attempt in range(retries):
        time.sleep(delay + random.uniform(0, delay / 2))
        try:
            r = _SESSION.get(url, timeout=20)
        except Exception as e:  # network hiccup
            err = str(e)
        else:
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
            err = f"HTTP {r.status_code}"
            if r.status_code in (403, 429):
                time.sleep(10 * (attempt + 1))
        print(f"  retry {attempt + 1}/{retries} {path}: {err}", file=sys.stderr)
    raise RuntimeError(f"giving up on {path}")


# ---------------------------------------------------------------- helpers
def parse_rounds(spec):
    if not spec:
        return list(range(1, 39))
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def load_manifest(path):
    if not path or not Path(path).exists():
        return {}
    return {r["team"]: r for r in csv.DictReader(open(path, encoding="utf-8"))}


def fetch_events(ut, season, rounds, delay, cache):
    events = []
    for n in rounds:
        data = get_json(f"/unique-tournament/{ut}/season/{season}/events/round/{n}", delay)
        for e in (data or {}).get("events", []):
            e["_round"] = n
            events.append(e)
        print(f"round {n}: {len((data or {}).get('events', []))} events", file=sys.stderr)
    (cache / f"events_{ut}_{season}.json").write_text(json.dumps(events))
    return events


def fetch_lineups(event_id, delay, cache, refresh):
    f = cache / f"lineups_{event_id}.json"
    if f.exists() and not refresh:
        return json.loads(f.read_text())
    data = get_json(f"/event/{event_id}/lineups", delay)
    if data is not None:
        f.write_text(json.dumps(data))
    return data


BASE_COLS = [
    "round", "event_id", "kickoff_utc", "home", "away", "home_score", "away_score",
    "side", "team", "team_id", "sofascore_team_id", "opponent",
    "player_id", "player", "position", "shirt", "substitute", "minutes_played",
    "rating", "rating_original", "rating_alternative",
]


def rows_for_event(ev, lineups, manifest, all_stats):
    ht, at = ev["homeTeam"], ev["awayTeam"]
    team_by_side = {"home": ht, "away": at}
    names = {s: SOFA_TO_MANIFEST.get(t["id"], t["name"]) for s, t in team_by_side.items()}
    kickoff = datetime.fromtimestamp(ev["startTimestamp"], timezone.utc).strftime("%Y-%m-%d %H:%M")
    for side in ("home", "away"):
        team = team_by_side[side]
        for p in lineups.get(side, {}).get("players", []):
            st = p.get("statistics") or {}
            if "rating" not in st:          # unused subs / not enough minutes
                continue
            rv = st.get("ratingVersions") or {}
            row = {
                "round": ev["_round"], "event_id": ev["id"], "kickoff_utc": kickoff,
                "home": names["home"], "away": names["away"],
                "home_score": ev.get("homeScore", {}).get("current"),
                "away_score": ev.get("awayScore", {}).get("current"),
                "side": side, "team": names[side],
                "team_id": manifest.get(names[side], {}).get("team_id", ""),
                "sofascore_team_id": team["id"],
                "opponent": names["away" if side == "home" else "home"],
                "player_id": p["player"]["id"], "player": p["player"]["name"],
                "position": p.get("position") or p["player"].get("position"),
                "shirt": p.get("shirtNumber") or p.get("jerseyNumber"),
                "substitute": p.get("substitute"),
                "minutes_played": st.get("minutesPlayed"),
                "rating": st.get("rating"),
                "rating_original": rv.get("original"),
                "rating_alternative": rv.get("alternative"),
            }
            if all_stats:
                for k, v in st.items():
                    if k not in ("ratingVersions", "statisticsType", "rating", "minutesPlayed"):
                        row[k] = v
            yield row


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tournament", type=int, default=UT_SERIE_A)
    ap.add_argument("--season", type=int, default=SEASON_2026_27)
    ap.add_argument("--rounds", help="e.g. 1-15 or 3,5,7-9 (default all 38)")
    ap.add_argument("--manifest", default="clubs.csv", help="clubs manifest for team_id join")
    ap.add_argument("--out", default="serie_a_ratings.csv")
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--delay", type=float, default=1.0, help="base seconds between requests")
    ap.add_argument("--all-stats", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="refetch cached lineups")
    a = ap.parse_args()

    cache = Path(a.cache); cache.mkdir(exist_ok=True)
    manifest = load_manifest(a.manifest)

    events = fetch_events(a.tournament, a.season, parse_rounds(a.rounds), a.delay, cache)
    finished = [e for e in events if e.get("status", {}).get("type") == "finished"]
    print(f"{len(events)} events, {len(finished)} finished", file=sys.stderr)

    rows, missing = [], []
    for i, ev in enumerate(finished, 1):
        lu = fetch_lineups(ev["id"], a.delay, cache, a.refresh)
        if not lu:
            missing.append(ev["id"]); continue
        got = list(rows_for_event(ev, lu, manifest, a.all_stats))
        if not got:
            missing.append(ev["id"])
        rows += got
        print(f"[{i}/{len(finished)}] {ev['id']} {ev['homeTeam']['name']}-{ev['awayTeam']['name']}: {len(got)} ratings",
              file=sys.stderr)

    cols = BASE_COLS + sorted({k for r in rows for k in r} - set(BASE_COLS))
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader(); w.writerows(rows)
    print(f"wrote {len(rows)} rows to {a.out}", file=sys.stderr)
    if missing:
        print(f"no ratings for events: {missing}", file=sys.stderr)


if __name__ == "__main__":
    main()
