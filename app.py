
import os
import requests
import pandas as pd
from flask import Flask, jsonify, render_template_string

app = Flask(__name__)

API_KEY = os.environ.get("TWELVE_DATA_API_KEY")

HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>AI Gold Scanner</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="refresh" content="300">
    <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
    <style>
        body {
            background:#101827;
            color:white;
            font-family:Arial;
            padding:15px;
        }
        .panel {
            background:#1d293b;
            padding:18px;
            border-radius:12px;
            margin-bottom:15px;
        }
        h1 {color:#f5c542;}
        .signal {font-size:32px;font-weight:bold;}
        #chart {width:100%;height:420px;}
    </style>
</head>
<body>
    <h1>AI GOLD SCANNER</h1>
    <div class="panel">
        <h2>XAU/USD</h2>
        <div id="signal" class="signal">Loading...</div>
        <p id="details">Fetching Gold data...</p>
        <p id="updated"></p>
    </div>
    <div class="panel">
        <div id="chart"></div>
    </div>
    <script>
    async function updateDashboard() {
        try {
            const response = await fetch('/api/scan');
            const d = await response.json();
            if (!response.ok) throw new Error(d.error || 'Data error');

            document.getElementById('signal').textContent = d.signal;
            document.getElementById('details').textContent =
                'Price: ' + d.price + ' | RSI: ' + d.rsi +
                ' | EMA20: ' + d.ema20 + ' | EMA50: ' + d.ema50;
            document.getElementById('updated').textContent =
                'Updated: ' + d.updated;

            const candles = {
                x: d.time,
                open: d.open,
                high: d.high,
                low: d.low,
                close: d.close,
                type: 'candlestick',
                name: 'Gold'
            };
            const ema20 = {
                x: d.time, y: d.ema20_series,
                type: 'scatter', mode: 'lines', name: 'EMA 20'
            };
            const ema50 = {
                x: d.time, y: d.ema50_series,
                type: 'scatter', mode: 'lines', name: 'EMA 50'
            };
            Plotly.react('chart', [candles, ema20, ema50], {
                paper_bgcolor:'#1d293b',
                plot_bgcolor:'#1d293b',
                font:{color:'white'},
                xaxis:{rangeslider:{visible:false}},
                margin:{t:20}
            }, {responsive:true});
        } catch(e) {
            document.getElementById('signal').textContent = 'ERROR';
            document.getElementById('details').textContent = e.message;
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
        return jsonify({"error": "API key is not configured"}), 500

    url = "https://api.twelvedata.com/time_series"
    params = {
        "symbol": "XAU/USD",
        "interval": "5min",
        "outputsize": 100,
        "apikey": API_KEY
    }

    response = requests.get(url, params=params, timeout=30)
    data = response.json()

    if "values" not in data:
        return jsonify({"error": data.get("message", "API error")}), 502

    df = pd.DataFrame(data["values"])
    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col])

    df = df.sort_values("datetime").reset_index(drop=True)
    df = df.iloc[:-1].copy()

    if len(df) < 60:
        return jsonify({"error": "Not enough candle data"}), 502

    df["EMA20"] = df["close"].ewm(span=20, adjust=False).mean()
    df["EMA50"] = df["close"].ewm(span=50, adjust=False).mean()

    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    df["RSI"] = 100 - (100 / (1 + rs))

    last = df.iloc[-1]
    bullish = (
        last["EMA20"] > last["EMA50"]
        and last["RSI"] > 50
    )
    bearish = (
        last["EMA20"] < last["EMA50"]
        and last["RSI"] < 50
    )

    signal = "BUY" if bullish else "SELL" if bearish else "WAIT"

    return jsonify({
        "signal": signal,
        "price": round(float(last["close"]), 3),
        "rsi": round(float(last["RSI"]), 2),
        "ema20": round(float(last["EMA20"]), 3),
        "ema50": round(float(last["EMA50"]), 3),
        "time": df["datetime"].tolist(),
        "open": df["open"].tolist(),
        "high": df["high"].tolist(),
        "low": df["low"].tolist(),
        "close": df["close"].tolist(),
        "ema20_series": df["EMA20"].tolist(),
        "ema50_series": df["EMA50"].tolist(),
        "updated": str(last["datetime"])
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
  
