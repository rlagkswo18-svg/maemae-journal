"""데이터 주소 점검용 (Actions에서 수동 실행)"""
import json, sys, requests
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36", "Referer": "https://m.stock.naver.com/"}
urls = [
 "https://m.stock.naver.com/api/index/KOSDAQ/trend",
 "https://m.stock.naver.com/api/index/KOSPI/trend?bizdate=20261208",
 "https://m.stock.naver.com/api/index/KOSPI/trend?bizdate=20250102",
 "https://m.stock.naver.com/api/index/KOSPI/trend?startDateTime=20261201&endDateTime=20261209",
 "https://m.stock.naver.com/api/index/KOSPI/trend/list?pageSize=5&page=1",
 "https://m.stock.naver.com/api/index/KOSPI/trends?pageSize=5&page=1",
 "https://m.stock.naver.com/api/index/KOSPI/trend?pageSize=5&page=1",
 "https://m.stock.naver.com/api/index/KOSPI/price?pageSize=60&page=10",
]
for u in urls:
    try:
        r = requests.get(u, headers=UA, timeout=15)
        t = r.text
        print(f"\n### {r.status_code} {u}\n{t[:700]}")
    except Exception as e:
        print(f"\n### ERR {u} {e}")
