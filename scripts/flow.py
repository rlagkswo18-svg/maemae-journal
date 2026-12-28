#!/usr/bin/env python3
"""당일체결 분석(xlsx 또는 json) → 앱용 flow/YYYY-MM-DD.json + flow/index.json

사용: python3 scripts/flow.py <분석파일.xlsx|.json> --date 2026-12-28 [매매일지_누적.xlsx] [--key-file 저장소밖/연동암호.txt] [--private 비공개저장경로.json]
공개 파일에는 시장 체결과 자리 해석만 넣는다. 내 매매가 언급된 문장은 빼서 --private 파일에만 남긴다.
내 거래는 연동 암호로 잠근 flow/mine/날짜.json 으로만 올리고, 암호를 넣은 폰에서만 풀린다. 암호 파일은 저장소에 절대 넣지 않는다.

입력 json 형식
{"d":"2026-12-28","stocks":[{"n":"안랩","ref":"10:22","sup":362000,"res":363000,
  "plan":{"buy":362000,"stop":360000,"target":370000},
  "lines":[["거래금액","..."],["지지","..."],["돌파","..."],["재상승","..."],["되밀림","..."],["매매 자리","..."],["정리","..."]],
  "rows":[["09:00",357000,2181,2065,null,""], ...]}],            # 시각, 분 종가, 매도체결, 매수체결, 거래금액(억), 신호
 "mine":[{"n":"","t":"","bp":0,"sp":0,"qty":0,"pnl":0}]}          # 내 거래 (잠가서만 올라감)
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


def from_xlsx(path, date):
    import openpyxl
    warnings.simplefilter('ignore')
    wb = openpyxl.load_workbook(path, data_only=True)
    st, mine = {}, []
    get = lambda n: st.setdefault(n, {'n': n, 'ref': None, 'lines': [], 'rows': []})
    for ws in wb:
        cur = mode = col = hdr = None
        levels = False
        for r in ws.iter_rows(values_only=True):
            cells = [(i, v) for i, v in enumerate(r) if v is not None]
            if not cells: continue
            a = r[0]; s = a.strip() if isinstance(a, str) else ''
            txt = [str(v).strip() for _, v in cells if isinstance(v, str)]
            m = re.fullmatch(r'(\S.*?)\s+기준\s*(\d{1,2}:\d{2})', s)
            b = next((x for x in (re.match(r'(\d{1,2}:\d{2}) 터짐', t) for t in txt[1:]) if x), None)
            if m or (s and b):
                cur, mode, levels = get(m[1] if m else s), 'burst', False; cur['ref'] = hm(m[2] if m else b[1]); cur['lines'] = []; continue
            m = re.fullmatch(r'(\S.*?)\s+1분 체결량', s)
            if m:
                cur, mode, col = get(m[1]), 'table', None; continue
            names = {re.sub(r'\(.*?\)', '', v).strip(): i for i, v in cells if isinstance(v, str)}
            if {'종목', '매수가', '매도가', '수량', '손익'} <= names.keys():
                hdr, mode = names, 'mine'; continue
            if mode == 'mine' and (len(cells) == 1 or '종목' in names or s in ('구분',)): mode = None  # 표가 끝남
            if mode == 'mine':
                g = lambda k: r[hdr[k]] if k in hdr else None
                day = lambda v: v.date().isoformat() if isinstance(v, datetime.datetime) else str(v or '')[:10]
                bp, sp, q = num(g('매수가')), num(g('매도가')), num(g('수량'))
                if not isinstance(g('종목'), str) or not bp or not q: continue
                if '매수일' in hdr:
                    mine.append({'k': 'sw', 'n': g('종목').strip(), 'bd': day(g('매수일')), 'sd': day(g('매도일')), 'bp': bp, 'sp': sp, 'qty': q, 'why': str(g('매수 이유') or '')})
                elif sp and num(g('손익')) is not None and ('날짜' not in hdr or day(g('날짜')) == date):
                    t = re.search(r'\d{1,2}:\d{2}', str(g('시간') or ''))
                    mine.append({'n': g('종목').strip(), 't': hm(t[0]) if t else '', 'bp': bp, 'sp': sp, 'qty': q, 'pnl': num(g('손익'))})
                continue
            if mode == 'burst' and '뚫은 고점' in names and '지지' in names: levels = names; continue
            if levels:
                cur['sup'], cur['res'] = num(r[levels['지지']]), num(r[levels['뚫은 고점']]); levels = False; continue
            if mode == 'burst' and s in KEYS and len(txt) > 1:
                cur['lines'].append([s, max(txt[1:], key=len)])
            elif mode == 'table' and s == '시간':
                col = {str(v).strip(): i for i, v in cells}
            elif mode == 'table' and col and hm(a):
                g = lambda k: r[col[k]] if k in col else None
                cur['rows'].append([hm(a), num(g('체결가')), num(g('매도체결')), num(g('매수체결')), num(g('거래금액(억)')), str(g('신호') or '')])
    return {'stocks': [x for x in st.values() if x['rows']], 'mine': mine}


def seal(key, data):
    """AES-256-GCM. 열쇠는 앱에 한 번 넣는 연동 암호(무작위 20자)에서 만든다. 크기로 건수를 짐작 못 하게 4KB 단위로 채움."""
    import base64, os
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = json.dumps(data, ensure_ascii=False).encode(); raw += b' ' * (-len(raw) % 4096)
    iv = os.urandom(12); e = lambda b: base64.b64encode(b).decode()
    return {'v': 1, 'iv': e(iv), 'ct': e(AESGCM(kdf(key)).encrypt(iv, raw, None))}


def unseal(key, j):
    import base64
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return json.loads(AESGCM(kdf(key)).decrypt(base64.b64decode(j['iv']), base64.b64decode(j['ct']), None))


def kdf(key):
    import hashlib
    k = re.sub(r'[^A-Z2-7]', '', key.upper())
    if len(k) != 20: sys.exit('연동 암호는 20자여야 해요')
    return hashlib.pbkdf2_hmac('sha256', k.encode(), b'maemae-journal-mine-v1', 200000)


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
    ap.add_argument('src', nargs='+'); ap.add_argument('--date', required=True); ap.add_argument('--private'); ap.add_argument('--key-file')
    a = ap.parse_args(); date = a.date
    datetime.date.fromisoformat(date)
    src = {'stocks': [], 'mine': []}
    for f in a.src:
        x = json.loads(pathlib.Path(f).read_text('utf-8')) if f.endswith('.json') else from_xlsx(f, date)
        src['stocks'] += x.get('stocks') or []
        src['mine'] += [m for m in x.get('mine') or [] if m not in src['mine']]
    if not src['stocks']: sys.exit('종목 표를 못 찾았어요 (형식이 바뀌었는지 확인)')
    bad = [x['n'] for x in src['stocks'] if not x.get('ref') or len(x.get('lines') or []) < 3]
    if bad: sys.exit('터진 분·설명을 못 읽은 종목: ' + ', '.join(bad) + ' (형식이 바뀌었는지 확인)')
    if src['mine'] and not a.key_file: print('주의: --key-file 이 없어서 내 거래는 폰에 안 올라가요')
    pub, cut = clean(src, date)
    if MINE.search(json.dumps(pub, ensure_ascii=False)): sys.exit('내 매매로 보이는 문장이 남아 있어 멈춤')
    out = ROOT / 'flow'; out.mkdir(exist_ok=True)
    f = out / f'{date}.json'
    if f.exists():  # 같은 날 종목을 더 분석하면 합침 (같은 종목은 새 것으로)
        old = json.loads(f.read_text('utf-8')); new = {s['n'] for s in pub['stocks']}
        pub['stocks'] = [s for s in old['stocks'] if s['n'] not in new] + pub['stocks']
    pub['at'] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    if a.key_file:
        key = pathlib.Path(a.key_file).read_text('utf-8').strip(); mf = out / 'mine' / f'{date}.json'; mf.parent.mkdir(exist_ok=True)
        if mf.exists(): src['mine'] = src['mine'] + [m for m in unseal(key, json.loads(mf.read_text('utf-8'))) if m not in src['mine']]
        mf.write_text(json.dumps(seal(key, src['mine'])), 'utf-8'); pub['m'] = 1
    f.write_text(json.dumps(pub, ensure_ascii=False, separators=(',', ':')), 'utf-8')
    days = []
    for p in sorted(out.glob('20??-??-??.json')):
        j = json.loads(p.read_text('utf-8')); days.append({'d': j['d'], 'at': j['at'], 'n': [s['n'] for s in j['stocks']], **({'m': 1} if j.get('m') else {})})
    (out / 'index.json').write_text(json.dumps({'days': days}, ensure_ascii=False, indent=1), 'utf-8')
    if a.private: pathlib.Path(a.private).write_text(json.dumps({'d': date, 'cut': cut, 'mine': src.get('mine') or []}, ensure_ascii=False, indent=1), 'utf-8')
    for s in pub['stocks']: print(s['n'], s.get('ref'), s.get('plan'), len(s['lines']), '줄', len(s['rows']), '분')
    print('뺀 문장', len(cut), '· 내 거래', len(src['mine']))


if __name__ == '__main__': main()
