import time
import datetime
import traceback
from crawler import run_crawler

# Khung giờ chạy: 6h sáng đến 23h đêm, mỗi 2 tiếng 1 lần (giờ Việt Nam)
SCHEDULED_HOURS = [6, 8, 10, 12, 14, 16, 18, 20, 22]

def get_next_run_time():
    now = datetime.datetime.now()
    today_runs = [now.replace(hour=h, minute=0, second=0, microsecond=0) for h in SCHEDULED_HOURS]
    
    # Tìm khung giờ tiếp theo trong ngày
    for r in today_runs:
        if r > now:
            return r
            
    # Nếu đã qua 22h, khung giờ tiếp theo là 6h sáng mai
    tomorrow = now + datetime.timedelta(days=1)
    return tomorrow.replace(hour=SCHEDULED_HOURS[0], minute=0, second=0, microsecond=0)

def main():
    print("=" * 60)
    print("⏱️  KHỞI ĐỘNG HỆ THỐNG CRAWL AHAMOVE THEO LỊCH BIỂU (SCHEDULE)")
    print(f"⏰ Lịch chạy: Mỗi 2 tiếng một lần vào các mốc: {SCHEDULED_HOURS} (từ 6h00 đến 23h00)")
    print("=" * 60)

    # Chạy 1 lần kiểm tra ngay khi khởi động nếu trong khung giờ 6h - 23h
    now_hour = datetime.datetime.now().hour
    if 6 <= now_hour <= 23:
        print(f"\n[KHỞI ĐỘNG] Đang trong khung giờ hoạt động ({now_hour}h). Bắt đầu quét ngay...")
        try:
            run_crawler()
        except Exception as e:
            print(f"[!] Lỗi khi quét ban đầu: {e}")

    while True:
        next_run = get_next_run_time()
        wait_seconds = (next_run - datetime.datetime.now()).total_seconds()
        
        print(f"\n💤 Đang ngủ... Lần quét tiếp theo: {next_run.strftime('%Y-%m-%d %H:%M:%S')} (chờ {int(wait_seconds // 60)} phút)")
        
        if wait_seconds > 0:
            try:
                time.sleep(wait_seconds)
            except KeyboardInterrupt:
                print("\n🛑 Dừng chương trình. Tạm biệt!")
                break

        print(f"\n⏰ ĐẾN GIỜ QUÉT: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        try:
            run_crawler()
        except KeyboardInterrupt:
            print("\n🛑 Dừng chương trình. Tạm biệt!")
            break
        except Exception as e:
            print(f"[!] Lỗi trong phiên quét: {e}")
            traceback.print_exc()

if __name__ == "__main__":
    main()
