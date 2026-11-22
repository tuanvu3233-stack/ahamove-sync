# Chẩn đoán tạm thời: liệt kê tên trường + giá trị phổ biến của các trường partner / dịch vụ / phương tiện. Không in tên, SĐT, địa chỉ.
import os, re, json, time, requests
from collections import Counter, defaultdict
PII = re.compile(r'(name|mobile|phone|address|email|remark|note|comment|photo|image|url|link|pop|pod_info|item|^lat$|^lng$|_lat$|_lng$|location|tracking|_id$|^id$|token|seller_code|short_code|barcode)', re.I)
PFX = re.compile(r'^[A-Za-z_\-]+')
SHOW = ('tracking_number',)
def walk(v, pre, out):
    if isinstance(v, dict):
        for k, x in v.items(): walk(x, f"{pre}.{k}" if pre else k, out)
    elif isinstance(v, list):
        out[pre + '[]'].append(f"list{len(v)}")
        for x in v[:2]: walk(x, pre + '[]', out)
    else:
        leaf = pre.split('.')[-1]
        if leaf in SHOW and isinstance(v, str):
            m = PFX.match(v); out[pre + ' (prefix)'].append(m.group(0) if m else '<digits>')
        elif PII.search(leaf): out[pre].append('<hidden>')
        elif isinstance(v, str) and len(v) > 40: out[pre].append('<long str>')
        else: out[pre].append(v if not isinstance(v, float) else round(v, 0))
def main():
    cfg = json.load(open('config.json', encoding='utf-8')) if os.path.exists('config.json') else {}
    token = os.environ.get('AHAMOVE_TOKEN') or cfg.get('token'); base = cfg.get('base_url', 'https://api.ahamove.com')
    h = {'Authorization': f'Bearer {token}', 'Referer': 'https://app.ahamove.com/', 'Accept': 'application/json, text/plain, */*', 'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36'}
    to_t = int(time.time()); fr_t = to_t - 72 * 3600
    G, P0, PT = defaultdict(list), defaultdict(list), defaultdict(list)
    for st in ['COMPLETED', 'FAILED', 'NEED_RETURN_TO_PARTNER_ASAP', 'WAITING_FOR_RO', 'PICKUP_FAILED']:
        url = f"{base}/web/api/v2/warehouse/packages?type=1N&status={st}&limit=100&offset=0&from_time={fr_t}&to_time={to_t}"
        for g in requests.get(url, headers=h, timeout=60).json().get('data', []):
            walk({k: v for k, v in g.items() if k != 'path'}, 'group', G)
            path = g.get('path', [])
            if path: walk(path[0], 'path0', P0)
            for pt in path[1:]:
                pt = {k: v for k, v in pt.items() if k not in ('status_logs', 'items', 'package_detail')}
                walk(pt, 'point', PT)
    for name, D in (('GROUP', G), ('PATH0 (pickup point)', P0), ('POINT (package)', PT)):
        print('=' * 20, name, '=' * 20)
        for k in sorted(D):
            c = Counter(str(x) for x in D[k]); top = ', '.join(f"{v} ({n})" for v, n in c.most_common(6))
            print(f"{k}: {top}")
if __name__ == '__main__': main()
