"""데이터 주소 점검용 (Actions에서 수동 실행)"""
import json, sys, requests
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36", "Referer": "https://m.stock.naver.com/"}
urls = [
 "https://m.stock.naver.com/api/index/KOSPI/integration",
 "https://m.stock.naver.com/api/index/KOSPI/trend",
 "https://m.stock.naver.com/api/index/KOSPI/investorTrend",
 "https://m.stock.naver.com/api/index/KOSPI/dealTrend",
 "https://m.stock.naver.com/api/index/KOSPI/price?pageSize=5&page=1",
 "https://m.stock.naver.com/api/index/KOSDAQ/price?pageSize=5&page=1",
 "https://m.stock.naver.com/api/index/KOSPI/investor",
 "https://m.stock.naver.com/api/index/KOSPI/investorDealTrend",
 "https://m.stock.naver.com/front-api/marketIndex/investorTrend?category=KOSPI",
 "https://m.stock.naver.com/front-api/domestic/investor/trend?market=KOSPI",
 "https://api.stock.naver.com/index/KOSPI/basic",
 "https://api.stock.naver.com/index/KOSPI/integration",
 "https://stock.naver.com/api/domestic/index/KOSPI/integration",
 "https://finance.naver.com/sise/investorDealTrendDay.naver?bizdate=20261209&sosok=01&page=1",
 "https://finance.naver.com/sise/sise_trans_style.naver",
]
for u in urls:
    try:
        r = requests.get(u, headers=UA, timeout=15)
        t = r.text
        print(f"\n### {r.status_code} {u}\n{t[:700]}")
    except Exception as e:
        print(f"\n### ERR {u} {e}")
try:
    from pykrx import stock
    print("\n### pykrx flow"); print(stock.get_market_trading_value_by_date("20261201", "20261209", "KOSPI").tail(3))
    print("\n### pykrx index"); print(stock.get_index_ohlcv("20261201", "20261209", "1001").tail(3))
except Exception as e:
    print("pykrx ERR", repr(e))
