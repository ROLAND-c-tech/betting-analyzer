from flask import Flask, render_template, request

app = Flask(__name__)

@app.route("/", methods=["GET", "POST"])
def index():
    result = None
    form_data = {
        "home_team": "",
        "away_team": "",
        "market": "Double Chance (1X / X2)",
        "home_form": "WDWWL",
        "away_form": "LDLLW",
        "match_type": "League",
        "early_draw_risk": "Low"
    }

    if request.method == "POST":
        form_data = {
            "home_team": request.form.get("home_team", "").strip() or "Home Team",
            "away_team": request.form.get("away_team", "").strip() or "Away Team",
            "market": request.form.get("market", "Double Chance (1X / X2)"),
            "home_form": request.form.get("home_form", "").strip().upper(),
            "away_form": request.form.get("away_form", "").strip().upper(),
            "match_type": request.form.get("match_type", "League"),
            "early_draw_risk": request.form.get("early_draw_risk", "Low")
        }

        score = 60
        flags = []

        # Evaluate recent form strings (W = 8, D = 3, L = 0 over last 5)
        h_points = sum(8 if c == "W" else 3 if c == "D" else 0 for c in form_data["home_form"][-5:])
        a_points = sum(8 if c == "W" else 3 if c == "D" else 0 for c in form_data["away_form"][-5:])

        if h_points >= 28:
            score += 12
        elif h_points <= 10:
            score -= 12
            flags.append(f"{form_data['home_team']} has weak recent form.")

        if a_points >= 28:
            score += 8
        elif a_points <= 10:
            score -= 8
            flags.append(f"{form_data['away_team']} has poor recent form.")

        # Market volatility adjustment
        market_adjustments = {
            "Double Chance (1X / X2)": 12,
            "Over/Under Goals": 2,
            "1X2 Straight Win": -8,
            "10-Min Draw / Early Market": -16
        }
        score += market_adjustments.get(form_data["market"], 0)

        if form_data["market"] == "1X2 Straight Win":
            flags.append("Straight 1X2 carries higher upset/draw exposure than Double Chance.")
        elif form_data["market"] == "10-Min Draw / Early Market":
            flags.append("Short-window / early markets are highly volatile and prone to sudden swings.")

        # Fixture type volatility
        if form_data["match_type"] == "Derby / Rivalry":
            score -= 12
            flags.append("Derby/rivalry matches often defy form and carry extra card/goal volatility.")
        elif form_data["match_type"] == "Cup / Knockout":
            score -= 8
            flags.append("Cup/knockout ties can bring rotation or late tactical shifts.")

        # Explicit early/volatility risk toggle
        if form_data["early_draw_risk"] == "High":
            score -= 14
            flags.append("High early/volatility risk flagged for this fixture.")
        elif form_data["early_draw_risk"] == "Medium":
            score -= 6

        score = max(5, min(95, score))

        if score >= 70:
            verdict = "Safe Bet — Favorable Match Profile"
        elif score >= 45:
            verdict = "Moderate — Proceed With Caution"
        else:
            verdict = "High Risk — Skip or Filter Out"

        if not flags:
            flags.append("No major volatility warnings detected from your inputs.")

        result = {
            "fixture": f"{form_data['home_team']} vs {form_data['away_team']}",
            "market": form_data["market"],
            "score": score,
            "verdict": verdict,
            "flags": flags
        }

    return render_template("index.html", result=result, form_data=form_data)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
