# Chẩn đoán: in CẤU TRÚC (tên trường) của vài đơn 3PL để tìm trường thời gian pickup done / giao thất bại.
# Không in tên, SĐT, địa chỉ, ghi chú... chỉ in giá trị của các trường thời gian / trạng thái / mã.
import os, re, json, time, datetime, requests

SAFE = re.compile(r'(time|_at$|date|status|type|code|count|attempt|vendor|phase|step|state|reason|provider|wh_code|is_|fail|num_)', re.I)
PII = re.compile(r'(name|mobile|phone|address|email|remark|note|comment|photo|image|url|link|pop|pod|item|lat|lng|location)', re.I)

def show(v, key='', depth=0, out=None, pre=''):
    if depth > 6:
        return
    p = f"{pre}.{key}" if pre else key
    if isinstance(v, dict):
        for k in sorted(v.keys()):
            show(v[k], k, depth + 1, out, p)
    elif isinstance(v, list):
        out.append(f"{p}: list[{len(v)}]")
        if v:
            show(v[0], '[0]', depth + 1, out, p)
            if len(v) > 1:
                show(v[-1], '[-1]', depth + 1, out, p)
    else:
        k = key.lower()
        if SAFE.search(k) and not PII.search(k) and (isinstance(v, (int, float, bool)) or v is None or (isinstance(v, str) and len(v) <= 60)):
            if isinstance(v, (int, float)) and 1.6e9 < v < 2.0e9:
                v = f"{v} ({datetime.datetime.fromtimestamp(v).strftime('%d/%m %H:%M')})"
            out.append(f"{p} = {v}")
        else:
            out.append(f"{p}: <{type(v).__name__}>")

def main():
    cfg = json.load(open('config.json', encoding='utf-8')) if os.path.exists('config.json') else {}
    token = os.environ.get('AHAMOVE_TOKEN') or cfg.get('token')
    base = cfg.get('base_url', 'https://api.ahamove.com')
    h = {'Authorization': f'Bearer {token}', 'Referer': 'https://app.ahamove.com/', 'Accept': 'application/json, text/plain, */*',
         'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36'}
    to_t = int(time.time()); fr_t = to_t - 72 * 3600
    for st in ['COMPLETED', 'FAILED', 'WAITING_FOR_RO']:
        url = f"{base}/web/api/v2/warehouse/packages?type=1N&status={st}&limit=50&offset=0&from_time={fr_t}&to_time={to_t}"
        groups = requests.get(url, headers=h, timeout=60).json().get('data', [])
        cands = []
        for g in groups:
            path = g.get('path', [])
            if len(path) < 2:
                continue
            pt = next((p for p in path if 'tracking_number' in p), path[-1])
            if (pt.get('firstmile_phase') or {}).get('vendor_id'):
                cands.append((g, path, pt))
        cands.sort(key=lambda x: -(x[2].get('fail_delivery_count') or 0))
        shown = 0
        for g, path, pt in cands[:2]:
            out = []
            show({k: v for k, v in g.items() if k != 'path'}, 'group', 0, out)
            show(path[0], 'path0', 0, out)
            show(pt, 'point', 0, out)
            shown += 1
            print('=' * 30, st, 'mau', shown, '=' * 30)
            print('\n'.join(out))
        print(f"[{st}] số group trang đầu: {len(groups)}, đã in {shown} mẫu 3PL")

if __name__ == '__main__':
    main()
