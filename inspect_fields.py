"""Script KIỂM TRA TẠM: liệt kê tên các trường API warehouse trả về (không in SĐT, tên, địa chỉ).
Chạy 1 lần qua workflow 'Inspect API fields' rồi xoá."""
import re, time, collections
import crawler as C

PII = re.compile(r'name|mobile|phone|address|email|lat|lng|photo|image|url|link|token|comment|remark|note|imei|avatar|signature|pod|pop|proof|tracking|_id$|^id$|code$|seller|plate|license|cid', re.I)
SAFE = re.compile(r'vehicle|service|type|mode|categor|size|class|provider|truck|bike|van|phase|status|kind|group|tier|level|priority|partner|vendor|supplier|wh_code|zone|route|sorting|bulky|tag', re.I)

def walk(o, path, stats):
    if isinstance(o, dict):
        for k, v in o.items():
            walk(v, f"{path}.{k}" if path else k, stats)
    elif isinstance(o, list):
        if not o:
            stats[path + '[]']['types'].add('empty-list')
        for x in o[:20]:
            walk(x, path + '[]', stats)
    else:
        s = stats[path]
        s['n'] += 1
        s['types'].add(type(o).__name__)
        leaf = path.split('.')[-1].replace('[]', '')
        if o is None or o == '':
            return
        if isinstance(o, (int, float)) and not isinstance(o, bool):
            s['min'] = o if s['min'] is None else min(s['min'], o)
            s['max'] = o if s['max'] is None else max(s['max'], o)
        elif isinstance(o, (str, bool)) and (SAFE.search(leaf) or not PII.search(leaf)):
            v = str(o)
            if len(v) <= 40 and not re.search(r'\d{8,}', v):
                if len(s['vals']) < 12:
                    s['vals'][v] += 1
                elif v in s['vals']:
                    s['vals'][v] += 1

def main():
    cfg = C.load_config()
    tok = C.get_fresh_token() or cfg.get('token')
    base = cfg.get('base_url', 'https://api.ahamove.com')
    H = {'Authorization': f'Bearer {tok}', 'Referer': 'https://app.ahamove.com/',
         'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json, text/plain, */*'}
    to_t = int(time.time()); fr_t = to_t - 72 * 3600
    stats = collections.defaultdict(lambda: {'n': 0, 'types': set(), 'vals': collections.Counter(), 'min': None, 'max': None})
    top = collections.Counter()
    for st in ['COMPLETED', 'IN PROCESS', 'ACCEPTED', 'FAILED', 'WAITING_FOR_RO', 'TRANSPORTING', 'VERIFYING', 'ASSIGNING']:
        url = (f"{base}/web/api/v2/warehouse/packages?type=1N&status={C.requests.utils.quote(st)}"
               f"&limit=50&offset=0&from_time={fr_t}&to_time={to_t}")
        r = C.get_with_retry(url, H)
        if r.status_code != 200:
            print(f"[{st}] HTTP {r.status_code}"); continue
        j = r.json()
        top.update(j.keys())
        groups = j.get('data', [])
        print(f"[{st}] {len(groups)} nhóm đơn")
        for g in groups:
            walk(g, 'group', stats)
    print('\nKhoá cấp ngoài của response:', sorted(top))
    print('\n==== DANH SÁCH TRƯỜNG (đường dẫn | kiểu | số lần có | giá trị mẫu) ====')
    for p in sorted(stats):
        s = stats[p]
        extra = ''
        if s['min'] is not None:
            extra = f"  min={s['min']} max={s['max']}"
        if s['vals']:
            extra += '  mẫu: ' + ', '.join(f"{k}({c})" for k, c in s['vals'].most_common(12))
        print(f"{p} | {'/'.join(sorted(s['types']))} | {s['n']}{extra}")
    hits = [p for p in stats if re.search(r'vehicle|service|truck|bike|van|xe|supplier|driver|categor|size|class|bulky|type', p, re.I)]
    print('\n==== TRƯỜNG NGHI LIÊN QUAN PHÂN LOẠI / PHƯƠNG TIỆN ====')
    for p in sorted(hits):
        print(' -', p)

if __name__ == '__main__':
    main()
