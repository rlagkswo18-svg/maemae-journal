#!/usr/bin/env python3
"""당일체결 분석(xlsx 또는 json) → 앱용 flow/YYYY-MM-DD.json + flow/index.json

사용: python3 scripts/flow.py <분석파일.xlsx|.json> --date 2026-12-28 [매매일지_누적.xlsx] [--key-file 저장소밖/연동암호.txt] [--private 비공개저장경로.json]
공개 파일에는 시장 체결만 넣는다. 내 매매로 보이는 글이 섞이면 멈춘다.
내 거래는 연동 암호로 잠근 flow/mine/날짜.json 으로만 올리고, 암호를 넣은 폰에서만 풀린다. 암호 파일은 저장소에 절대 넣지 않는다.

읽는 시트
- 하루치 파일: '터진분 앞뒤20분'(시가·고가·지지선·돌파선·VI, 구간 표), '1분표'(09~11시, 종목이 옆으로 나란히)
- 누적 파일: '1분봉 단타', '스윙' (내 거래, 잠가서만 올림). 그 밖의 시트는 읽지 않는다.
만드는 형식: stocks[] = n, ref, o, hi[시각,가격], sup, res, vi1[시각,가격], vi2,
  segs[[구간, 시간, 시작가, 끝가, 등락률%, 거래량, 대금억, 누적순매수]], rows[[시각, 체결가, 거래량, 대금억, 누적순매수, 신호]]
"""
import argparse, datetime, json, pathlib, re, sys, warnings

ROOT = pathlib.Path(__file__).resolve().parent.parent
MINE = re.compile(r'(^|[\s(])(내|나의|내가|제|제가)\s*(\d|매수|매도|매매|거래|체결|진입|손절|타점|평단|가\b)|실현손익|수수료|본전|손익\s*[-+]?\d|계좌|\d+주를? (샀|팔)')


def hm(v):
    if isinstance(v, (datetime.time, datetime.datetime)):
        return v.strftime('%H:%M')
    m = re.fullmatch(r'\s*(\d{1,2}):(\d{2})(?::\d{2})?\s*', str(v or ''))
    return f'{int(m[1]):02d}:{m[2]}' if m else None


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


MARKET = ('터진분 앞뒤20분', '1분표', '1분봉 분석')  # 공개 자료는 이 시트에서만 읽음
OWN = ('1분봉 단타', '스윙')                          # 내 거래는 이 시트에서만 읽어 잠가서 올림


def day(v):
    return v.date().isoformat() if isinstance(v, datetime.datetime) else str(v or '')[:10]


def from_xlsx(path, date):
    import openpyxl
    warnings.simplefilter('ignore')
    wb = openpyxl.load_workbook(path, data_only=True)
    st, mine = {}, []
    get = lambda n: st.setdefault(n.strip(), {'n': n.strip()})
    rows = lambda n: wb[n].iter_rows(values_only=True) if n in wb.sheetnames else ()
    cur = head = hdr = None; lv = False
    for r in rows(MARKET[0]):  # 종목마다: 제목 → 시가·고가·지지선·돌파선·VI → 구간 표 → 1분 표
        c = {str(v).strip(): i for i, v in enumerate(r) if isinstance(v, str)}
        b = next((m for m in (re.match(r'(\d{1,2}:\d{2}) 터짐.*?(\d{4}-\d\d-\d\d)', t) for t in c) if m), None)
        if b and isinstance(r[0], str):
            if b[2] != date: sys.exit(f'파일 날짜가 {b[2]} 이에요 (--date {date})')
            cur, head = get(r[0]), None; cur.update(ref=hm(b[1]), segs=[]); continue
        if not cur: continue
        if '시가' in c and '지지선' in c: lv = c; continue
        if lv:
            for lab, i in lv.items():
                t = re.search(r'\((\d{1,2}:\d{2})\)', lab); v = num(r[i])
                if v is None: continue
                if lab.startswith('시가'): cur['o'] = v
                elif lab.startswith('고가'): cur['hi'] = [hm(t[1]) if t else None, v]
                elif lab == '지지선': cur['sup'] = v
                elif lab == '돌파선': cur['res'] = v
                elif lab.startswith('1차 VI'): cur['vi1'] = [hm(t[1]) if t else None, v]
                elif lab.startswith('2차 VI'): cur['vi2'] = [hm(t[1]) if t else None, v]
            lv = False; continue
        if '구간' in c and '가격 시작 → 끝' in c: hdr = c; continue
        if '분' in c and '체결가' in c: hdr = None; continue
        if hdr and isinstance(r[0], str):
            g = lambda k: r[hdr[k]]
            a, z = [int(x.replace(',', '')) for x in re.findall(r'\d[\d,]*', g('가격 시작 → 끝'))[:2]]
            cur['segs'].append([r[0].strip(), str(g('시간')), a, z, round(num(g('등락률')) * 100, 2), num(g('거래량')), round(num(g('거래대금(억)')), 1), num(g('누적순매수'))])
    names = cols = None
    for r in rows(MARKET[1]):  # 종목이 옆으로 나란히
        if sum(v == '시간' for v in r) and names:
            cols = []
            for i, v in enumerate(r):
                if v == '시간': cols.append((get(names[i]), {})); cols[-1][0]['rows'] = []
                if v and cols: cols[-1][1][str(v).strip()] = i
        elif cols:
            for x, c in cols:
                g = lambda k: r[c[k]] if k in c else None
                if hm(g('시간')):
                    amt = num(g('대금(억)')); x['rows'].append([hm(g('시간')), num(g('체결가')), num(g('거래량')), None if amt is None else round(amt, 1), num(g('누적순매수')), str(g('신호') or '')])
        else: names = {i: v for i, v in enumerate(r) if isinstance(v, str)}
    for name in OWN:
        h = None
        for r in rows(name):
            c = {re.sub(r'\(.*?\)', '', v).strip(): i for i, v in enumerate(r) if isinstance(v, str)}
            if {'종목', '매수가', '매도가', '수량', '손익'} <= c.keys(): h = c; continue
            if not h: continue
            g = lambda k: r[h[k]] if k in h else None
            bp, sp, q = num(g('매수가')), num(g('매도가')), num(g('수량'))
            if not isinstance(g('종목'), str) or not bp or not q: continue
            if name == '스윙': mine.append({'k': 'sw', 'n': g('종목').strip(), 'bd': day(g('매수일')), 'sd': day(g('매도일')), 'bp': bp, 'sp': sp, 'qty': q, 'why': str(g('매수 이유') or '')})
            elif sp and num(g('손익')) is not None and day(g('날짜')) == date:
                t = re.search(r'\d{1,2}:\d{2}', str(g('시간') or '')); mine.append({'n': g('종목').strip(), 't': hm(t[0]) if t else '', 'bp': bp, 'sp': sp, 'qty': q, 'pnl': num(g('손익'))})
    return {'stocks': [x for x in st.values() if x.get('rows')], 'mine': mine}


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


FIELDS = ('n', 'ref', 'o', 'hi', 'sup', 'res', 'vi1', 'vi2', 'segs', 'rows')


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
    bad = [x['n'] for x in src['stocks'] if not x.get('ref') or not x.get('segs') or not x.get('sup')]
    if bad: sys.exit('터진 분·구간을 못 읽은 종목: ' + ', '.join(bad) + ' (형식이 바뀌었는지 확인)')
    if src['mine'] and not a.key_file: print('주의: --key-file 이 없어서 내 거래는 폰에 안 올라가요')
    for x in src['stocks']:  # 구간의 누적순매수도 1분표와 같은 기준(09:00부터)으로 맞춤
        cum = {r[0]: r[4] for r in x['rows']}
        for g in x['segs']:
            z = re.findall(r'\d\d:\d\d', g[1])[-1]
            if z not in cum: sys.exit(f"{x['n']} {g[1]}: 1분표에 없는 시각")
            g[7] = cum[z]
    pub = {'d': date, 'v': 2, 'stocks': [{k: x[k] for k in FIELDS if x.get(k) is not None} for x in src['stocks']]}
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
    if a.private: pathlib.Path(a.private).write_text(json.dumps({'d': date, 'mine': src.get('mine') or []}, ensure_ascii=False, indent=1), 'utf-8')
    for s in pub['stocks']: print(s['n'], s.get('ref'), s.get('vi1'), s.get('vi2'), len(s['segs']), '구간', len(s['rows']), '분')
    print('내 거래', len(src['mine']))


if __name__ == '__main__': main()
