#!/usr/bin/env python3
"""장 시황 수집기 — 코스피·코스닥 지수와 투자자별(개인·외국인·기관) 순매수를 모아 macro/index.json 에 쌓는다.

GitHub Actions(평일 20:10 KST)에서 돈다. 개인 매매 기록은 다루지 않는다.
사용법:
  python scripts/collect.py                       # 오늘(KST) 1일
  python scripts/collect.py --date 2026-12-09
  python scripts/collect.py --backfill 2025-01-02 2026-12-09
"""
import argparse, datetime as dt, json, os, re, sys, time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "macro"
KST = dt.timezone(dt.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Referer": "https://finance.naver.com/"}
S = requests.Session(); S.headers.update(UA)

def log(*a): print(*a, file=sys.stderr, flush=True)

def num(s):
    if s is None: return None
    s = str(s).strip().replace(",", "").replace("%", "").replace("+", "")
    s = s.replace("−", "-")
    if s in ("", "-", "N/A"): return None
    try: return float(s)
    except ValueError: return None

def get(url, **kw):
    for i in range(3):
        try:
            r = S.get(url, timeout=15, **kw)
            r.raise_for_status()
            if not r.encoding or r.encoding.lower() in ("iso-8859-1",):
                r.encoding = "euc-kr"
            return r
        except Exception as e:
            log("GET fail", url, e); time.sleep(1.5 * (i + 1))
    return None

DATE_RE = re.compile(r"(\d{2,4})\.(\d{2})\.(\d{2})")
def ymd(text):
    m = DATE_RE.search(text or "")
    if not m: return None
    y = int(m.group(1)); y = y + 2000 if y < 100 else y
    return f"{y:04d}-{m.group(2)}-{m.group(3)}"

# ---------- 지수 (일별) ----------
def index_pages(code, max_pages=1):
    """finance.naver.com 지수 일별 시세. 반환 {date: {close, chg, pct}}"""
    out = {}
    for p in range(1, max_pages + 1):
        r = get(f"https://finance.naver.com/sise/sise_index_day.naver?code={code}&page={p}")
        if not r: break
        soup = BeautifulSoup(r.text, "lxml")
        rows = 0
        for tr in soup.select("table.type_1 tr"):
            tds = tr.find_all("td")
            if len(tds) < 4: continue
            d = ymd(tds[0].get_text())
            if not d: continue
            close = num(tds[1].get_text()); chg = num(tds[2].get_text()); pct = num(tds[3].get_text())
            if close is None: continue
            if pct is not None and chg is not None and pct < 0 and chg > 0: chg = -chg
            out[d] = {"close": close, "chg": chg, "pct": pct}; rows += 1
        if rows == 0: break
        time.sleep(0.25)
    return out

def index_mobile(code):
    """m.stock.naver.com JSON (오늘 값). 실패하면 None"""
    r = get(f"https://m.stock.naver.com/api/index/{code}/basic")
    if not r: return None
    try: j = r.json()
    except Exception: return None
    d = (j.get("localTradedAt") or "")[:10]
    close = num(j.get("closePrice")); chg = num(j.get("compareToPreviousClosePrice")); pct = num(j.get("fluctuationsRatio"))
    if not d or close is None: return None
    return d, {"close": close, "chg": chg, "pct": pct}

# ---------- 투자자별 순매수 (일별, 억원) ----------
SOSOK = {"kospi": ["", "00"], "kosdaq": ["01"]}
def investor_pages(market, bizdate, max_pages=1):
    """investorDealTrendDay: 날짜 | 개인 | 외국인 | 기관계 | ... (억원). 반환 {date: {ind, for, inst}}"""
    for sosok in SOSOK[market]:
        out = {}
        for p in range(1, max_pages + 1):
            r = get(f"https://finance.naver.com/sise/investorDealTrendDay.naver?bizdate={bizdate}&sosok={sosok}&page={p}")
            if not r: break
            soup = BeautifulSoup(r.text, "lxml")
            rows = 0
            for tr in soup.select("table tr"):
                tds = tr.find_all("td")
                if len(tds) < 4: continue
                d = ymd(tds[0].get_text())
                if not d: continue
                ind, frn, inst = num(tds[1].get_text()), num(tds[2].get_text()), num(tds[3].get_text())
                if ind is None and frn is None: continue
                out[d] = {"ind": ind, "for": frn, "inst": inst}; rows += 1
            if rows == 0: break
            time.sleep(0.25)
        if out:
            log(f"investor {market} sosok={sosok!r}: {len(out)} rows")
            return out
    return {}

# ---------- pykrx 예비 ----------
def pykrx_fill(start, end):
    try:
        from pykrx import stock
    except Exception as e:
        log("pykrx 없음", e); return {}
    res = {}
    s, e = start.replace("-", ""), end.replace("-", "")
    for key, tick, mkt in (("kospi", "1001", "KOSPI"), ("kosdaq", "2001", "KOSDAQ")):
        try:
            df = stock.get_index_ohlcv(s, e, tick)
            for idx, row in df.iterrows():
                d = idx.strftime("%Y-%m-%d"); close = float(row["종가"])
                pct = float(row["등락률"]) if "등락률" in row else None
                res.setdefault(d, {})[key] = {"close": close, "chg": None, "pct": round(pct, 2) if pct is not None else None}
        except Exception as ex: log("pykrx index fail", key, ex)
        try:
            df = stock.get_market_trading_value_by_date(s, e, mkt)
            for idx, row in df.iterrows():
                d = idx.strftime("%Y-%m-%d")
                g = lambda c: round(float(row[c]) / 1e8) if c in row else None
                res.setdefault(d, {}).setdefault("flow", {})[key] = {"ind": g("개인"), "for": g("외국인합계"), "inst": g("기관합계")}
        except Exception as ex: log("pykrx flow fail", key, ex)
    return res

# ---------- 분류·3줄 ----------
TIPS = {"쌍끌이 상승": "주도주 추세 매매 유리", "코스닥 강세": "중소형·테마 단타 환경 좋음", "보합장": "개별 테마만, 비중 줄이기",
        "개인만 받는 하락": "비중 축소·짧게", "급락장": "쉬는 날 후보", "상승장": "무난한 장", "하락장": "보수적으로"}
def classify(m):
    kp = (m.get("kospi") or {}).get("pct"); kq = (m.get("kosdaq") or {}).get("pct")
    f = ((m.get("flow") or {}).get("kospi") or {})
    if kp is None: return None
    kq = kq if kq is not None else kp
    if min(kp, kq) <= -1.5: return "급락장"
    if abs(kp) < 0.3 and abs(kq) < 0.3: return "보합장"
    if kq - kp >= 0.5 and kq > 0: return "코스닥 강세"
    fo, ins, ind = f.get("for"), f.get("inst"), f.get("ind")
    if fo is not None and ins is not None and fo > 0 and ins > 0 and kp > 0: return "쌍끌이 상승"
    if None not in (fo, ins, ind) and ind > 0 and fo < 0 and ins < 0 and kp < 0: return "개인만 받는 하락"
    return "상승장" if kp > 0 else "하락장"

def sgn(v, unit=""):
    if v is None: return "–"
    s = f"{abs(v):,.0f}" if unit == "억" else f"{abs(v):,.2f}"
    return ("+" if v > 0 else "−" if v < 0 else "") + s + unit

def lines(m):
    k, q = m.get("kospi") or {}, m.get("kosdaq") or {}
    l1 = (f"지수 코스피 {k['close']:,.2f} ({sgn(k.get('chg'))}p, {sgn(k.get('pct'))}%)" if k.get("close") is not None else "지수 코스피 –")
    if q.get("close") is not None: l1 += f" · 코스닥 {q['close']:,.2f} ({sgn(q.get('pct'))}%)"
    def fl(x):
        x = x or {}
        return f"외인 {sgn(x.get('for'),'억')} · 기관 {sgn(x.get('inst'),'억')} · 개인 {sgn(x.get('ind'),'억')}"
    f = m.get("flow") or {}
    l2 = f"수급 코스피 {fl(f.get('kospi'))} / 코스닥 {fl(f.get('kosdaq'))}"
    t = m.get("type")
    l3 = f"해석 {t} → {TIPS.get(t, '')}" if t else "해석 –"
    return [l1, l2, l3]

# ---------- 저장 ----------
def load_index():
    p = OUT / "index.json"
    if p.exists():
        try: return json.loads(p.read_text(encoding="utf-8"))
        except Exception: pass
    return {"updated": None, "days": {}}

def save(idx):
    OUT.mkdir(exist_ok=True)
    idx["updated"] = dt.datetime.now(KST).isoformat(timespec="seconds")
    idx["days"] = dict(sorted(idx["days"].items()))
    (OUT / "index.json").write_text(json.dumps(idx, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if idx["days"]:
        last = list(idx["days"].values())[-1]
        (OUT / "latest.json").write_text(json.dumps(last, ensure_ascii=False, indent=1), encoding="utf-8")

def merge(idx, d, kospi=None, kosdaq=None, flow=None, src="naver"):
    cur = idx["days"].get(d, {"d": d})
    if kospi: cur["kospi"] = kospi
    if kosdaq: cur["kosdaq"] = kosdaq
    if flow:
        cur.setdefault("flow", {}).update({k: v for k, v in flow.items() if v})
    cur["type"] = classify(cur)
    keep_ai = cur.get("ai")
    if not cur.get("lines_ai"):  # AI가 쓴 3줄이 있으면 덮지 않음
        cur["lines"] = lines(cur)
    if keep_ai: cur["ai"] = keep_ai
    cur["src"] = src
    idx["days"][d] = cur

def run_day(date):
    idx = load_index()
    bizdate = date.replace("-", "")
    kp = index_pages("KOSPI", 1); kq = index_pages("KOSDAQ", 1)
    if date not in kp:
        mk = index_mobile("KOSPI")
        if mk and mk[0] == date: kp[date] = mk[1]
    if date not in kq:
        mq = index_mobile("KOSDAQ")
        if mq and mq[0] == date: kq[date] = mq[1]
    fk = investor_pages("kospi", bizdate, 1); fq = investor_pages("kosdaq", bizdate, 1)
    log("kospi rows", sorted(kp)[-3:], "flow rows", sorted(fk)[-3:])
    if date not in kp and date not in fk:
        px = pykrx_fill(date, date).get(date)
        if not px:
            log(f"{date}: 데이터 없음(휴장일이거나 아직 미집계)"); return 2
        merge(idx, date, px.get("kospi"), px.get("kosdaq"), px.get("flow"), src="pykrx")
    else:
        merge(idx, date, kp.get(date), kq.get(date), {"kospi": fk.get(date), "kosdaq": fq.get(date)})
    save(idx)
    print(json.dumps(idx["days"][date], ensure_ascii=False))
    return 0

def run_backfill(start, end):
    idx = load_index()
    d0 = dt.date.fromisoformat(start); d1 = dt.date.fromisoformat(end)
    days = (d1 - d0).days
    pages_idx = max(1, days // 6 + 4)      # 지수 페이지당 6거래일
    pages_inv = max(1, days // 10 + 4)     # 투자자 페이지당 10거래일
    kp = index_pages("KOSPI", pages_idx); kq = index_pages("KOSDAQ", pages_idx)
    biz = end.replace("-", "")
    fk = investor_pages("kospi", biz, pages_inv); fq = investor_pages("kosdaq", biz, pages_inv)
    n = 0
    for d in sorted(set(kp) | set(fk)):
        if not (start <= d <= end): continue
        merge(idx, d, kp.get(d), kq.get(d), {"kospi": fk.get(d), "kosdaq": fq.get(d)}); n += 1
    if n == 0:
        log("naver backfill 0 → pykrx 시도")
        for d, v in pykrx_fill(start, end).items():
            merge(idx, d, v.get("kospi"), v.get("kosdaq"), v.get("flow"), src="pykrx"); n += 1
    save(idx); log(f"backfill {n} days"); return 0 if n else 2

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date"); ap.add_argument("--backfill", nargs=2)
    a = ap.parse_args()
    if a.backfill: sys.exit(run_backfill(*a.backfill))
    sys.exit(run_day(a.date or dt.datetime.now(KST).strftime("%Y-%m-%d")))
