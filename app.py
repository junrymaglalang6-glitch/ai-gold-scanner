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
            actual_direction TEXT,
            result TEXT
        )
    """)

    conn.commit()
    conn.close()

init_db()

def save_prediction(candle_time, horizon, direction):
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
            (candle_time, horizon, predicted_direction)
            VALUES (?, ?, ?)
        """, (candle_time, horizon, direction))

    conn.commit()
    conn.close()

API_KEY = os.environ.get("TWELVE_DATA_API_KEY")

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
        #rsi { width: 100%; height: 190px; }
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

    <div class="card">
        <h3>RSI 14</h3>
        <div id="rsi"></div>
    </div>

    <div class="card info">
        <p id="candleTime">Last candle: --</p>
        <p id="checkedTime">Page checked: --</p>
        <p id="status">Connecting...</p>
    </div>

<script>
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
            " | EMA50: " + data.ema50 +
            " | RSI: " + data.rsi;
            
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

        Plotly.react("chart", [candle, ema20, ema50], {
            paper_bgcolor: "#1b2738",
            plot_bgcolor: "#1b2738",
            font: {color: "white"},
            xaxis: {rangeslider: {visible: false}, gridcolor: "#344256"},
            yaxis: {gridcolor: "#344256", title: "Price"},
            legend: {orientation: "h"},
            margin: {t: 15, b: 40, l: 50, r: 15}
        }, {responsive: true});

        Plotly.react("rsi", [{
            x: t,
            y: data.candles.map(x => x.rsi),
            type: "scatter",
            mode: "lines",
            name: "RSI 14",
            line: {color: "#c084fc", width: 2}
        }], {
            paper_bgcolor: "#1b2738",
            plot_bgcolor: "#1b2738",
            font: {color: "white"},
            yaxis: {range: [0, 100], gridcolor: "#344256"},
            xaxis: {gridcolor: "#344256"},
            shapes: [
                {type: "line", xref: "paper", x0: 0, x1: 1,
                 y0: 70, y1: 70, line: {color: "#ff5c65", dash: "dash"}},
                {type: "line", xref: "paper", x0: 0, x1: 1,
                 y0: 30, y1: 30, line: {color: "#20d68a", dash: "dash"}}
            ],
            margin: {t: 10, b: 35, l: 40, r: 10}
        }, {responsive: true});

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

        change = df["close"].diff()
        gain = change.clip(lower=0)
        loss = -change.clip(upper=0)
        avg_gain = gain.ewm(alpha=1/14, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1/14, adjust=False).mean()
        rs = avg_gain / avg_loss.replace(0, float("nan"))
        df["rsi"] = 100 - (100 / (1 + rs))
        df["rsi"] = df["rsi"].fillna(50)

        last = df.iloc[-1]

        if last["ema20"] > last["ema50"] and last["rsi"] > 50:
            signal = "BUY"
        elif last["ema20"] < last["ema50"] and last["rsi"] < 50:
            signal = "SELL"
        else:
            signal = "WAIT"
        # Experimental next 3 candle direction estimates
        trend_bias = 1 if last["ema20"] > last["ema50"] else -1 if last["ema20"] < last["ema50"] else 0

        rsi_bias = 1 if last["rsi"] >= 55 else -1 if last["rsi"] <= 45 else 0

        recent_close = df["close"].tail(4)
        momentum_pct = (
            (recent_close.iloc[-1] - recent_close.iloc[0])
            / recent_close.iloc[0]
        ) * 100

        momentum_bias = 1 if momentum_pct > 0.01 else -1 if momentum_pct < -0.01 else 0

        forecast = []

        for horizon, minutes in enumerate([5, 10, 15], start=1):
            momentum_weight = 1 / horizon
            score = (trend_bias * 2) + rsi_bias + (momentum_bias * momentum_weight)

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
                direction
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
                "rsi": round(float(row["rsi"]), 2)
            })

        return jsonify({
            "signal": signal,
            "price": round(float(last["close"]), 3),
            "ema20": round(float(last["ema20"]), 3),
            "ema50": round(float(last["ema50"]), 3),
            "rsi": round(float(last["rsi"]), 2),
            "last_candle_time": last["datetime"].strftime("%Y-%m-%d %H:%M"),
            "candles": candles,
            "forecast": forecast
        })

    except Exception as error:
        return jsonify({"error": str(error)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
