from flask import Flask, render_template, request

app = Flask(__name__)

@app.route("/", methods=["GET", "POST"])
def index():
    result = None
    odds_input = ""
    if request.method == "POST":
        odds_input = request.form.get("odds", "")
        try:
            odds_list = [float(x.strip()) for x in odds_input.split(",") if x.strip()]
            if odds_list:
                total_odds = 1.0
                for o in odds_list:
                    total_odds *= o
                probability = round((1 / total_odds) * 100, 2)
                if probability >= 55:
                    risk = "Low Risk (Safe Bet)"
                elif probability >= 30:
                    risk = "Moderate Risk"
                else:
                    risk = "High Risk — Consider Filtering Selections"
                result = {
                    "total_odds": round(total_odds, 2),
                    "probability": probability,
                    "risk": risk
                }
        except ValueError:
            result = {
                "total_odds": "Invalid input",
                "probability": 0,
                "risk": "Enter valid numeric odds separated by commas."
            }
    return render_template("index.html", result=result, odds_input=odds_input)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
