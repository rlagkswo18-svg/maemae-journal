#!/usr/bin/env python3
"""당일체결 분석(xlsx 또는 json) → 앱용 flow/YYYY-MM-DD.json + flow/index.json

사용: python3 scripts/flow.py <분석파일.xlsx|.json> --date 2026-12-28 [--private 비공개저장경로.json]
공개 파일에는 시장 체결과 자리 해석만 넣는다. 내 매매가 언급된 문장은 빼서 --private 파일에만 남긴다.

입력 json 형식
{"d":"2026-12-28","stocks":[{"n":"안랩","ref":"10:22","sup":362000,"res":363000,
  "plan":{"buy":362000,"stop":360000,"target":370000},
  "lines":[["거래금액","..."],["지지","..."],["돌파","..."],["재상승","..."],["되밀림","..."],["매매 자리","..."],["정리","..."]],
  "rows":[["09:00",357000,2181,2065,null,""], ...]}],            # 시각, 분 종가, 매도체결, 매수체결, 거래금액(억), 신호
 "mine":[{"n":"","t":"","bp":0,"sp":0,"qty":0,"pnl":0}]}          # 내 거래 (공개 파일에는 절대 안 들어감)
"""
import argparse, datetime, json, pathlib, re, sys, warnings

ROOT = pathlib.Path(__file__).resolve().parent.parent
MINE = re.compile(r'(^|[\s(])(내|나의|내가|제|제가)\s*(\d|매수|매도|매매|거래|체결|진입|손절|타점|평단|가\b)|실현손익|수수료|본전|손익\s*[-+]?\d|계좌|\d+주를? (샀|팔)')
KEYS = ['거래금액', '지지', '돌파', '재상승', '되밀림', '매매 자리', '정리']


def hm(v):
    if isinstance(v, (datetime.time, datetime.datetime)):
        return v.strftime('%H:%M')
    m = re.fullmatch(r'\s*(\d{1,2}):(\d{2})(?::\d{2})?\s*', str(v or ''))
    return f'{int(m[1]):02d}:{m[2]}' if m else None


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def plan_of(text):
    m = re.search(r'([\d,]+)\s*매수,\s*손절\s*([\d,]+),\s*목표\s*([\d,]+)', text or '')
    return dict(zip(('buy', 'stop', 'target'), (int(x.replace(',', '')) for x in m.groups()))) if m else None


def from_xlsx(path):
    import openpyxl
    warnings.simplefilter('ignore')
    wb = openpyxl.load_workbook(path, data_only=True)
    st = {}
    get = lambda n: st.setdefault(n, {'n': n, 'ref': None, 'lines': [], 'rows': []})
    for ws in wb:
        cur = mode = col = None
        for r in ws.iter_rows(values_only=True):
            a = r[0] if r else None
            s = a.strip() if isinstance(a, str) else ''
            m = re.fullmatch(r'(\S.*?)\s+기준\s*(\d{1,2}:\d{2})', s)
            if m:
                cur, mode = get(m[1]), 'burst'; cur['ref'] = hm(m[2]); continue
            m = re.fullmatch(r'(\S.*?)\s+1분 체결량', s)
            if m:
                cur, mode, col = get(m[1]), 'table', None; continue
            if mode == 'burst' and s in KEYS and isinstance(r[1], str):
                cur['lines'].append([s, r[1].strip()])
            elif mode == 'burst' and num(a) is not None and hm(r[1]) and len(r) >= 15:
                sup, res = num(r[13]), num(r[14])
                if sup and res: cur['sup'], cur['res'] = sup, res
            elif mode == 'table' and s == '시간':
                col = {str(v).strip(): i for i, v in enumerate(r) if v is not None}
            elif mode == 'table' and col and hm(a):
                g = lambda k: r[col[k]] if k in col else None
                cur['rows'].append([hm(a), num(g('체결가')), num(g('매도체결')), num(g('매수체결')), num(g('거래금액(억)')), str(g('신호') or '')])
    return {'stocks': [x for x in st.values() if x['rows']]}


def clean(src, date):
    pub, cut = {'d': date, 'v': 1, 'stocks': []}, []
    for x in src['stocks']:
        lines = []
        for k, t in x.get('lines') or []:
            parts = re.split(r'(?<=\.)\s+', t)
            keep = [p for p in parts if not MINE.search(p)]
            cut += [[x['n'], k, p] for p in parts if MINE.search(p)]
            if keep: lines.append([k, ' '.join(keep)])
        rows = [[hm(r[0]), r[1], r[2], r[3], None if r[4] is None else round(r[4], 1), '' if MINE.search(str(r[5] or '')) else str(r[5] or '')] for r in x['rows'] if hm(r[0])]
        plan = x.get('plan') or plan_of(dict(map(tuple, x.get('lines') or [])).get('매매 자리'))
        pub['stocks'].append({k: v for k, v in {'n': x['n'], 'ref': x.get('ref'), 'sup': x.get('sup'), 'res': x.get('res'), 'plan': plan, 'lines': lines, 'rows': sorted(rows)}.items() if v is not None})
    return pub, cut


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('--date'); ap.add_argument('--private')
    a = ap.parse_args()
    src = json.loads(pathlib.Path(a.src).read_text('utf-8')) if a.src.endswith('.json') else from_xlsx(a.src)
    date = a.date or src.get('d') or sys.exit('--date 가 필요해요')
    datetime.date.fromisoformat(date)
    if not src['stocks']: sys.exit('종목 표를 못 찾았어요 (형식이 바뀌었는지 확인)')
    pub, cut = clean(src, date)
    if MINE.search(json.dumps(pub, ensure_ascii=False)): sys.exit('내 매매로 보이는 문장이 남아 있어 멈춤')
    out = ROOT / 'flow'; out.mkdir(exist_ok=True)
    f = out / f'{date}.json'
    if f.exists():  # 같은 날 종목을 더 분석하면 합침 (같은 종목은 새 것으로)
        old = json.loads(f.read_text('utf-8')); new = {s['n'] for s in pub['stocks']}
        pub['stocks'] = [s for s in old['stocks'] if s['n'] not in new] + pub['stocks']
    pub['at'] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    f.write_text(json.dumps(pub, ensure_ascii=False, separators=(',', ':')), 'utf-8')
    days = []
    for p in sorted(out.glob('20??-??-??.json')):
        j = json.loads(p.read_text('utf-8')); days.append({'d': j['d'], 'at': j['at'], 'n': [s['n'] for s in j['stocks']]})
    (out / 'index.json').write_text(json.dumps({'days': days}, ensure_ascii=False, indent=1), 'utf-8')
    if a.private: pathlib.Path(a.private).write_text(json.dumps({'d': date, 'cut': cut, 'mine': src.get('mine') or []}, ensure_ascii=False, indent=1), 'utf-8')
    for s in pub['stocks']: print(s['n'], s.get('ref'), s.get('plan'), len(s['lines']), '줄', len(s['rows']), '분')
    print('뺀 문장', len(cut))


if __name__ == '__main__': main()
