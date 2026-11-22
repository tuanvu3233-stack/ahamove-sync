# Chẩn đoán (tạm thời): in chuỗi status_logs (chỉ trạng thái + thời gian) của vài đơn để xác định mốc pickup done / attempt.
# Không in tên, SĐT, địa chỉ, ghi chú, ảnh.
import os, json, time, datetime, requests
from collections import Counter

def ts(v):
    try:
        return datetime.datetime.fromtimestamp(float(v)).strftime('%d/%m %H:%M')
    except Exception:
        return str(v)

def main():
    cfg = json.load(open('config.json', encoding='utf-8')) if os.path.exists('config.json') else {}
    token = os.environ.get('AHAMOVE_TOKEN') or cfg.get('token')
    base = cfg.get('base_url', 'https://api.ahamove.com')
    h = {'Authorization': f'Bearer {token}', 'Referer': 'https://app.ahamove.com/', 'Accept': 'application/json, text/plain, */*',
         'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36'}
    to_t = int(time.time()); fr_t = to_t - 72 * 3600
    keys, seqs, ship = Counter(), Counter(), Counter()
    for st in ['COMPLETED', 'FAILED', 'RETURNED_TO_PARTNER', 'PICKUP_FAILED', 'NEED_RETURN_TO_PARTNER_ASAP', 'TRANSPORTING', 'WAITING_FOR_RO']:
        url = f"{base}/web/api/v2/warehouse/packages?type=1N&status={st}&limit=100&offset=0&from_time={fr_t}&to_time={to_t}"
        groups = requests.get(url, headers=h, timeout=60).json().get('data', [])
        shown = {'3pl': 0, 'aha': 0}
        for g in groups:
            path = g.get('path', [])
            if len(path) < 2:
                continue
            p0 = path[0]
            ship[str(p0.get('shipping_type'))] += 1
            for pt in path[1:]:
                logs = pt.get('status_logs') or []
                for lg in logs:
                    keys.update(lg.keys())
                seq = ' > '.join(lg.get('status', '?') for lg in logs)
                seqs[seq] += 1
                kind = '3pl' if (pt.get('firstmile_phase') or {}).get('vendor_id') else 'aha'
                if shown[kind] < 2:
                    shown[kind] += 1
                    print(f"--- {st} [{kind}] fail_pickup={pt.get('fail_pickup_attempts')} fail_deli={pt.get('fail_delivery_count')} "
                          f"p0.pickup_time={ts(p0.get('pickup_time'))} p0.pickup_fail_time={ts(p0.get('pickup_fail_time'))} complete={ts(pt.get('complete_time'))}")
                    for lg in logs:
                        extra = {k: lg.get(k) for k in lg if k in ('fail_code', 'code', 'reason_code', 'sub_status', 'type')}
                        print(f"    {ts(lg.get('time'))}  {lg.get('status')}  {extra if extra else ''}")
    print('\n=== Các key trong status_logs:', dict(keys))
    print('=== shipping_type:', dict(ship))
    print('=== 25 chuỗi trạng thái phổ biến:')
    for s, n in seqs.most_common(25):
        print(f"{n:5d}  {s}")

if __name__ == '__main__':
    main()
