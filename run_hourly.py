import time
import datetime
import traceback
from crawler import run_crawler

INTERVAL_SECONDS = 3600 # 1 tiếng = 3600 giây

def main():
    print("=" * 60)
    print("⏱️  KHỞI ĐỘNG HỆ THỐNG TỰ ĐỘNG CRAWL AHAMOVE ĐỊNH KỲ (HOURLY)")
    print(f"⏰ Chu kỳ: Chạy mỗi {INTERVAL_SECONDS // 60} phút (1 tiếng một lần)")
    print("=" * 60)

    iteration = 1
    while True:
        print(f"\n[LẦN CHẠY #{iteration}] - Bắt đầu lúc: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        try:
            run_crawler()
        except KeyboardInterrupt:
            print("\n🛑 Người dùng dừng chương trình. Tạm biệt!")
            break
        except Exception as e:
            print(f"[!] Gặp lỗi trong phiên chạy #{iteration}: {e}")
            traceback.print_exc()

        next_run = datetime.datetime.now() + datetime.timedelta(seconds=INTERVAL_SECONDS)
        print(f"💤 Đang ngủ... Lần quét tiếp theo sẽ diễn ra lúc: {next_run.strftime('%H:%M:%S')}")
        iteration += 1
        
        try:
            time.sleep(INTERVAL_SECONDS)
        except KeyboardInterrupt:
            print("\n🛑 Người dùng dừng chương trình. Tạm biệt!")
            break

if __name__ == "__main__":
    main()
