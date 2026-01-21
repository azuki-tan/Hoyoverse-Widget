import sys
import os
import time
import shutil
import tarfile
import subprocess
import sqlite3
import configparser
import platform
import stat
import ctypes  # Thay thế tkinter để hiện thông báo trên Windows

# --- KIỂM TRA MODE CHẠY ---
if len(sys.argv) < 2 or sys.argv[1] != "--get-data":
    sys.exit(0)

# --- CẤU HÌNH HỆ THỐNG ---
CURRENT_OS = platform.system()
IS_WINDOWS = (CURRENT_OS == "Windows")

# --- HÀM HIỆN THÔNG BÁO (KHÔNG DÙNG TKINTER) ---
def show_message(title, content, style="info"):
    """
    Hiện popup thông báo sử dụng Windows API (ctypes)
    style: 'info', 'warning', 'error'
    """
    print(f"[{title.upper()}] {content}") # In ra console để debug
    
    if IS_WINDOWS:
        # Styles: 0=OK, 16=Critical, 48=Warning, 64=Info
        type_code = 0
        if style == "error": type_code = 16
        elif style == "warning": type_code = 48
        elif style == "info": type_code = 64
        
        try:
            ctypes.windll.user32.MessageBoxW(0, content, title, type_code)
        except:
            pass # Nếu lỗi thì thôi, đã in ra console rồi

# --- CẤU HÌNH ĐƯỜNG DẪN ---
CURRENT_DIR = os.getcwd()

def get_appdata_dir():
    try:
        path = os.environ.get('APPDATA')
        if not path:
            home = os.path.expanduser("~")
            path = os.path.join(home, 'AppData', 'Roaming') if sys.platform == "win32" else \
                   (os.path.join(home, 'Library', 'Application Support') if sys.platform == "darwin" else \
                    os.environ.get('XDG_CONFIG_HOME', os.path.join(home, '.config')))
        widget_dir = os.path.join(path, "Hoyoverse_Widget")
        os.makedirs(widget_dir, exist_ok=True)
        return widget_dir
    except Exception:
        return os.path.dirname(os.path.abspath(__file__))

SETTINGS_PATH = os.path.join(get_appdata_dir(), 'settings.ini')
# Đường dẫn đích để lưu file cookie cho Battle Chronicle
DEST_FINAL_COOKIE = os.path.join(get_appdata_dir(), 'cookies.sqlite')

ZEN_ROOT = os.path.join(CURRENT_DIR, "Zen-Browser")
DATA_ARCHIVE = os.path.join(ZEN_ROOT, "data.tar.gz")
DATA_DIR = os.path.join(ZEN_ROOT, "data")
PROFILE_PATH = os.path.join(DATA_DIR, "Widget")
TEMP_COOKIE_DIR = os.path.join(CURRENT_DIR, "temp_spy_data")

if IS_WINDOWS:
    ZEN_EXE = os.path.join(ZEN_ROOT, "app", "win", "zen.exe")
    PROCESS_NAME = "zen.exe"
else:
    ZEN_EXE = os.path.join(ZEN_ROOT, "app", "lin", "zen")
    PROCESS_NAME = "zen"

TARGET_URL = "https://www.hoyolab.com/home" 
TRIGGER_KEY = "ltoken_v2"
REQUIRED_KEYS = ["ltoken_v2", "cookie_token_v2", "ltuid_v2", "account_mid_v2"]

# --- HÀM HỆ THỐNG & PROCESS ---

def is_process_running_windows(process_name):
    try:
        output = subprocess.check_output(f'tasklist /FI "IMAGENAME eq {process_name}" /NH', shell=True).decode('utf-8', errors='ignore')
        if process_name.lower() in output.lower():
            return True
        return False
    except:
        return False

def make_executable(path):
    """Cấp quyền thực thi cho file (Linux) - Đã fix lỗi PermissionError trên NTFS"""
    if not IS_WINDOWS and os.path.exists(path):
        try:
            st = os.stat(path)
            os.chmod(path, st.st_mode | stat.S_IEXEC)
        except Exception:
            pass

def force_kill_zen():
    try:
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/F", "/IM", "zen.exe"], 
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.run(["pkill", "-f", "zen"], 
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except: pass

def reset_environment():
    force_kill_zen()
    time.sleep(1)
    if os.path.exists(DATA_DIR):
        try: shutil.rmtree(DATA_DIR)
        except: pass

    if not os.path.exists(DATA_ARCHIVE): return False
    try:
        with tarfile.open(DATA_ARCHIVE, "r:gz") as tar:
            if hasattr(tarfile, 'data_filter'):
                tar.extractall(path=ZEN_ROOT, filter='data')
            else:
                tar.extractall(path=ZEN_ROOT)
        return True
    except:
        return False

def cleanup_final():
    force_kill_zen()
    time.sleep(1)
    if os.path.exists(DATA_DIR):
        try: shutil.rmtree(DATA_DIR)
        except: pass
    if os.path.exists(TEMP_COOKIE_DIR):
        try: shutil.rmtree(TEMP_COOKIE_DIR)
        except: pass

def save_to_settings(cookies):
    config = configparser.ConfigParser()
    if os.path.exists(SETTINGS_PATH):
        config.read(SETTINGS_PATH, encoding='utf-8')
    
    if not config.has_section('Auth'):
        config.add_section('Auth')
    
    for key, val in cookies.items():
        config.set('Auth', key, val)
        
    try:
        with open(SETTINGS_PATH, 'w', encoding='utf-8') as f:
            config.write(f)
        return True
    except:
        return False

def robust_copy(src, dst):
    """Copy file bất chấp việc file đang bị khóa bởi tiến trình khác (Browser)."""
    try:
        if os.path.exists(dst): os.remove(dst)
        with open(src, 'rb') as fsrc:
            with open(dst, 'wb') as fdst:
                shutil.copyfileobj(fsrc, fdst)
        return True
    except Exception:
        return False

def check_login_realtime():
    if not os.path.exists(TEMP_COOKIE_DIR):
        os.makedirs(TEMP_COOKIE_DIR)
        
    db_source = os.path.join(PROFILE_PATH, "cookies.sqlite")
    if not os.path.exists(db_source): return None

    robust_copy(db_source, os.path.join(TEMP_COOKIE_DIR, "cookies.sqlite"))
    
    wal_source = db_source + "-wal"
    if os.path.exists(wal_source):
        robust_copy(wal_source, os.path.join(TEMP_COOKIE_DIR, "cookies.sqlite-wal"))
        
    shm_source = db_source + "-shm"
    if os.path.exists(shm_source):
        robust_copy(shm_source, os.path.join(TEMP_COOKIE_DIR, "cookies.sqlite-shm"))

    temp_db = os.path.join(TEMP_COOKIE_DIR, "cookies.sqlite")
    found_data = {}
    
    try:
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        
        cursor.execute(f"SELECT value FROM moz_cookies WHERE name='{TRIGGER_KEY}' AND host LIKE '%hoyolab.com%'")
        row = cursor.fetchone()
        
        if row:
            found_data[TRIGGER_KEY] = row[0]
            for key in REQUIRED_KEYS:
                if key == TRIGGER_KEY: continue
                cursor.execute(f"SELECT value FROM moz_cookies WHERE name='{key}' AND host LIKE '%hoyolab.com%'")
                r = cursor.fetchone()
                if r: found_data[key] = r[0]
            conn.close()
            
            if "ltoken_v2" in found_data and "cookie_token_v2" in found_data:
                return found_data
            
        conn.close()
    except: 
        pass
        
    return None

# --- MAIN ---

def main():
    # 1. SETUP
    print(">>> Đang giải nén dữ liệu trình duyệt...")
    if not reset_environment():
        show_message("Lỗi", "Không tìm thấy file dữ liệu (data.tar.gz).", "error")
        return

    # 2. LAUNCH
    print(">>> Đang khởi động Zen Browser...")
    make_executable(ZEN_EXE)
    if not os.path.exists(ZEN_EXE):
        show_message("Lỗi", "Không tìm thấy Zen Browser.", "error")
        cleanup_final()
        return

    try:
        # Mở trình duyệt
        proc = subprocess.Popen([ZEN_EXE, "-profile", PROFILE_PATH, TARGET_URL])
    except Exception as e:
        show_message("Lỗi", f"Không mở được trình duyệt:\n{e}", "error")
        cleanup_final()
        return

    # 3. LOOP CHECKING
    print(">>> Vui lòng đăng nhập HoYoLAB trên trình duyệt vừa mở...")
    print(">>> Tool đang theo dõi cookie (Realtime Tracking)...")
    
    time.sleep(3)
    
    max_time = 600
    got_token = False
    browser_started = False 

    for _ in range(max_time):
        # A. Check Cookie
        cookies = check_login_realtime()
        if cookies:
            print("\n>>> ĐÃ TÌM THẤY TOKEN! Đang xử lý...")
            save_to_settings(cookies)
            got_token = True
            break
        
        # B. Check sự sống của trình duyệt
        is_alive = False
        if IS_WINDOWS:
            if is_process_running_windows(PROCESS_NAME):
                is_alive = True
                browser_started = True
            else:
                if not browser_started: is_alive = True 
                else: is_alive = False
        else:
            if proc.poll() is None: is_alive = True
            else: is_alive = False
        
        if not is_alive:
            print(">>> Trình duyệt đã bị tắt. Kiểm tra dữ liệu lần cuối...")
            break
            
        time.sleep(2)

    # 4. FINAL CHECK & FINISH
    if not got_token:
        time.sleep(1) 
        cookies = check_login_realtime()
        if cookies:
            print(">>> Đã tìm thấy Token (sau khi đóng browser)!")
            save_to_settings(cookies)
            got_token = True

    if got_token:
        # --- BƯỚC QUAN TRỌNG: COPY FILE COOKIE RA NGOÀI ---
        try:
            print(">>> Đang sao lưu file cookies.sqlite...")
            force_kill_zen()
            time.sleep(1)
            
            src_cookie = os.path.join(PROFILE_PATH, "cookies.sqlite")
            
            if os.path.exists(src_cookie):
                shutil.copy2(src_cookie, DEST_FINAL_COOKIE)
                print(f">>> Đã copy thành công sang: {DEST_FINAL_COOKIE}")
            else:
                print(">>> Cảnh báo: Không tìm thấy file cookies gốc để copy.")
        except Exception as e:
            print(f">>> Lỗi khi copy cookie backup: {e}")
        
        show_message("Thành công", "Đã lấy Token và lưu cấu hình thành công!", "info")
    else:
        show_message("Thất bại", "Không tìm thấy Token. Có thể bạn chưa đăng nhập hoặc tắt trình duyệt quá sớm.", "warning")

    print(">>> Đang dọn dẹp dữ liệu tạm...")
    cleanup_final()
    sys.exit(0)

if __name__ == "__main__":
    main()