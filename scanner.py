
import json
import math
import urllib.request
import urllib.parse
from datetime import datetime, timezone

API = "https://stockchartbd.com/api/v1.php"
MAX_STOCKS = 90
HISTORY_DAYS = 100

def get_api(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "DSE-Swing-Scanner/1.0"}
    )
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))

def sma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period

def ema_series(values, period):
    if len(values) < period:
        return []
    multiplier = 2 / (period + 1)
    result = [sum(values[:period]) / period]
    for value in values[period:]:
        result.append((value - result[-1]) * multiplier + result[-1])
    return result

def rsi(values, period=14):
    if len(values) <= period:
        return None
    changes = [values[i] - values[i-1] for i in range(1, len(values))]
    gains = [max(x, 0) for x in changes]
    losses = [max(-x, 0) for x in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(changes)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def macd(values):
    fast = ema_series(values, 12)
    slow = ema_series(values, 26)
    if not fast or not slow:
        return None, None
    offset = len(values) - len(fast)
    macd_values = [
        fast[i] - slow[i - offset]
        for i in range(offset, len(values))
    ]
    signal = ema_series(macd_values, 9)
    if not signal:
        return macd_values[-1], None
    return macd_values[-1], signal[-1]

def atr(history, period=14):
    if len(history) <= period:
        return None
    trs = []
    for i in range(1, len(history)):
        current = history[i]
        previous_close = float(history[i-1]["C"])
        high = float(current["H"])
        low = float(current["L"])
        trs.append(max(
            high - low,
            abs(high - previous_close),
            abs(low - previous_close)
        ))
    return sum(trs[-period:]) / period

def get_field(row, *names):
    for name in names:
        if name in row and row[name] is not None:
            return row[name]
    return None

def is_equity(company):
    symbol = str(company.get("symbol", "")).upper()
    name = str(company.get("name", "")).lower()
    sector = str(company.get("sector", "")).lower()

    excluded_symbols = {"DSEX", "DSES", "DS30", "CDSET"}
    if symbol in excluded_symbols:
        return False
    if "mutual fund" in sector or "mutual fund" in name:
        return False
    if "fund" in name and "insurance" not in name:
        return False
    if not symbol:
        return False
    return True

def analyze(symbol):
    data = get_api({
        "endpoint": "history",
        "symbol": symbol,
        "limit": HISTORY_DAYS
    })

    if not data.get("ok"):
        return None, "History API returned ok=false"

    rows = data.get("history", [])
    if len(rows) < 60:
        return None, "Insufficient history"

    rows = sorted(rows, key=lambda x: x.get("date", ""))
    try:
        closes = [float(x["C"]) for x in rows]
        volumes = [float(x["V"]) for x in rows]
        latest = rows[-1]
        close = closes[-1]
        ema20_values = ema_series(closes, 20)
        ema50_values = ema_series(closes, 50)
        macd_value, signal_value = macd(closes)
        current_rsi = rsi(closes)
        current_atr = atr(rows)
        avg_volume = sma(volumes[:-1], 20)
        volume_ratio = (
            volumes[-1] / avg_volume
            if avg_volume and avg_volume > 0 else None
        )

        if None in (current_rsi, current_atr) or not ema20_values or not ema50_values:
            return None, "Indicator calculation incomplete"

        ema20 = ema20_values[-1]
        ema50 = ema50_values[-1]

        conditions = {
            "close_above_ema20": close > ema20,
            "ema20_above_ema50": ema20 > ema50,
            "rsi_50_to_70": 50 <= current_rsi <= 70,
            "macd_bullish": (
                macd_value is not None and
                signal_value is not None and
                macd_value > signal_value
            ),
            "volume_above_average": (
                volume_ratio is not None and volume_ratio >= 1.5
            )
        }

        score = sum(conditions.values())

        return {
            "symbol": symbol,
            "date": latest.get("date"),
            "close": close,
            "volume": int(volumes[-1]),
            "ema20": round(ema20, 2),
            "ema50": round(ema50, 2),
            "rsi14": round(current_rsi, 2),
            "macd": round(macd_value, 4),
            "macd_signal": round(signal_value, 4),
            "atr14": round(current_atr, 2),
            "volume_ratio": (
                round(volume_ratio, 2) if volume_ratio is not None else None
            ),
            "score": score,
            "conditions": conditions,
            "status": "PRELIMINARY WATCHLIST" if score >= 4 else "NOT SHORTLISTED"
        }, None

    except (KeyError, TypeError, ValueError, ZeroDivisionError) as error:
        return None, "Invalid history data: " + str(error)

def main():
    print("DSE SWING SCANNER - SCREENING ENGINE")
    print("Run time UTC:", datetime.now(timezone.utc).isoformat())

    companies_data = get_api({"endpoint": "companies"})
    if not companies_data.get("ok"):
        raise RuntimeError("Companies API failed")

    companies = companies_data.get("companies", [])
    equities = [c for c in companies if is_equity(c)]
    equities.sort(key=lambda c: str(c.get("symbol", "")))

    batch = equities[:MAX_STOCKS]
    print("Companies returned:", len(companies))
    print("Possible equity instruments:", len(equities))
    print("History batch size:", len(batch))

    results = []
    errors = []

    for number, company in enumerate(batch, start=1):
        symbol = company["symbol"]
        try:
            result, error = analyze(symbol)
            if result:
                results.append(result)
                print(number, symbol, "score:", result["score"])
            else:
                errors.append({"symbol": symbol, "error": error})
                print(number, symbol, "SKIPPED:", error)
        except Exception as error:
            errors.append({"symbol": symbol, "error": str(error)})
            print(number, symbol, "ERROR:", str(error))

    results.sort(key=lambda x: x["score"], reverse=True)
    watchlist = [
        item for item in results
        if item["status"] == "PRELIMINARY WATCHLIST"
    ]

    report = {
        "run_time_utc": datetime.now(timezone.utc).isoformat(),
        "source": "StockChartBD API; data republished from dsebd.org",
        "companies_returned": len(companies),
        "possible_equities": len(equities),
        "batch_scanned": len(batch),
        "successful_histories": len(results),
        "failed_histories": len(errors),
        "watchlist_count": len(watchlist),
        "watchlist": watchlist,
        "all_results": results,
        "errors": errors,
        "warning": (
            "Preliminary technical screening only. "
            "Not a buy signal or entry approval. "
            "Quote, market depth, time & sales, disclosures, "
            "record date, fundamentals and Shariah checks are not verified."
        )
    }

    with open("report.json", "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)

    with open("report.md", "w", encoding="utf-8") as file:
        file.write("# DSE Swing Scanner Report\n\n")
        file.write(f"- Run UTC: {report['run_time_utc']}\n")
        file.write(f"- Companies: {len(companies)}\n")
        file.write(f"- Possible equities: {len(equities)}\n")
        file.write(f"- Scanned this run: {len(batch)}\n")
        file.write(f"- Successful histories: {len(results)}\n")
        file.write(f"- Failed histories: {len(errors)}\n\n")
        file.write("## Preliminary Watchlist\n\n")
        file.write("| Symbol | Date | Close | RSI | EMA20 | EMA50 | Volume ratio | Score |\n")
        file.write("|---|---|---:|---:|---:|---:|---:|---:|\n")
        for item in watchlist:
            file.write(
                f"| {item['symbol']} | {item['date']} | {item['close']} "
                f"| {item['rsi14']} | {item['ema20']} | {item['ema50']} "
                f"| {item['volume_ratio']} | {item['score']}/5 |\n"
            )
        file.write("\n**Important:** Preliminary screening only. No entry is approved.\n")

    print("\nSCREENING FINISHED")
    print("Successful histories:", len(results))
    print("Preliminary watchlist:", len(watchlist))
    print("Failed histories:", len(errors))
    print("Saved: report.json and report.md")

if __name__ == "__main__":
    main()
