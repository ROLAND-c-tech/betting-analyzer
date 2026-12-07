from flask import Flask, render_template, request

app = Flask(__name__)


def analyze_selections(code, stake, bonus_pct, legs):
    combined_odds = 1.0
    implied_probs = []
    leg_details = []

    for leg in legs:
        odds = float(leg["odds"])
        est_prob = float(leg["est_prob"]) / 100.0 if leg["est_prob"] else None
        implied_p = 1.0 / odds
        implied_probs.append(implied_p)
        combined_odds *= odds

        edge_pct = ((est_prob - implied_p) * 100.0) if est_prob is not None else None
        leg_details.append({
            "match": leg["match"],
            "market": leg["market"],
            "odds": odds,
            "implied_prob": round(implied_p * 100, 1),
            "edge_pct": round(edge_pct, 1) if edge_pct is not None else None,
        })

    bonus_multiplier = 1.0 + (float(bonus_pct) / 100.0)
    effective_odds = combined_odds * bonus_multiplier
    potential_return = float(stake) * effective_odds

    naive_win_prob = 1.0
    for p in implied_probs:
        naive_win_prob *= p

    all_have_est = all(leg["est_prob"] for leg in legs)
    true_win_prob = None
    ev_amount = None
    if all_have_est:
        true_win_prob = 1.0
        for leg in legs:
            true_win_prob *= float(leg["est_prob"]) / 100.0
        ev_amount = (true_win_prob * potential_return) - float(stake)

    return {
        "code": code or "CUSTOM-SLIP",
        "num_legs": len(legs),
        "stake": round(float(stake), 2),
        "combined_odds": round(combined_odds, 2),
        "effective_odds": round(effective_odds, 2),
        "potential_return": round(potential_return, 2),
        "implied_hit_prob": round(naive_win_prob * 100, 2),
        "true_hit_prob": round(true_win_prob * 100, 2) if true_win_prob is not None else None,
        "ev_amount": round(ev_amount, 2) if ev_amount is not None else None,
        "legs": leg_details,
    }


@app.route("/", methods=["GET", "POST"])
def index():
    report = None
    error = None

    if request.method == "POST":
        try:
            code = request.form.get("code", "").strip()
            stake = float(request.form.get("stake", 0))
            bonus = float(request.form.get("bonus", 0))

            matches = request.form.getlist("match[]")
            markets = request.form.getlist("market[]")
            odds_list = request.form.getlist("odds[]")
            est_probs = request.form.getlist("est_prob[]")

            legs = []
            for m, mk, o, ep in zip(matches, markets, odds_list, est_probs):
                if m.strip() and o.strip():
                    if float(o) <= 1.0:
                        raise ValueError("Odds must be greater than 1.00")
                    legs.append({
                        "match": m.strip(),
                        "market": mk.strip() or "Selection",
                        "odds": o.strip(),
                        "est_prob": ep.strip(),
                    })

            if not legs:
                raise ValueError("Please add at least one match with valid odds.")

            report = analyze_selections(code, stake, bonus, legs)
        except Exception as e:
            error = str(e)

    return render_template("index.html", report=report, error=error)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
