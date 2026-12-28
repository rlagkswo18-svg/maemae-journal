# maemae-journal

매매일지 앱의 **공개용** 저장소입니다. 개인 매매 기록·손익은 여기에 올리지 않고, 폰 앱 안에만 저장됩니다.

- `app/` — 앱 화면 코드(자동 업데이트용). 개인 데이터는 앱 안의 `personal.js` 에만 있음
- `d0ne/` — D0ne(로컬 AI 비서) 폰 앱 화면 코드(자동 업데이트용). 기억·대화는 폰 안에만 저장되고 여기엔 올리지 않음
- `macro/index.json` — 날짜별 장 시황(코스피·코스닥 지수, 투자자별 순매수, 장 유형, 3줄 요약)
- `macro/latest.json` — 가장 최근 거래일
- `flow/` — 당일체결 분석(종목별 1분 체결량·자리 해석). 시장 체결만 있고 내 거래는 연동 암호로 잠근 파일(`flow/mine/`)로만 올림
- `scripts/flow.py` — 분석 xlsx/json → `flow/` 변환 (내 매매 문장은 자동으로 뺌)
- `scripts/collect.py` — 시황 수집기 (네이버 증권 모바일)
- `.github/workflows/macro.yml` — 평일 20:10 KST 자동 수집. Actions 탭 > "장 시황 수집" > Run workflow 로 수동 실행·과거 채우기 가능

순매수 단위: 억원(+ 순매수 / − 순매도)
