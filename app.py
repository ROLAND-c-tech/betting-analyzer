import json
import os
import urllib.parse
import urllib.request
from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)

SAVED_MATCHES = []
LAST_ANALYSIS = None

SPORTSDB_KEY = os.environ.get("SPORTSDB_KEY", "123").strip() or "123"


def _fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SafeBet/2.0"})
    with urllib.request.urlopen(req, timeout=6) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_club_dossier(team_name):
    dossier = {
        "name": team_name,
        "id": None,
        "league": "Unknown Competition",
        "venue": "Unknown Venue",
        "form": "",
        "goals_for_5": 0,
        "goals_against_5": 0,
        "next_fixtures": [],
        "injury_flags": [],
        "squad_sample": [],
        "fetched": False,
    }
    if not team_name:
        return dossier

    try:
        q = urllib.parse.quote(team_name.strip())
        team_data = _fetch_json(f"https://www.thesportsdb.com/api/v1/json/{SPORTSDB_KEY}/searchteams.php?t={q}")
        teams = team_data.get("teams") or []
        if not teams:
            return dossier

        t = teams[0]
        team_id = t.get("idTeam")
        official_name = t.get("strTeam") or team_name
        dossier["name"] = official_name
        dossier["id"] = team_id
        dossier["league"] = t.get("strLeague") or "Unknown Competition"
        dossier["venue"] = t.get("strStadium") or "Unknown Venue"
        dossier["fetched"] = True

        if team_id:
            last_data = _fetch_json(f"https://www.thesportsdb.com/api/v1/json/{SPORTSDB_KEY}/eventslast.php?id={team_id}")
            results = last_data.get("results") or []
            letters = []
            gf = 0
            ga = 0
            for ev in results[:5]:
                hs = ev.get("intHomeScore")
                as_ = ev.get("intAwayScore")
                if hs is None or as_ is None:
                    continue
                hs, as_ = int(hs), int(as_)
                is_home = ev.get("idHomeTeam") == team_id or (ev.get("strHomeTeam", "").lower() == official_name.lower())
                team_g = hs if is_home else as_
                opp_g = as_ if is_home else hs
                gf += team_g
                ga += opp_g
                if team_g > opp_g:
                    letters.append("W")
                elif team_g == opp_g:
                    letters.append("D")
                else:
                    letters.append("L")
            dossier["form"] = "".join(letters)
            dossier["goals_for_5"] = gf
            dossier["goals_against_5"] = ga

            next_data = _fetch_json(f"https://www.thesportsdb.com/api/v1/json/{SPORTSDB_KEY}/eventsnext.php?id={team_id}")
            upcoming = next_data.get("events") or []
            for ev in upcoming[:3]:
                title = ev.get("strEvent") or f"{ev.get('strHomeTeam', '')} vs {ev.get('strAwayTeam', '')}"
                ev_date = ev.get("dateEvent") or ""
                dossier["next_fixtures"].append(f"{title} ({ev_date})".strip())

        player_data = _fetch_json(f"https://www.thesportsdb.com/api/v1/json/{SPORTSDB_KEY}/searchplayers.php?p={q}")
        players = player_data.get("player") or []
        for p in players[:8]:
            p_name = p.get("strPlayer")
            p_status = (p.get("strStatus") or "").strip()
            p_desc = (p.get("strDescriptionEN") or "").lower()
            if p_name:
                dossier["squad_sample"].append(p_name)
            if any(word in p_status.lower() for word in ("injur", "doubt", "suspend", "out", "knock")) or (
                p_name and any(kw in p_desc for kw in ("injured", "hamstring", "acl", "ankle", "ruled out"))
            ):
                dossier["injury_flags"].append(f"{p_name}: {p_status or 'Fitness/injury note in profile'}")

    except Exception:
        pass

    return dossier


def form_strength(form_str):
    cleaned = "".join(ch for ch in (form_str or "").upper() if ch in {"W", "D", "L"})[-5:]
    if not cleaned:
        return "BALANCED", 18
    points = sum(8 if ch == "W" else 3 if ch == "D" else 0 for ch in cleaned)
    return cleaned, points


def analyze_fixture(
    home_team,
    away_team,
    home_form_override,
    away_form_override,
    match_type,
    volatility,
    home_injuries_note,
    away_injuries_note,
):
    home_doc = get_club_dossier(home_team)
    away_doc = get_club_dossier(away_team)

    h_label = home_doc["name"]
    a_label = away_doc["name"]

    effective_home_form = (home_form_override or "").strip() or home_doc["form"]
    effective_away_form = (away_form_override or "").strip() or away_doc["form"]

    h_clean, h_pts = form_strength(effective_home_form)
    a_clean, a_pts = form_strength(effective_away_form)

    score = 62
    notes = []

    league_label = home_doc["league"] if home_doc["league"] != "Unknown Competition" else away_doc["league"]
    if home_doc["fetched"] and away_doc["fetched"]:
        if home_doc["league"] != away_doc["league"]:
            score -= 5
            notes.append(f"Cross-competition/tier matchup ({home_doc['league']} vs {away_doc['league']}).")
        else:
            notes.append(f"Competition: {league_label} · Venue: {home_doc['venue']}.")
    else:
        notes.append("Partial live club lookup; using available club/fixture details.")

    if h_clean != "BALANCED":
        notes.append(
            f"{h_label} last 5: {h_clean} (GF: {home_doc['goals_for_5']}, GA: {home_doc['goals_against_5']})."
        )
    if a_clean != "BALANCED":
        notes.append(
            f"{a_label} last 5: {a_clean} (GF: {away_doc['goals_for_5']}, GA: {away_doc['goals_against_5']})."
        )

    if h_pts >= 28:
        score += 10
    elif h_pts <= 10 and h_clean != "BALANCED":
        score -= 11
        notes.append(f"{h_label} shows weak recent form ({h_clean}).")

    if a_pts >= 28:
        score += 7
    elif a_pts <= 10 and a_clean != "BALANCED":
        score -= 8
        notes.append(f"{a_label} shows poor recent form ({a_clean}).")

    if home_doc["goals_against_5"] >= 8:
        score -= 6
        notes.append(f"{h_label} has conceded {home_doc['goals_against_5']} goals across recent matches.")
    if away_doc["goals_against_5"] >= 8:
        score -= 5
        notes.append(f"{a_label} has conceded {away_doc['goals_against_5']} goals across recent matches.")

    h_next_count = len(home_doc["next_fixtures"])
    a_next_count = len(away_doc["next_fixtures"])
    if h_next_count >= 3 or a_next_count >= 3:
        score -= 5
        notes.append("Busy upcoming fixture schedule detected—watch for squad rotation.")

    h_inj_list = list(home_doc["injury_flags"])
    a_inj_list = list(away_doc["injury_flags"])
    if (home_injuries_note or "").strip():
        h_inj_list.append(home_injuries_note.strip())
    if (away_injuries_note or "").strip():
        a_inj_list.append(away_injuries_note.strip())

    if h_inj_list:
        score -= min(14, 5 * len(h_inj_list))
        notes.append(f"{h_label} injury/availability alert: " + "; ".join(h_inj_list[:3]))
    if a_inj_list:
        score -= min(12, 5 * len(a_inj_list))
        notes.append(f"{a_label} injury/availability alert: " + "; ".join(a_inj_list[:3]))

    if match_type == "Derby / Rivalry":
        score -= 12
        notes.append("Derby/rivalry fixture: form and hierarchy are less reliable.")
    elif match_type == "Cup / Knockout":
        score -= 8
        notes.append("Cup/knockout context: rotation or late game-state shifts add risk.")

    if volatility == "High":
        score -= 14
        notes.append("High volatility flagged: avoid tight or early/short-window markets.")
    elif volatility == "Medium":
        score -= 6

    score = max(5, min(95, score))

    diff = h_pts - a_pts
    high_injury_load = (len(h_inj_list) + len(a_inj_list)) >= 3

    if volatility == "High" and (match_type == "Derby / Rivalry" or high_injury_load):
        safest_pick = "No Safe Pick — High Volatility / Skip"
        pick_reason = "Elevated volatility combined with rivalry or squad/injury uncertainty makes standard markets risky."
    elif diff >= 12 and h_pts >= 20 and not h_inj_list:
        safest_pick = f"Double Chance: 1X ({h_label} Win or Draw)"
        pick_reason = f"{h_label} holds a clear recent form edge with manageable injury exposure, and the draw is covered."
    elif diff <= -12 and a_pts >= 20 and not a_inj_list:
        safest_pick = f"Double Chance: X2 ({a_label} Win or Draw)"
        pick_reason = f"{a_label} shows stronger recent form with low injury drag, while X2 covers a draw."
    elif (home_doc["goals_for_5"] + away_doc["goals_for_5"]) >= 16 and volatility != "High":
        safest_pick = "Over 1.5 Match Goals"
        pick_reason = "Both sides' recent match profiles point toward scoring activity rather than a tight stalemate."
    elif abs(diff) < 12 and h_pts >= 18 and a_pts >= 18 and volatility != "High":
        safest_pick = "Double Chance: 12 (Either Team to Win)"
        pick_reason = "Both clubs are active in form; 12 covers decisive wins for either side."
    else:
        favored = h_label if diff >= 0 else a_label
        safest_pick = f"Draw No Bet: {favored}"
        pick_reason = f"Close or mixed indicators—Draw No Bet on {favored} refunds stake if level."

    if score >= 70:
        verdict = "Safe Bet — Favorable Match Profile"
    elif score >= 45:
        verdict = "Moderate — Use Protection Market"
    else:
        verdict = "High Risk — Filter Out or Reduce Exposure"

    return {
        "fixture": f"{h_label} vs {a_label}",
        "home_team": h_label,
        "away_team": a_label,
        "league": league_label,
        "venue": home_doc["venue"],
        "home_form": h_clean,
        "away_form": a_clean,
        "home_stats": f"GF {home_doc['goals_for_5']} / GA {home_doc['goals_against_5']}",
        "away_stats": f"GF {away_doc['goals_for_5']} / GA {away_doc['goals_against_5']}",
        "home_next": home_doc["next_fixtures"],
        "away_next": away_doc["next_fixtures"],
        "home_injuries": h_inj_list,
        "away_injuries": a_inj_list,
        "match_type": match_type,
        "volatility": volatility,
        "score": score,
        "verdict": verdict,
        "safest_pick": safest_pick,
        "pick_reason": pick_reason,
        "flags": notes,
    }


@app.route("/", methods=["GET", "POST"])
def index():
    global LAST_ANALYSIS
    form_defaults = {
        "home_team": "",
        "away_team": "",
        "home_form": "",
        "away_form": "",
        "home_injuries": "",
        "away_injuries": "",
        "match_type": "League",
        "volatility": "Low",
    }

    if request.method == "POST":
        home_team = request.form.get("home_team", "").strip() or "Home Team"
        away_team = request.form.get("away_team", "").strip() or "Away Team"
        home_form = request.form.get("home_form", "").strip()
        away_form = request.form.get("away_form", "").strip()
        home_injuries = request.form.get("home_injuries", "").strip()
        away_injuries = request.form.get("away_injuries", "").strip()
        match_type = request.form.get("match_type", "League")
        volatility = request.form.get("volatility", "Low")

        form_defaults = {
            "home_team": home_team,
            "away_team": away_team,
            "home_form": home_form.upper(),
            "away_form": away_form.upper(),
            "home_injuries": home_injuries,
            "away_injuries": away_injuries,
            "match_type": match_type,
            "volatility": volatility,
        }

        LAST_ANALYSIS = analyze_fixture(
            home_team,
            away_team,
            home_form,
            away_form,
            match_type,
            volatility,
            home_injuries,
            away_injuries,
        )
        SAVED_MATCHES.insert(0, LAST_ANALYSIS)
        del SAVED_MATCHES[10:]

    return render_template("index.html", page="analyzer", result=LAST_ANALYSIS, form_data=form_defaults)


@app.route("/safest-pick")
def safest_pick():
    return render_template("safest_pick.html", page="pick", result=LAST_ANALYSIS)


@app.route("/watchlist", methods=["GET", "POST"])
def watchlist():
    if request.method == "POST" and request.form.get("action") == "clear":
        SAVED_MATCHES.clear()
        return redirect(url_for("watchlist"))
    return render_template("watchlist.html", page="watchlist", matches=SAVED_MATCHES)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
