"""데이터 주소 점검용 (Actions에서 수동 실행)"""
import json, sys, requests
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36", "Referer": "https://m.stock.naver.com/"}
urls = [
 "https://m.stock.naver.com/api/stocks/up/KOSPI?page=1&pageSize=3",
 "https://m.stock.naver.com/api/stocks/down/KOSDAQ?page=1&pageSize=3",
 "https://m.stock.naver.com/api/stocks/marketValue/KOSPI?page=1&pageSize=3",
 "https://m.stock.naver.com/api/stocks/quantTop/KOSPI?page=1&pageSize=3",
 "https://m.stock.naver.com/api/stocks/priceTop/KOSPI?page=1&pageSize=3",
 "https://m.stock.naver.com/api/stock/005930/price?pageSize=2&page=1",
 "https://m.stock.naver.com/api/stock/005930/basic",
 "https://api.stock.naver.com/stock/exchange/KOSPI/marketValue?page=1&pageSize=3",
 "https://api.stock.naver.com/stock/exchange/KOSDAQ/up?page=1&pageSize=3",
 "https://api.stock.naver.com/stock/exchange/KOSPI/tradingValue?page=1&pageSize=3",
]
for u in urls:
    try:
        r = requests.get(u, headers=UA, timeout=15)
        t = r.text
        print(f"\n### {r.status_code} {u}\n{t[:900]}")
    except Exception as e:
        print(f"\n### ERR {u} {e}")
