import os
import requests
import pandas as pd
import sqlite3
from flask import Flask, jsonify, render_template_string

app = Flask(__name__)

DB_NAME = "predictions.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candle_time TEXT,
            horizon INTEGER,
            predicted_direction TEXT,
            reference_price REAL,
            actual_direction TEXT,
            result TEXT
        )
    """)

    # Add reference_price to an existing database if needed
    cursor.execute("PRAGMA table_info(predictions)")
    columns = [row[1] for row in cursor.fetchall()]

    if "reference_price" not in columns:
        cursor.execute("""
            ALTER TABLE predictions
            ADD COLUMN reference_price REAL
        """)

    conn.commit()
    conn.close()

init_db()

def save_prediction(candle_time, horizon, direction, reference_price):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id FROM predictions
        WHERE candle_time = ? AND horizon = ?
        LIMIT 1
    """, (candle_time, horizon))

    if cursor.fetchone() is None:
        cursor.execute("""
            INSERT INTO predictions
            (candle_time, horizon, predicted_direction, reference_price)
            VALUES (?, ?, ?, ?)
        """, (candle_time, horizon, direction, reference_price))

    conn.commit()
    conn.close()

API_KEY = os.environ.get("TWELVE_DATA_API_KEY")

def update_prediction_results(df):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, candle_time, horizon,
               predicted_direction, reference_price
        FROM predictions
        WHERE result IS NULL
    """)

    pending = cursor.fetchall()

    for row in pending:
        prediction_id, candle_time, horizon, predicted, reference_price = row

        if reference_price is None:
            continue

        target_time = (
            pd.to_datetime(candle_time)
            + pd.Timedelta(minutes=int(horizon) * 5)
        )

        future_candles = df[df["datetime"] >= target_time]

        if future_candles.empty:
            continue

        actual_price = float(future_candles.iloc[0]["close"])

        change_pct = (
            (actual_price - reference_price) / reference_price
        ) * 100

        if change_pct > 0.02:
            actual_direction = "BULLISH"
        elif change_pct < -0.02:
            actual_direction = "BEARISH"
        else:
            actual_direction = "SIDEWAYS"

        result = (
            "CORRECT"
            if predicted == actual_direction
            else "INCORRECT"
        )

        cursor.execute("""
            UPDATE predictions
            SET actual_direction = ?, result = ?
            WHERE id = ?
        """, (actual_direction, result, prediction_id))

    conn.commit()
    conn.close()

HTML = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>AI Gold Scanner</title>
    <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
    <style>
        body {
            margin: 0;
            padding: 18px;
            background: #101827;
            color: white;
            font-family: Arial, sans-serif;
        }
        h1 { color: #f5c542; }
        .card {
            background: #1b2738;
            padding: 16px;
            margin: 12px 0;
            border-radius: 12px;
        }
        .signal {
            font-size: 30px;
            font-weight: bold;
        }
        .green { color: #20d68a; }
        .red { color: #ff5c65; }
        .yellow { color: #f5c542; }
        .info { color: #bdc9d8; font-size: 14px; }
        #chart { width: 100%; height: 470px; }
        .forecast-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
}

.forecast-item {
    background: #243449;
    padding: 12px;
    border-radius: 10px;
    text-align: center;
}

@media (max-width: 520px) {
    .forecast-grid {
        grid-template-columns: 1fr;
    }
}
    </style>
</head>
<body>
    <h1>🏆 AI GOLD SCANNER</h1>
    <p class="info">XAU/USD | 5-minute candles</p>

    <div class="card">
        <div class="info">CURRENT SCANNER SIGNAL</div>
        <div id="signal" class="signal yellow">Loading...</div>
        <p id="price">Price: --</p>
        <p id="details" class="info">Waiting for market data...</p>
    </div>

      <div class="card">
        <h3>Next 3 Candle Estimates</h3>
        <p class="info">
            Experimental direction estimates for the next three 5-minute candles. Not guaranteed predictions.
        </p>
        <div id="forecast" class="forecast-grid">
            <div class="forecast-item">Loading...</div>
        </div>
    </div>

    <div class="card">
        <h3>Gold Candlestick Chart</h3>
        <div id="chart"></div>
    </div>

    <div class="card info">
        <p id="candleTime">Last candle: --</p>
        <p id="checkedTime">Page checked: --</p>
        <p id="status">Connecting...</p>
    </div>

    <div class="card">
    <h3>Prediction Accuracy Tracker</h3>
    <p class="info">Completed forecast results</p>

    <p id="totalPredictions">Total Predictions: 0</p>
    <p id="correctPredictions" class="green">Correct: 0</p>
    <p id="incorrectPredictions" class="red">Incorrect: 0</p>

    <h2 id="accuracyRate" style="color:#f5c542;">
        Accuracy: 0%
    </h2>
</div>

<script>

async function updateAccuracy() {
    try {
        const response = await fetch("/api/accuracy");
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Accuracy unavailable");
        }

        document.getElementById("totalPredictions").innerText =
            "Total Predictions: " + data.total;

        document.getElementById("correctPredictions").innerText =
            "Correct: " + data.correct;

        document.getElementById("incorrectPredictions").innerText =
            "Incorrect: " + data.incorrect;

        document.getElementById("accuracyRate").innerText =
            "Accuracy: " + data.accuracy + "%";

    } catch (error) {
        console.error("Accuracy error:", error);
    }
}

async function updateDashboard() {
    document.getElementById("status").innerText = "Updating data...";

    try {
        const response = await fetch("/api/scan");
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Could not load data");
        }

        const signal = document.getElementById("signal");
        signal.innerText = data.signal;
        signal.className = "signal " +
            (data.signal === "BUY" ? "green" :
             data.signal === "SELL" ? "red" : "yellow");

        document.getElementById("price").innerText =
            "Latest price: " + data.price;

        document.getElementById("details").innerText =
            "EMA20: " + data.ema20 +
            " | EMA50: " + data.ema50;
            
            document.getElementById("forecast").innerHTML =
            data.forecast.map(item => {
                const colorClass =
                    item.direction === "BULLISH" ? "green" :
                    item.direction === "BEARISH" ? "red" : "yellow";

                return `
                    <div class="forecast-item">
                        <div class="info">NEXT ${item.minutes} MIN</div>
                        <div class="${colorClass}" style="font-size:20px;font-weight:bold;">
                            ${item.direction}
                        </div>
                        <div class="info">Strength: ${item.strength}</div>
                    </div>
                `;
            }).join("");

        document.getElementById("candleTime").innerText =
            "Last candle: " + data.last_candle_time;

        document.getElementById("checkedTime").innerText =
            "Page checked: " + new Date().toLocaleString();

        document.getElementById("status").innerText =
            "Data updated successfully";

        const t = data.candles.map(x => x.time);

        const candle = {
            x: t,
            open: data.candles.map(x => x.open),
            high: data.candles.map(x => x.high),
            low: data.candles.map(x => x.low),
            close: data.candles.map(x => x.close),
            type: "candlestick",
            name: "XAU/USD",
            increasing: {line: {color: "#20d68a"}},
            decreasing: {line: {color: "#ff5c65"}}
        };

        const ema20 = {
            x: t,
            y: data.candles.map(x => x.ema20),
            type: "scatter",
            mode: "lines",
            name: "EMA 20",
            line: {color: "#f5c542", width: 2}
        };

        const ema50 = {
            x: t,
            y: data.candles.map(x => x.ema50),
            type: "scatter",
            mode: "lines",
            name: "EMA 50",
            line: {color: "#4da3ff", width: 2}
        };

        const bbUpper = {
            x: t,
            y: data.candles.map(x => x.bb_upper),
            type: "scatter",
            mode: "lines",
            name: "BB Upper",
            line: {color: "#a78bfa", width: 1, dash: "dash"}
        };

        const bbMiddle = {
            x: t,
            y: data.candles.map(x => x.bb_middle),
            type: "scatter",
            mode: "lines",
            name: "BB Middle",
            line: {color: "#a78bfa", width: 1}
        };

        const bbLower = {
            x: t,
            y: data.candles.map(x => x.bb_lower),
            type: "scatter",
            mode: "lines",
            name: "BB Lower",
            line: {color: "#a78bfa", width: 1, dash: "dash"}
        };

        const fractalHigh = {
            x: data.candles
                .filter(x => x.fractal_high !== null)
                .map(x => x.time),
            y: data.candles
                .filter(x => x.fractal_high !== null)
                .map(x => x.fractal_high),
            type: "scatter",
            mode: "markers",
            name: "Bearish Fractal",
            marker: {
                color: "#ff4d4d",
                size: 11,
                symbol: "triangle-down"
            }
        };

        const fractalLow = {
            x: data.candles
                .filter(x => x.fractal_low !== null)
                .map(x => x.time),
            y: data.candles
                .filter(x => x.fractal_low !== null)
                .map(x => x.fractal_low),
            type: "scatter",
            mode: "markers",
            name: "Bullish Fractal",
            marker: {
                color: "#00e676",
                size: 11,
                symbol: "triangle-up"
            }
        };

        Plotly.react("chart", [
            candle,
            ema20,
            ema50,
            bbUpper,
            bbMiddle,
            bbLower,
            fractalHigh,
            fractalLow
        ], {
            paper_bgcolor: "#1b2738",
            plot_bgcolor: "#1b2738",
            font: {color: "white"},
            xaxis: {rangeslider: {visible: false}, gridcolor: "#344256"},
            yaxis: {gridcolor: "#344256", title: "Price"},
            legend: {orientation: "h"},
            margin: {t: 15, b: 40, l: 50, r: 15}
        }, {responsive: true});

        await updateAccuracy();

    } catch (error) {
        document.getElementById("status").innerText =
            "Error: " + error.message;
    }
}

updateDashboard();
setInterval(updateDashboard, 300000);
</script>
</body>
</html>
"""


@app.route("/")
def home():
    return render_template_string(HTML)
    
@app.route("/api/accuracy")
def accuracy():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN result = 'CORRECT' THEN 1 ELSE 0 END),
            SUM(CASE WHEN result = 'INCORRECT' THEN 1 ELSE 0 END)
        FROM predictions
        WHERE result IS NOT NULL
    """)

    row = cursor.fetchone()
    conn.close()

    total = row[0] or 0
    correct = row[1] or 0
    incorrect = row[2] or 0

    accuracy_rate = (
        round((correct / total) * 100, 2)
        if total > 0 else 0
    )

    return jsonify({
        "total": total,
        "correct": correct,
        "incorrect": incorrect,
        "accuracy": accuracy_rate
    })

@app.route("/api/scan")
def scan():
    if not API_KEY:
        return jsonify({"error": "API key is missing"}), 500

    url = "https://api.twelvedata.com/time_series"
    params = {
        "symbol": "XAU/USD",
        "interval": "5min",
        "outputsize": 100,
        "apikey": API_KEY
    }

    try:
        response = requests.get(url, params=params, timeout=20)
        result = response.json()

        if "values" not in result:
            return jsonify({
                "error": result.get("message", "Market data unavailable")
            }), 502

        df = pd.DataFrame(result["values"])
        df["datetime"] = pd.to_datetime(df["datetime"])
        df = df.sort_values("datetime").reset_index(drop=True)

        for col in ["open", "high", "low", "close"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        df = df.dropna().reset_index(drop=True)

        # Exclude the currently forming 5-minute candle
        if len(df) > 1:
            df = df.iloc[:-1].copy()

        df["ema20"] = df["close"].ewm(span=20, adjust=False).mean()
        df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()

        # Williams Fractals - Period 7
        period = 7

        df["fractal_high"] = float("nan")
        df["fractal_low"] = float("nan")

        for i in range(period, len(df) - period):
            current_high = df["high"].iloc[i]
            current_low = df["low"].iloc[i]

            previous_highs = df["high"].iloc[i-period:i]
            next_highs = df["high"].iloc[i+1:i+period+1]

            previous_lows = df["low"].iloc[i-period:i]
            next_lows = df["low"].iloc[i+1:i+period+1]

            if current_high > previous_highs.max() and current_high > next_highs.max():
                df.loc[i, "fractal_high"] = current_high

            if current_low < previous_lows.min() and current_low < next_lows.min():
                df.loc[i, "fractal_low"] = current_low

        # Bollinger Bands: Length 30, Standard Deviation 2
        df["bb_middle"] = df["close"].rolling(window=30).mean()
        bb_std = df["close"].rolling(window=30).std()

        df["bb_upper"] = df["bb_middle"] + (2 * bb_std)
        df["bb_lower"] = df["bb_middle"] - (2 * bb_std)

        last = df.iloc[-1]

        # Check completed prediction outcomes
        update_prediction_results(df)

        # Find the latest confirmed bullish and bearish fractals
        recent_fractals = df.tail(20)

        latest_bullish_idx = recent_fractals["fractal_low"].last_valid_index()
        latest_bearish_idx = recent_fractals["fractal_high"].last_valid_index()
        
        # EMA + Fractal confirmation
        if (
            last["ema20"] > last["ema50"]
            and latest_bullish_idx is not None
            and (latest_bearish_idx is None or latest_bullish_idx > latest_bearish_idx)
        ):
            signal = "BUY"

        elif (
            last["ema20"] < last["ema50"]
            and latest_bearish_idx is not None
            and (latest_bullish_idx is None or latest_bearish_idx > latest_bullish_idx)
        ):
            signal = "SELL"

        else:
            signal = "WAIT"
        # Experimental next 3 candle direction estimates
        trend_bias = 1 if last["ema20"] > last["ema50"] else -1 if last["ema20"] < last["ema50"] else 0

        recent_close = df["close"].tail(4)
        momentum_pct = (
            (recent_close.iloc[-1] - recent_close.iloc[0])
            / recent_close.iloc[0]
        ) * 100

        momentum_bias = 1 if momentum_pct > 0.01 else -1 if momentum_pct < -0.01 else 0

        forecast = []

        for horizon, minutes in enumerate([5, 10, 15], start=1):
            momentum_weight = 1 / horizon
            score = (trend_bias * 2) + (momentum_bias * momentum_weight)

            if score >= 2:
                direction = "BULLISH"
            elif score <= -2:
                direction = "BEARISH"
            else:
                direction = "SIDEWAYS"

            strength = "HIGH" if abs(score) >= 3 else "MODERATE" if abs(score) >= 2 else "LOW"

            forecast.append({
                "candle": horizon,
                "minutes": minutes,
                "direction": direction,
                "strength": strength
            })

            save_prediction(
                last["datetime"].strftime("%Y-%m-%d %H:%M"),
                horizon,
                direction,
                float(last["close"])
            )
            
        candles = []
        for _, row in df.iterrows():
            candles.append({
                "time": row["datetime"].strftime("%Y-%m-%d %H:%M"),
                "open": round(float(row["open"]), 3),
                "high": round(float(row["high"]), 3),
                "low": round(float(row["low"]), 3),
                "close": round(float(row["close"]), 3),
                "ema20": round(float(row["ema20"]), 3),
                "ema50": round(float(row["ema50"]), 3),

                "bb_middle": None if pd.isna(row["bb_middle"]) else round(float(row["bb_middle"]), 3),
                "bb_upper": None if pd.isna(row["bb_upper"]) else round(float(row["bb_upper"]), 3),
                "bb_lower": None if pd.isna(row["bb_lower"]) else round(float(row["bb_lower"]), 3),

                "fractal_high": None if pd.isna(row["fractal_high"]) else round(float(row["fractal_high"]), 3),
                "fractal_low": None if pd.isna(row["fractal_low"]) else round(float(row["fractal_low"]), 3),
            })
        return jsonify({
            "signal": signal,
            "price": round(float(last["close"]), 3),
            "ema20": round(float(last["ema20"]), 3),
            "ema50": round(float(last["ema50"]), 3),
            "last_candle_time": last["datetime"].strftime("%Y-%m-%d %H:%M"),
            "candles": candles,
            "forecast": forecast
        })

    except Exception as error:
        return jsonify({"error": str(error)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
