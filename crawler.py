import os
import sys
import json
import time
import datetime
import re
import requests
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
import threading

# Chạy trên GitHub Actions (SKIP_FILES=1): bỏ bước xuất file JSON/CSV/Excel để chạy nhanh, đỡ tốn phút
SKIP_FILES = os.environ.get('SKIP_FILES') == '1'
# Tải trước nhiều trang cùng lúc cho mỗi trạng thái (thay vì tải lần lượt từng trang)
PREFETCH = int(os.environ.get('PREFETCH_PAGES', '6'))
POOL = ThreadPoolExecutor(max_workers=PREFETCH)

# Regex loại bỏ ký tự điều khiển không hợp lệ trong Excel XML
ILLEGAL_CHARACTERS_RE = re.compile(r'[\000-\010]|[\013-\014]|[\016-\037]')

def clean_for_excel(val):
    if isinstance(val, str):
        return ILLEGAL_CHARACTERS_RE.sub('', val)
    return val

# Bảng map 18 trạng thái từ code hệ thống sang tên hiển thị Tiếng Việt trên giao diện
STATUS_DICT = {
    "VERIFYING": "Chờ xác nhận",
    "PICKUP_FAILED": "Lấy hàng thất bại",
    "TRANSPORTING": "Đang về kho",
    "TRANSITING": "Đang luân chuyển",
    "WAITING_FOR_RO": "Đơn chờ tối ưu",
    "NEED_RETURN_TO_PARTNER_EOD": "Trả hàng vào cuối ngày",
    "WH_PENDING": "Xử lý sau",
    "IDLE": "Chờ xử lý theo giờ",
    "ASSIGNING": "Đang tìm",
    "ACCEPTED": "Đã nhận",
    "IN PROCESS": "Đang thực hiện",
    "FAILED": "Giao hàng thất bại",
    "RETURN_PICKING": "Đã tạo chuyển trả hàng",
    "RETURNING": "Đang trả hàng",
    "RETURN_FAILED": "Trả hàng thất bại",
    "RETURNED_TO_PARTNER": "Đã trả hàng thành công",
    "COMPLETED": "Giao thành công",
    "NEED_RETURN_TO_PARTNER_ASAP": "Đã huỷ"
}

# Ghi lại lỗi khi tải dữ liệu: nếu có lỗi thì KHÔNG đẩy lên Google Sheet (tránh xoá sheet rồi ghi dữ liệu thiếu)
FETCH_ERRORS = []

_TOKEN_LOCK = threading.Lock()

def _refresh_info():
    """Thông tin gia hạn token lưu trong GitHub Secret AHAMOVE_REFRESH (JSON: refresh_token, mobile, imei, type)."""
    raw = os.environ.get('AHAMOVE_REFRESH', '').strip()
    if not raw:
        return None
    try:
        info = json.loads(raw)
    except Exception:
        raise RuntimeError("Secret AHAMOVE_REFRESH không đúng định dạng JSON")
    if isinstance(info, dict) and isinstance(info.get('data'), dict):
        info = info['data']
    if not isinstance(info, dict):
        raise RuntimeError("Secret AHAMOVE_REFRESH phải là JSON dạng {...}")
    rt = info.get('refresh_token') or info.get('refreshToken')
    mob = info.get('mobile') or info.get('cid') or info.get('phone')
    if not mob and info.get('token'):
        try:
            import base64
            p = str(info['token']).split('.')[1]
            p += '=' * (-len(p) % 4)
            jw = json.loads(base64.urlsafe_b64decode(p))
            mob = jw.get('cid') or jw.get('mobile')
            info.setdefault('imei', jw.get('imei', ''))
        except Exception:
            pass
    if not rt or not mob:
        raise RuntimeError("Secret AHAMOVE_REFRESH thiếu refresh_token hoặc mobile (khoá hiện có: %s)" % sorted(info.keys()))
    info['refresh_token'], info['mobile'] = rt, mob
    return info

def refresh_access_token(base_url='https://api.ahamove.com'):
    """Tự lấy access token mới (hạn ~5 phút) từ refresh_token, không cần nhập token tay."""
    info = _refresh_info()
    if not info:
        return None
    body = {'refresh_token': str(info['refresh_token']), 'type': info.get('type', 'web'),
            'mobile': str(info['mobile']), 'imei': str(info.get('imei', ''))}
    r = requests.post(f"{base_url}/api/v3/public/user/token/refresh", json=body, timeout=30,
                      headers={'Accept': 'application/json', 'Referer': 'https://app.ahamove.com/'})
    if r.status_code != 200:
        raise RuntimeError(f"Gia hạn token thất bại: HTTP {r.status_code} {r.text[:150]} "
                           "-> đăng nhập lại web Ahamove và cập nhật secret AHAMOVE_REFRESH")
    data = r.json()
    data = data.get('data', data) if isinstance(data, dict) else {}
    tok = data.get('token')
    if not tok:
        raise RuntimeError("API gia hạn không trả về token")
    print("🔑 Đã tự gia hạn token Ahamove")
    return tok

# ---- Tự đăng nhập bằng SĐT + passcode (secret AHAMOVE_LOGIN, JSON: mobile, passcode, imei tuỳ chọn) ----
# Ahamove web hiện chỉ cấp token 5 phút + refresh_token ngắn hạn → mỗi lần chạy tự đăng nhập lấy token mới.
AHA_RSA_PUB = """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAmEifcFQf5EkH/7L/GwEx
K/G5NS8v0BEHNbULGquwDq5ep+S+oASiACFWlrqlV3nfRUIw62HVsi9RX07ljZL3
nVe/n0HxdAaiGUctgyZT8ZiJpsOKPpLHg7O1JjefMqnCs9yClEnzCJ+WkZZLp8V3
1ojQFAoemy0nYQqJ+kqYNTE6CR+yEo/R1OtjZWSsdhVFXN06pbm/u/7T7pd6vtMC
Wlz1frPHGt8JzTAE+uIRH38waOE0dawWSvZT1M86aZaTWEpIgGHoNArqzkaj/Ihj
nJoJ3/n+K2mANlHjCss1UZKHL1NMjlBTY30ejP8ZzUDjdoW03/YQVNUHiYkoGJFE
uwIDAQAB
-----END PUBLIC KEY-----
"""

def _login_info():
    raw = os.environ.get('AHAMOVE_LOGIN', '').strip()
    if not raw:
        return None
    try:
        info = json.loads(raw)
    except Exception:
        raise RuntimeError("Secret AHAMOVE_LOGIN không đúng định dạng JSON")
    if not isinstance(info, dict) or not info.get('mobile') or not info.get('passcode'):
        raise RuntimeError("Secret AHAMOVE_LOGIN thiếu mobile hoặc passcode (khoá hiện có: %s)" % (sorted(info.keys()) if isinstance(info, dict) else type(info).__name__))
    return info

def _err(r):
    try:
        j = r.json()
        return (f"{j.get('code', '')} {j.get('title', '') or j.get('description', '')}")[:160]
    except Exception:
        return r.text[:160]

def login_with_passcode(base_url='https://api.ahamove.com'):
    info = _login_info()
    if not info:
        return None
    import base64
    import rsa
    mobile, code = str(info['mobile']).strip(), str(info['passcode']).strip()
    # Ahamove chỉ cho đăng nhập passcode trên thiết bị đã từng đăng nhập (thiết bị lạ chỉ có OTP) → dùng mã thiết bị web đã đăng nhập
    imei = str(info.get('imei') or 'RLStew5alVIBezC804Gi')
    hdr = {'Accept': 'application/json', 'Content-Type': 'application/json',
           'Referer': 'https://app.ahamove.com/', 'Origin': 'https://app.ahamove.com'}
    # Bước 1 (giống web): hỏi các cách đăng nhập của SĐT trên thiết bị này
    r = requests.post(f"{base_url}/v4/auth/methods", json={'mobile': mobile, 'client_type': 'user', 'device_type': 'web', 'imei': imei}, headers=hdr, timeout=30)
    methods = (r.json() or {}).get('login_methods', []) if r.status_code == 200 else []
    print(f"🔐 Đăng nhập bước 1: HTTP {r.status_code}, cách đăng nhập: {methods or _err(r)}")
    if 'passcode' not in methods:
        raise RuntimeError("Thiết bị này không được đăng nhập bằng passcode (chỉ có OTP) → đăng nhập web Ahamove 1 lần rồi cập nhật imei trong secret AHAMOVE_LOGIN")
    ver = {'mobile': mobile, 'client_type': 'user', 'device_type': 'web', 'imei': imei, 'code': code,
           'login_method': 'passcode', 'push': 'web', 'fcm': True}
    r2 = requests.post(f"{base_url}/v4/auth/verify", json=ver, headers=hdr, timeout=30)
    if r2.status_code != 200:
        raise RuntimeError(f"Đăng nhập thất bại: HTTP {r2.status_code} {_err(r2)}")
    d = r2.json()
    d = d.get('data', d) if isinstance(d, dict) else {}
    tok = d.get('token')
    if not tok:
        raise RuntimeError("Đăng nhập không trả về token (khoá: %s)" % sorted(d.keys()))
    print("🔑 Đã tự đăng nhập Ahamove bằng passcode")
    return tok

def get_fresh_token():
    """Ưu tiên tự đăng nhập (AHAMOVE_LOGIN); lỗi thì thử gia hạn bằng refresh_token (AHAMOVE_REFRESH)."""
    if os.environ.get('AHAMOVE_LOGIN', '').strip():
        try:
            return login_with_passcode()
        except Exception as e:
            if not os.environ.get('AHAMOVE_REFRESH', '').strip():
                raise
            print(f"⚠️ {e} → thử gia hạn bằng refresh_token")
    return refresh_access_token()

def get_with_retry(url, headers, tries=3, auth_tries=4):
    """Gọi API Ahamove, thử lại tối đa 3 lần nếu lỗi mạng / lỗi máy chủ.
    Token hết hạn / bị thay (401) thì đăng nhập lại rồi gọi lại, tối đa auth_tries lần.
    Nhiều luồng tải song song: chỉ luồng đầu tiên đăng nhập lại, các luồng khác dùng luôn token mới
    (mỗi lần đăng nhập làm token cũ mất hiệu lực, nên không để nhiều luồng cùng đăng nhập)."""
    last = None
    i = a = 0
    while i < tries:
        try:
            r = requests.get(url, headers=headers, timeout=30)
            if r.status_code == 401 and a < auth_tries and (os.environ.get('AHAMOVE_LOGIN', '').strip() or _refresh_info()):
                used = r.request.headers.get('Authorization')
                with _TOKEN_LOCK:
                    if headers.get('Authorization') == used:
                        headers['Authorization'] = f"Bearer {get_fresh_token()}"
                a += 1
                time.sleep(0.5 * a)
                continue
            if r.status_code == 200 or r.status_code in (401, 403):
                return r
            last = f"HTTP {r.status_code}: {r.text[:100]}"
        except Exception as e:
            last = str(e)
        i += 1
        print(f"    [~] Thử lại lần {i}/{tries} ({last})")
        time.sleep(3 * i)
    raise RuntimeError(last)

def load_config():
    config_path = os.path.join(os.path.dirname(__file__), 'config.json')
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Không tìm thấy file config tại {config_path}")
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def format_timestamp(ts):
    if not ts:
        return ""
    try:
        return datetime.datetime.fromtimestamp(float(ts)).strftime('%d/%m/%Y %H:%M:%S')
    except Exception:
        return str(ts)

def parse_status_logs(point):
    """Lấy các mốc từ lịch sử trạng thái (status_logs) của kiện hàng."""
    logs = sorted((lg for lg in (point.get('status_logs') or []) if lg.get('time')), key=lambda x: float(x.get('time') or 0))
    out = {'pu_done': None, 'pu_first': None, 'pu_first_code': '', 'dl_first': None, 'dl_first_result': '', 'dl_first_code': '', 'cancel_by': '', 'dl_last': None, 'dl_last_result': '', 'dl_last_code': ''}
    first_pf = None
    for lg in logs:
        st, t = lg.get('status'), lg.get('time')
        if st == 'PICKUP_FAILED' and first_pf is None and out['pu_done'] is None:
            first_pf = lg
        elif st == 'TRANSPORTING' and out['pu_done'] is None:
            out['pu_done'] = t
        elif st in ('FAILED', 'COMPLETED') and out['pu_done'] is not None and out['dl_first'] is None:
            out['dl_first'] = t
            out['dl_first_result'] = st
            out['dl_first_code'] = lg.get('fail_code', '') if st == 'FAILED' else ''
        elif st == 'NEED_RETURN_TO_PARTNER_ASAP' and lg.get('cancelled_by'):
            out['cancel_by'] = str(lg.get('cancelled_by'))
        # Lượt giao gần nhất (FAILED hoặc COMPLETED) sau khi đã lấy hàng
        if st in ('FAILED', 'COMPLETED') and out['pu_done'] is not None:
            out['dl_last'] = t
            out['dl_last_result'] = st
            out['dl_last_code'] = lg.get('fail_code', '') if st == 'FAILED' else ''
    if first_pf is not None and (out['pu_done'] is None or float(first_pf['time']) <= float(out['pu_done'])):
        out['pu_first'] = first_pf['time']
        out['pu_first_code'] = first_pf.get('fail_code', '')
    else:
        out['pu_first'] = out['pu_done']
    if out['dl_first_result'] == 'FAILED' and not out['dl_first_code'] and (point.get('fail_delivery_count') or 0) == 1:
        out['dl_first_code'] = point.get('fail_code', '')
    if out['dl_last_result'] == 'FAILED' and not out['dl_last_code']:
        out['dl_last_code'] = point.get('fail_code', '')
    return out

def fetch_packages_for_status(base_url, headers, status_key, from_time, to_time, page_limit=100, delay=0.2):
    status_vn = STATUS_DICT.get(status_key, status_key)
    all_packages = []
    raw_groups = []
    page = 0

    print(f"--> Đang quét tab: [{status_vn}] (code: {status_key})...")
    def _url(p):
        return (
            f"{base_url}/web/api/v2/warehouse/packages"
            f"?type=1N&status={requests.utils.quote(status_key)}"
            f"&limit={page_limit}&offset={p}"
            f"&from_time={from_time}&to_time={to_time}"
        )
    prefetched = {}
    def _get_page(p):
        # Gửi cùng lúc PREFETCH trang tiếp theo, dùng dần theo thứ tự
        if p not in prefetched:
            for q in range(p, p + PREFETCH):
                prefetched[q] = POOL.submit(get_with_retry, _url(q), headers)
        return prefetched.pop(p).result()

    while True:
        try:
            resp = _get_page(page)
            if resp.status_code != 200:
                print(f"    [!] Lỗi HTTP {resp.status_code} khi tải status {status_key} tại trang {page}: {resp.text[:100]}")
                FETCH_ERRORS.append(f"{status_key} trang {page}: HTTP {resp.status_code}")
                break
            
            res_json = resp.json()
            groups = res_json.get('data', [])
            if not groups:
                break
            
            raw_groups.extend(groups)
            batch_packages_count = 0

            for group in groups:
                path = group.get('path', [])
                if not path:
                    continue

                # Điểm đầu tiên (index 0) là thông tin người gửi / điểm lấy hàng
                pickup_info = path[0] if len(path) > 0 else {}
                sender_name = pickup_info.get('name', '')
                sender_phone = pickup_info.get('mobile', '')
                pickup_address = pickup_info.get('address', '')
                pickup_fail_comment = pickup_info.get('pickup_fail_comment', '')
                pickup_proof = pickup_info.get('pop_fail_info', '')

                # Các điểm tiếp theo hoặc các điểm có tracking_number là kiện hàng
                for idx, point in enumerate(path):
                    # Bỏ qua điểm lấy hàng
                    if idx == 0 and 'tracking_number' not in point:
                        continue
                    
                    # Thu thập chi tiết từng món hàng
                    items_desc = []
                    for item in point.get('items', []):
                        items_desc.append(f"{item.get('name', '')} (SL: {item.get('num', 1)}, Giá: {item.get('price', 0):,})")
                    items_str = "; ".join(items_desc)

                    # Xác định 3PL vendor
                    vendor_id = ""
                    firstmile = point.get('firstmile_phase') or {}
                    lastmile = point.get('lastmile_phase') or {}
                    if firstmile.get('vendor_id'):
                        vendor_id = firstmile.get('vendor_id')
                    elif lastmile.get('vendor_id'):
                        vendor_id = lastmile.get('vendor_id')

                    # Thông tin kho
                    wh_info = point.get('wh_info') or {}

                    # Đóng gói dữ liệu dạng phẳng (flat) cho Excel
                    _create_ts = point.get('create_time') or point.get('request_time')
                    _date_str = ""
                    if _create_ts:
                        try:
                            _date_str = datetime.datetime.fromtimestamp(float(_create_ts)).strftime('%d/%m/%Y')
                        except Exception:
                            pass

                    # Thời gian hoàn thành / huỷ
                    _complete_time = format_timestamp(point.get('complete_time'))
                    _cancel_time   = format_timestamp(point.get('cancel_time'))

                    # Proof of delivery (ảnh giao hàng thành công)
                    _pod = point.get('proof_of_delivery') or {}
                    _pod_photos = "; ".join((_pod.get('photo') or [])[:3])
                    _pod_goods  = "; ".join((_pod.get('goods') or [])[:3])

                    # Sorting code (mã phân loại tuyến)
                    _sorting_code = point.get('sorting_code', '')

                    # Email người nhận
                    _email = point.get('email', '')

                    # Cân nặng tính phí
                    _billable_weight = point.get('billable_weight', 0)

                    # Địa chỉ kho
                    _wh_address = wh_info.get('wh_address', '')

                    # Lastmile delivery provider
                    _delivery_provider = lastmile.get('delivery_provider', '')

                    # Firstmile fee
                    _firstmile_fee = firstmile.get('total_fee', '')

                    # Thời gian lấy hàng thành công / thất bại (từ pickup point)
                    _pickup_time      = format_timestamp(pickup_info.get('pickup_time'))
                    _pickup_fail_time = format_timestamp(pickup_info.get('pickup_fail_time'))
                    _pickup_fail_code = pickup_info.get('pickup_fail_code', '')
                    # Các mốc thời gian lấy từ lịch sử trạng thái (đúng cho cả đơn Ahamove tự lấy và đơn 3PL)
                    _lg = parse_status_logs(point)

                    # Shipping type (loại dịch vụ)
                    _shipping_type = pickup_info.get('shipping_type', '')

                    # Seller info
                    _seller_id         = pickup_info.get('seller_id', '')
                    _seller_short_code = pickup_info.get('seller_short_code', '')

                    pkg_row = {
                        "Mã kiện hàng":           point.get('tracking_number') or point.get('_id', ''),
                        "Ngày":                    _date_str,
                        "Trạng thái":              status_vn,
                        "Mã trạng thái":           status_key,
                        "Người gửi":               sender_name,
                        "SĐT người gửi":           sender_phone,
                        "Địa chỉ lấy hàng":        pickup_address,
                        "Người nhận":              point.get('name', ''),
                        "SĐT người nhận":          point.get('mobile', ''),
                        "Email người nhận":        _email,
                        "Địa chỉ giao hàng":       point.get('address', ''),
                        "Tiền thu hộ (COD)":       point.get('cod', 0),
                        "Giá trị hàng":            point.get('item_value', 0),
                        "Ghi chú đơn":             point.get('remarks', ''),
                        "Kho phụ trách":           wh_info.get('wh_name', ''),
                        "Mã kho":                  wh_info.get('wh_code', ''),
                        "Địa chỉ kho":             _wh_address,
                        "3PL Vendor (Lấy hàng)":   firstmile.get('vendor_id', ''),
                        "3PL Vendor (Giao hàng)":  lastmile.get('vendor_id', ''),
                        "Đơn vị giao (Lastmile)":  _delivery_provider,
                        "Phí Firstmile":           _firstmile_fee,
                        "Mã phân loại tuyến":      _sorting_code,
                        "Loại dịch vụ":            _shipping_type,
                        "Seller ID":               _seller_id,
                        "Seller Code":             _seller_short_code,
                        "Số lần lấy thất bại":     point.get('fail_pickup_attempts', 0),
                        "Mã lỗi lấy thất bại":     _pickup_fail_code,
                        "Lý do thất bại / huỷ":    point.get('cancel_comment') or point.get('fail_comment') or pickup_fail_comment,
                        "Số lần giao thất bại":    point.get('fail_delivery_count', 0),
                        "Thời gian tạo đơn":       format_timestamp(point.get('create_time') or point.get('request_time')),
                        "Thời gian lấy hàng":      _pickup_time,
                        "Thời gian lấy thất bại":  _pickup_fail_time,
                        "Thời gian hoàn thành":    _complete_time,
                        "Thời gian huỷ":           _cancel_time,
                        "Thời gian pickup done":   format_timestamp(_lg['pu_done']),
                        "Thời gian lấy lần đầu":   format_timestamp(_lg['pu_first']),
                        "Mã lỗi lấy lần đầu":      _lg['pu_first_code'],
                        "Thời gian giao lần đầu":  format_timestamp(_lg['dl_first']),
                        "Kết quả giao lần đầu":    _lg['dl_first_result'],
                        "Mã lỗi giao lần đầu":     _lg['dl_first_code'],
                        "Mã lỗi giao":             point.get('fail_code', ''),
                        "Huỷ bởi":                 _lg['cancel_by'],
                        "Partner":                 point.get('partner', ''),
                        "Chế độ vận hành":         point.get('operation_mode', ''),
                        "Cân nặng (gram)":         point.get('weight', 0),
                        "Cân nặng tính phí (gram)":_billable_weight,
                        "Kích thước (DxRxC)":      f"{point.get('length', 0)}x{point.get('width', 0)}x{point.get('height', 0)}",
                        "Chi tiết sản phẩm":       items_str,
                        "Link ảnh giao hàng (POD)": _pod_photos,
                        "Link ảnh hàng hoá (POD)": _pod_goods,
                        "Link ảnh bằng chứng lấy": point.get('pop_info') or pickup_proof,
                        "ID đơn hệ thống":         point.get('_id', ''),
                        "Thời gian giao lần cuối": format_timestamp(_lg['dl_last']),
                        "Mã lỗi giao lần cuối":    _lg['dl_last_code']
                    }
                    all_packages.append(pkg_row)
                    batch_packages_count += 1

            if batch_packages_count == 0:
                break

            page += 1
            if batch_packages_count < page_limit:
                # Đã lấy hết trang cuối cùng
                break

            if page % PREFETCH == 0:
                time.sleep(delay)

        except Exception as e:
            print(f"    [!] Ngoại lệ khi tải {status_key} trang {page}: {e}")
            FETCH_ERRORS.append(f"{status_key} trang {page}: {e}")
            break

    print(f"    => Xong tab [{status_vn}]: Tổng cộng {len(all_packages)} đơn.")
    return all_packages, raw_groups

def push_to_google_sheet(webhook_url, df, batch_size=4000):
    if not webhook_url:
        return
    print(f"🌐 Đang đồng bộ {len(df)} dòng dữ liệu lên Google Sheets...")
    # Chuẩn bị header và rows
    columns = list(df.columns)
    # Thay NaN thành rỗng
    clean_df = df.fillna('')
    all_rows = clean_df.values.tolist()

    # Gửi theo từng batch để không bị quá tải Apps Script
    total_rows = len(all_rows)
    for start_idx in range(0, total_rows, batch_size):
        chunk = all_rows[start_idx:start_idx + batch_size]
        is_first_chunk = (start_idx == 0)
        payload = {
            "is_first": is_first_chunk,
            "headers": columns if is_first_chunk else [],
            "rows": chunk,
            "start_row": start_idx + 2 # Dòng 1 luôn là tiêu đề, dữ liệu bắt đầu từ dòng 2
        }
        # Thử lại tối đa 3 lần mỗi đợt; hỏng hẳn thì báo lỗi để GitHub Actions hiện dấu đỏ
        ok, last = False, None
        for attempt in range(3):
            try:
                r = requests.post(webhook_url, json=payload, allow_redirects=True, timeout=120)
                body = r.text[:200]
                if r.status_code == 200 and '"error"' not in body:
                    ok = True
                    break
                last = f"HTTP {r.status_code}: {body}"
            except Exception as e:
                last = str(e)
            print(f"    [~] Gửi lại đợt từ dòng {start_idx + 1} (lần {attempt + 1}/3): {last}")
            time.sleep(5 * (attempt + 1))
        if not ok:
            raise RuntimeError(f"Không gửi được dữ liệu lên Google Sheet tại dòng {start_idx + 1}: {last}")
        print(f"    ✓ Đã gửi dòng {start_idx + 1} -> {min(start_idx + batch_size, total_rows)} / {total_rows}")
    print("✅ Hoàn tất đồng bộ lên Google Sheets!")

def run_crawler():
    start_time = time.time()
    config = load_config()

    # Ưu tiên token trong GitHub Secrets (biến môi trường AHAMOVE_TOKEN), không có mới dùng config.json
    # Tự gia hạn token từ refresh_token (secret AHAMOVE_REFRESH); không có thì dùng token cũ như trước
    token = get_fresh_token() or os.environ.get('AHAMOVE_TOKEN') or config.get('token')
    base_url = config.get('base_url', 'https://api.ahamove.com')
    lookback_hours = config.get('lookback_hours', 24)
    page_limit = config.get('page_limit', 100)
    delay = config.get('delay_between_requests', 0.2)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    output_cfg = config.get('output_dir', './data')
    if not os.path.isabs(output_cfg):
        output_dir = os.path.join(base_dir, output_cfg)
    else:
        output_dir = output_cfg
    os.makedirs(output_dir, exist_ok=True)

    headers = {
        'Authorization': f"Bearer {token}",
        'Referer': 'https://app.ahamove.com/',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*'
    }

    # Tính khoảng thời gian (mặc định 24h gần nhất như trên web)
    to_time = int(time.time())
    from_time = to_time - (lookback_hours * 3600)
    now_str = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    time_label = datetime.datetime.now().strftime('%d/%m/%Y %H:%M:%S')

    print("=" * 60)
    print(f"🚀 BẮT ĐẦU CRAWL DỮ LIỆU WAREHOUSE AHAMOVE")
    print(f"🕒 Thời điểm chạy: {time_label}")
    print(f"📅 Khung giờ: {format_timestamp(from_time)} -> {format_timestamp(to_time)}")
    print("=" * 60)

    all_data_by_status = {}
    raw_json_dump = {}
    flat_rows = []

    # Duyệt qua toàn bộ 18 tab
    for status_key in STATUS_DICT.keys():
        pkgs, raw_groups = fetch_packages_for_status(
            base_url=base_url,
            headers=headers,
            status_key=status_key,
            from_time=from_time,
            to_time=to_time,
            page_limit=page_limit,
            delay=delay
        )
        if pkgs:
            all_data_by_status[status_key] = pkgs
            flat_rows.extend(pkgs)
        if raw_groups:
            raw_json_dump[status_key] = raw_groups

    total_count = len(flat_rows)
    print("-" * 60)
    print(f"📊 TỔNG KẾT: Đã lấy thành công {total_count} đơn hàng từ tất cả các tab.")

    if total_count == 0:
        raise RuntimeError("Không có dữ liệu nào được trả về. Kiểm tra lại Token hoặc kết nối.")

    t_fetch = round(time.time() - start_time, 1)
    print(f"⏱️  Tải dữ liệu mất {t_fetch} giây")
    df_all = pd.DataFrame(flat_rows).map(clean_for_excel)

    if not SKIP_FILES:
        save_files(output_dir, now_str, raw_json_dump, df_all, all_data_by_status)

    # 3. Đẩy dữ liệu vào Google Sheet (nếu có cấu hình webhook)
    google_sheet_webhook = os.environ.get('SHEET_WEBHOOK') or config.get('google_sheet_webhook')
    if FETCH_ERRORS:
        # Dữ liệu tải về bị thiếu -> giữ nguyên dữ liệu cũ trên Google Sheet, báo lỗi
        raise RuntimeError(f"Có {len(FETCH_ERRORS)} lỗi khi tải dữ liệu, không cập nhật Google Sheet: {FETCH_ERRORS[:5]}")
    if google_sheet_webhook:
        t0 = time.time()
        push_to_google_sheet(google_sheet_webhook, df_all)
        print(f"⏱️  Đẩy lên Google Sheet mất {round(time.time() - t0, 1)} giây")

    elapsed = round(time.time() - start_time, 1)
    print(f"✅ Hoàn thành toàn bộ quy trình trong {elapsed} giây!")
    print("=" * 60)

def save_files(output_dir, now_str, raw_json_dump, df_all, all_data_by_status):
    # 1. Lưu file JSON Raw (chứa 100% dữ liệu gốc không bị thiếu trường nào)
    json_filename = f"ahamove_raw_{now_str}.json"
    json_path = os.path.join(output_dir, json_filename)
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(raw_json_dump, f, ensure_ascii=False, indent=2)
    print(f"💾 Đã lưu RAW JSON tại: {json_path}")

    # 2. Lưu file Excel đa Sheet (Sheet Tổng hợp + Sheet từng trạng thái)
    excel_filename = f"ahamove_orders_{now_str}.xlsx"
    excel_path = os.path.join(output_dir, excel_filename)

    # 2.1 Xuất file CSV (luôn an toàn, nhẹ và mở nhanh)
    csv_filename = f"ahamove_orders_{now_str}.csv"
    csv_path = os.path.join(output_dir, csv_filename)
    df_all.to_csv(csv_path, index=False, encoding='utf-8-sig')
    print(f"📄 Đã xuất file CSV tại: {csv_path}")

    # 2.2 Xuất file Excel nhiều Sheet
    with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
        df_all.to_excel(writer, sheet_name="Tất Cả Đơn", index=False)

        # Các sheet con cho từng trạng thái có dữ liệu
        for status_key, items in all_data_by_status.items():
            sheet_title = STATUS_DICT.get(status_key, status_key)[:30] # Excel giới hạn tên sheet tối đa 31 ký tự
            df_sub = pd.DataFrame(items).map(clean_for_excel)
            df_sub.to_excel(writer, sheet_name=sheet_title, index=False)

    print(f"📊 Đã xuất file Excel tại: {excel_path}")

    # 4. Tạo 1 bản copy tên cố định 'ahamove_latest.xlsx' để dễ dàng liên kết dữ liệu
    latest_excel_path = os.path.join(output_dir, "ahamove_latest.xlsx")
    try:
        import shutil
        shutil.copyfile(excel_path, latest_excel_path)
        print(f"🔗 Đã cập nhật file mới nhất tại: {latest_excel_path}")
    except Exception as e:
        pass

if __name__ == "__main__":
    try:
        run_crawler()
    except Exception as e:
        print(f"❌ LỖI: {e}")
        sys.exit(1)
