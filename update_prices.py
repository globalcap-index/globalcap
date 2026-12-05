import json
import re
import time
from datetime import datetime, timezone
import pandas as pd
import yfinance as yf

HTML_PATH = "index.html"

SUFFIX_CCY = {
    ".TW": "TWD", ".TWO": "TWD", ".T": "JPY", ".KS": "KRW", ".HK": "HKD",
    ".SS": "CNY", ".SZ": "CNY", ".NS": "INR", ".BO": "INR", ".L": "GBP",
    ".DE": "EUR", ".F": "EUR", ".PA": "EUR", ".AS": "EUR", ".MI": "EUR",
    ".MC": "EUR", ".HE": "EUR", ".VI": "EUR", ".IR": "EUR", ".SW": "CHF",
    ".ST": "SEK", ".CO": "DKK", ".OL": "NOK", ".AX": "AUD", ".TO": "CAD",
    ".SR": "SAR", ".AE": "AED", ".SI": "SGD", ".SA": "BRL", ".MX": "MXN",
    ".JO": "ZAR", ".BK": "THB", ".JK": "IDR", ".WA": "PLN", ".TA": "ILS",
    ".QA": "QAR", ".KW": "KWD", ".PR": "CZK", ".VN": "VND", ".ME": "RUB",
}


def load_bundle_from_html(html: str):
    marker = "const BUNDLE = "
    idx = html.find(marker)
    if idx == -1:
        raise RuntimeError("Could not find 'const BUNDLE = ' in index.html")
    json_start = idx + len(marker)
    decoder = json.JSONDecoder()
    bundle, rel_end = decoder.raw_decode(html[json_start:])
    json_end = json_start + rel_end
    return bundle, json_start, json_end


def extract_close_series_map(raw, batch):
    result = {}
    if raw is None or raw.empty:
        return result

    close = raw
    if isinstance(raw.columns, pd.MultiIndex):
        lvl0 = raw.columns.get_level_values(0)
        lvl1 = raw.columns.get_level_values(1)
        if "Close" in lvl0:
            close = raw["Close"]
        elif "Close" in lvl1:
            close = raw.xs("Close", axis=1, level=1)
    elif "Close" in raw.columns:
        close = raw["Close"]

    if isinstance(close, pd.Series):
        if len(batch) == 1:
            result[batch[0]] = close.dropna()
        return result

    for tk in batch:
        if tk in close.columns:
            col = close[tk]
            if isinstance(col, pd.DataFrame):
                col = col.iloc[:, 0]
            result[tk] = col.dropna()
    return result


def get_fx_to_usd():
    rates = {"USD": 1.0}
    pairs = {ccy: f"{ccy}=X" for ccy in sorted(set(SUFFIX_CCY.values()))}
    syms = list(pairs.values())
    try:
        raw = yf.download(syms, period="5d", progress=False, auto_adjust=False, threads=True)
        smap = extract_close_series_map(raw, syms)
        for ccy, sym in pairs.items():
            s = smap.get(sym)
            if s is not None and len(s) > 0:
                val = float(s.iloc[-1])
                if val > 0:
                    rates[ccy] = 1.0 / val
    except Exception as e:
        print("FX fetch warning:", e)
    print(f"Loaded FX rates for {len(rates)} currencies")
    return rates


def get_ccy(ticker: str) -> str:
    for suf, ccy in SUFFIX_CCY.items():
        if ticker.endswith(suf):
            return ccy
    return "USD"


def main():
    with open(HTML_PATH, "r", encoding="utf-8") as f:
        html = f.read()

    bundle, json_start, json_end = load_bundle_from_html(html)
    companies = bundle.get("companies", [])
    print(f"Loaded {len(companies)} companies from {HTML_PATH}")

    fx = get_fx_to_usd()
    tickers = [c[3] for c in companies]
    latest_map = {}

    batch_size = 50
    for i in range(0, len(tickers), batch_size):
        batch = tickers[i:i + batch_size]
        try:
            raw = yf.download(batch, period="5d", progress=False, auto_adjust=False, threads=True)
            smap = extract_close_series_map(raw, batch)
            for tk, s in smap.items():
                if len(s) >= 2:
                    prev_p, last_p = float(s.iloc[-2]), float(s.iloc[-1])
                    if prev_p > 0 and last_p > 0:
                        latest_map[tk] = (prev_p, last_p)
        except Exception as e:
            print(f"Batch {i}-{i + len(batch)} warning: {e}")
        time.sleep(0.8)

    updated = 0
    for c in companies:
        tk = c[3]
        if tk not in latest_map:
            continue
        prev_p, last_p = latest_map[tk]
        chg_pct = round((last_p - prev_p) / prev_p * 100.0, 2)
        c[6] = chg_pct

        rate = fx.get(get_ccy(tk))
        if rate:
            price_usd = last_p * rate
            if tk.endswith(".L"):
                price_usd /= 100.0
            old_p = float(c[5]) if c[5] else 0.0
            if old_p > 0:
                ratio = price_usd / old_p
                if 0.45 < ratio < 2.2:
                    c[4] = round(float(c[4]) * ratio, 2)
                    c[5] = round(price_usd, 2)
                    updated += 1

    companies.sort(key=lambda x: -float(x[4]))
    for idx, c in enumerate(companies, 1):
        c[0] = idx

    new_json = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    html = html[:json_start] + new_json + html[json_end:]

    now_utc = datetime.now(timezone.utc)
    date_str = now_utc.strftime("%Y-%m-%d")
    stamp = now_utc.strftime("%Y-%m-%d %H:%M UTC")

    html = re.sub(
        r'(<span id="last-updated-tag">)(.*?)(</span>)',
        rf"\g<1>{date_str}\g<3>",
        html,
    )
    html = re.sub(r"<!-- LAST_AUTO_UPDATE:.*?-->\s*", "", html)
    html = html.replace("</body>", f"<!-- LAST_AUTO_UPDATE: {stamp} -->\n</body>")

    with open(HTML_PATH, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Success: updated {updated}/{len(companies)} companies at {stamp}")


if __name__ == "__main__":
    main()

SUFFIX_CCY = {
    ".TW": "TWD", ".TWO": "TWD", ".T": "JPY", ".KS": "KRW", ".HK": "HKD",
    ".SS": "CNY", ".SZ": "CNY", ".NS": "INR", ".BO": "INR", ".L": "GBP",
    ".DE": "EUR", ".F": "EUR", ".PA": "EUR", ".AS": "EUR", ".MI": "EUR",
    ".MC": "EUR", ".HE": "EUR", ".VI": "EUR", ".IR": "EUR", ".SW": "CHF",
    ".ST": "SEK", ".CO": "DKK", ".OL": "NOK", ".AX": "AUD", ".TO": "CAD",
    ".SR": "SAR", ".AE": "AED", ".SI": "SGD", ".SA": "BRL", ".MX": "MXN",
    ".JO": "ZAR", ".BK": "THB", ".JK": "IDR", ".WA": "PLN", ".TA": "ILS",
    ".QA": "QAR", ".KW": "KWD", ".PR": "CZK", ".VN": "VND", ".ME": "RUB",
}


def load_bundle_from_html(html: str):
    marker = "const BUNDLE = "
    idx = html.find(marker)
    if idx == -1:
        raise RuntimeError("Could not find 'const BUNDLE = ' in index.html")
    json_start = idx + len(marker)
    decoder = json.JSONDecoder()
    bundle, rel_end = decoder.raw_decode(html[json_start:])
    json_end = json_start + rel_end
    return bundle, json_start, json_end


def extract_close_series_map(raw, batch):
    result = {}
    if raw is None or raw.empty:
        return result

    close = raw
    if isinstance(raw.columns, pd.MultiIndex):
        lvl0 = raw.columns.get_level_values(0)
        lvl1 = raw.columns.get_level_values(1)
        if "Close" in lvl0:
            close = raw["Close"]
        elif "Close" in lvl1:
            close = raw.xs("Close", axis=1, level=1)
    elif "Close" in raw.columns:
        close = raw["Close"]

    if isinstance(close, pd.Series):
        if len(batch) == 1:
            result[batch[0]] = close.dropna()
        return result

    for tk in batch:
        if tk in close.columns:
            col = close[tk]
            if isinstance(col, pd.DataFrame):
                col = col.iloc[:, 0]
            result[tk] = col.dropna()
    return result


def get_fx_to_usd():
    rates = {"USD": 1.0}
    pairs = {ccy: f"{ccy}=X" for ccy in sorted(set(SUFFIX_CCY.values()))}
    syms = list(pairs.values())
    try:
        raw = yf.download(syms, period="5d", progress=False, auto_adjust=False, threads=True)
        smap = extract_close_series_map(raw, syms)
        for ccy, sym in pairs.items():
            s = smap.get(sym)
            if s is not None and len(s) > 0:
                val = float(s.iloc[-1])
                if val > 0:
                    rates[ccy] = 1.0 / val
    except Exception as e:
        print("FX fetch warning:", e)
    print(f"Loaded FX rates for {len(rates)} currencies")
    return rates


def get_ccy(ticker: str) -> str:
    for suf, ccy in SUFFIX_CCY.items():
        if ticker.endswith(suf):
            return ccy
    return "USD"


def main():
    with open(HTML_PATH, "r", encoding="utf-8") as f:
        html = f.read()

    bundle, json_start, json_end = load_bundle_from_html(html)
    companies = bundle.get("companies", [])
    print(f"Loaded {len(companies)} companies from {HTML_PATH}")

    fx = get_fx_to_usd()
    tickers = [c[3] for c in companies]
    latest_map = {}

    batch_size = 50
    for i in range(0, len(tickers), batch_size):
        batch = tickers[i:i + batch_size]
        try:
            raw = yf.download(batch, period="5d", progress=False, auto_adjust=False, threads=True)
            smap = extract_close_series_map(raw, batch)
            for tk, s in smap.items():
                if len(s) >= 2:
                    prev_p, last_p = float(s.iloc[-2]), float(s.iloc[-1])
                    if prev_p > 0 and last_p > 0:
                        latest_map[tk] = (prev_p, last_p)
        except Exception as e:
            print(f"Batch {i}-{i + len(batch)} warning: {e}")
        time.sleep(0.8)

    updated = 0
    for c in companies:
        tk = c[3]
        if tk not in latest_map:
            continue
        prev_p, last_p = latest_map[tk]
        chg_pct = round((last_p - prev_p) / prev_p * 100.0, 2)
        c[6] = chg_pct

        rate = fx.get(get_ccy(tk))
        if rate:
            price_usd = last_p * rate
            if tk.endswith(".L"):
                price_usd /= 100.0
            old_p = float(c[5]) if c[5] else 0.0
            if old_p > 0:
                ratio = price_usd / old_p
                if 0.45 < ratio < 2.2:
                    c[4] = round(float(c[4]) * ratio, 2)
                    c[5] = round(price_usd, 2)
                    updated += 1

    companies.sort(key=lambda x: -float(x[4]))
    for idx, c in enumerate(companies, 1):
        c[0] = idx

    new_json = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    html = html[:json_start] + new_json + html[json_end:]

    now_utc = datetime.now(timezone.utc)
    date_str = now_utc.strftime("%Y-%m-%d")
    stamp = now_utc.strftime("%Y-%m-%d %H:%M UTC")

    html = re.sub(
        r'(<span id="last-updated-tag">)(.*?)(</span>)',
        rf"\g<1>{date_str}\g<3>",
        html,
    )
    html = re.sub(r"<!-- LAST_AUTO_UPDATE:.*?-->\s*", "", html)
    html = html.replace("</body>", f"<!-- LAST_AUTO_UPDATE: {stamp} -->\n</body>")

    with open(HTML_PATH, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Success: updated {updated}/{len(companies)} companies at {stamp}")


if __name__ == "__main__":
    main()
  
