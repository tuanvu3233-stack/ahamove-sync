# Chẩn đoán tạm thời: tìm giá trị kiểu SGN-BIKE / service / pricing trong dữ liệu. Không in tên, SĐT, địa chỉ.
import os, re, json, time, requests
from collections import Counter, defaultdict
SVC = re.compile(r'^[A-Z]{3}-[A-Z0-9_\-]+$')
PII = re.compile(r'(name|mobile|phone|address|email|remark|note|comment|photo|image|url|link|pop_info|pod_info|pof_info|^lat$|^lng$|_lat$|_lng$|tracking|token|barcode)', re.I)
def walk(v, pre, out):
    if isinstance(v, dict):
        for k, x in v.items(): walk(x, f"{pre}.{k}" if pre else k, out)
    elif isinstance(v, list):
        for x in v[:5]: walk(x, pre + '[]', out)
    else:
        leaf = pre.split('.')[-1]
        if PII.search(leaf): return
        if isinstance(v, str) and (SVC.match(v) or re.search(r'(service|pricing|vehicle|bike|van|truck)', leaf, re.I)):
            out[pre].append(v[:60])
        elif isinstance(v, str) and re.search(r'(BIKE|VAN|TRUCK|SGN-|HAN-)', v):
            out[pre].append(v[:60])
def main():
    cfg = json.load(open('config.json', encoding='utf-8')) if os.path.exists('config.json') else {}
    token = os.environ.get('AHAMOVE_TOKEN') or cfg.get('token'); base = cfg.get('base_url', 'https://api.ahamove.com')
    h = {'Authorization': f'Bearer {token}', 'Referer': 'https://app.ahamove.com/', 'Accept': 'application/json, text/plain, */*', 'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36'}
    to_t = int(time.time()); fr_t = to_t - 72 * 3600
    D = defaultdict(list)
    for st in ['COMPLETED', 'FAILED', 'NEED_RETURN_TO_PARTNER_ASAP', 'WAITING_FOR_RO', 'PICKUP_FAILED', 'IN PROCESS', 'TRANSPORTING']:
        url = f"{base}/web/api/v2/warehouse/packages?type=1N&status={st}&limit=100&offset=0&from_time={fr_t}&to_time={to_t}"
        for g in requests.get(url, headers=h, timeout=60).json().get('data', []):
            walk(g, 'group', D)
    print('=== Trường có giá trị dạng dịch vụ / phương tiện ===')
    if not D: print('KHÔNG TÌM THẤY')
    for k in sorted(D):
        c = Counter(D[k]); print(f"{k}: " + ', '.join(f'{v} ({n})' for v, n in c.most_common(10)))
if __name__ == '__main__': main()
