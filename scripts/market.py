#!/usr/bin/env python3
"""전 종목 하루 시세 수집기 — 코스피·코스닥 종목의 시가·고가·저가·종가·등락률·거래대금을 market/YYYY-MM-DD.json 에 저장.

공개 시장 데이터만 다룬다(개인 매매 기록 없음). 앱이 내 기록의 종목 이름으로 맞춰서
대장주/후발주(장마감 대금·등락률), 갭, 진입가 vs 시가(VI 전·후 가격)를 자동으로 붙인다.
사용법:
  python scripts/market.py                          # 오늘(가장 최근 거래일)
  python scripts/market.py --backfill 2026-12-01 2026-12-14   # 과거 (거래대금은 거래량×평균가로 근사)
"""
import argparse, datetime as dt, json, sys, time
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "market"
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36", "Referer": "https://m.stock.naver.com/"}
S = requests.Session(); S.headers.update(UA)
MIN_VAL = 30   # 억 — 이보다 작은 종목은 저장 안 함 (파일 크기)
COLS = ["n", "c", "o", "h", "l", "cl", "chg", "val"]

def log(*a): print(*a, file=sys.stderr, flush=True)
def num(s):
    if s is None: return None
    s = str(s).replace(",", "").replace("+", "").strip()
    try: return float(s)
    except ValueError: return None
def get(url):
    for i in range(3):
        try:
            r = S.get(url, timeout=15); r.raise_for_status(); return r.json()
        except Exception as e:
            log("GET fail", url, e); time.sleep(1.0 * (i + 1))
    return None

def universe():
    """오늘(가장 최근 거래일) 전 종목 목록: 이름·코드·종가·등락률·거래대금(억)"""
    out, day = [], None
    for m in ("KOSPI", "KOSDAQ"):
        for p in range(1, 60):
            j = get(f"https://m.stock.naver.com/api/stocks/marketValue/{m}?page={p}&pageSize=100")
            xs = (j or {}).get("stocks") or []
            if not xs: break
            for x in xs:
                if x.get("stockEndType") != "stock": continue
                day = day or (x.get("localTradedAt") or "")[:10]
                out.append({"n": x["stockName"], "c": x["itemCode"], "cl": num(x.get("closePrice")),
                            "chg": num(x.get("fluctuationsRatio")), "val": round((num(x.get("accumulatedTradingValue")) or 0) / 100, 1)})
            time.sleep(0.05)
    return out, day

def daily(code, n):
    j = get(f"https://m.stock.naver.com/api/stock/{code}/price?pageSize={n}&page=1")
    return j if isinstance(j, list) else []

def save(day, rows):
    rows = [r for r in rows if (r.get("val") or 0) >= MIN_VAL]
    rows.sort(key=lambda r: -(r.get("val") or 0))
    OUT.mkdir(exist_ok=True)
    doc = {"d": day, "cols": COLS, "min_val": MIN_VAL, "s": [[r.get(k) for k in COLS] for r in rows]}
    (OUT / f"{day}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    idx_p = OUT / "index.json"
    idx = json.loads(idx_p.read_text()) if idx_p.exists() else {"days": []}
    idx["days"] = sorted(set(idx["days"]) | {day}); idx["updated"] = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="minutes")
    idx_p.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    log(f"saved {day}: {len(rows)} 종목")

def today():
    uni, day = universe()
    if not day: log("목록을 못 받았어요"); return 1
    big = [u for u in uni if (u["val"] or 0) >= MIN_VAL]
    log(f"{day} 전체 {len(uni)} · {MIN_VAL}억 이상 {len(big)}")
    for u in big:
        d = daily(u["c"], 1)
        if d and d[0].get("localTradedAt", "")[:10] == day:
            u["o"], u["h"], u["l"] = num(d[0].get("openPrice")), num(d[0].get("highPrice")), num(d[0].get("lowPrice"))
        time.sleep(0.04)
    save(day, big); return 0

def backfill(a, b):
    uni, _ = universe()
    span = (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
    n = min(60, max(5, int(span * 0.75) + 12))
    by = {}
    for i, u in enumerate(uni):
        for x in daily(u["c"], n):
            d = (x.get("localTradedAt") or "")[:10]
            if not (a <= d <= b): continue
            o, h, l, c, v = (num(x.get(k)) for k in ("openPrice", "highPrice", "lowPrice", "closePrice", "accumulatedTradingVolume"))
            if not c or not v: continue
            val = round(v * ((h or c) + (l or c) + c) / 3 / 1e8, 1)   # 근사 거래대금(억)
            by.setdefault(d, []).append({"n": u["n"], "c": u["c"], "o": o, "h": h, "l": l, "cl": c, "chg": num(x.get("fluctuationsRatio")), "val": val})
        if i % 200 == 0: log(f"{i}/{len(uni)}")
        time.sleep(0.03)
    for d, rows in sorted(by.items()): save(d, rows)
    return 0

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--backfill", nargs=2); ap.add_argument("--reindex", action="store_true")
    a = ap.parse_args()
    if a.reindex:   # 폴더에 있는 날짜 파일로 목록 다시 만들기 (동시에 올린 실행이 겹쳐도 안전)
        days = sorted(p.stem for p in OUT.glob("20??-??-??.json"))
        (OUT / "index.json").write_text(json.dumps({"days": days, "updated": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="minutes")}, ensure_ascii=False), encoding="utf-8")
        sys.exit(0)
    sys.exit(backfill(*a.backfill) if a.backfill else today())
