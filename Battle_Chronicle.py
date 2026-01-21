import sys
import os
import time
import shutil
import tarfile
import subprocess
import platform
import stat

# --- CẤU HÌNH URL (VIETNAMESE) ---
URL_MAP = {
    # Game Records
    "--zzz": "https://act.hoyolab.com/app/zzz-game-record/index.html?lang=vi-vn#/zzz",
    "--starrail": "https://act.hoyolab.com/app/community-game-records-sea/rpg/index.html?lang=vi-vn#/hsr",
    "--genshin": "https://act.hoyolab.com/app/community-game-records-sea/index.html?lang=vi-vn#/ys",
    
    # Calculators (Tính toán tài nguyên)
    "--calculator-genshin": "https://act.hoyolab.com/ys/event/calculator-sea/index.html?lang=vi-vn",
    "--calculator-starrail": "https://act.hoyolab.com/sr/event/calculator/index.html?lang=vi-vn",
    "--calculator-zzz": "https://act.hoyolab.com/zzz/gt/character-builder-h/index.html?lang=vi-vn",
    
    # Tools (Công cụ khác)
    "--cultivation-starrail": "https://act.hoyolab.com/sr/event/cultivation-tool/index.html?lang=vi-vn",
    
    # Maps (Bản đồ tương tác) - MỚI CẬP NHẬT
    "--map-starrail": "https://act.hoyolab.com/sr/app/interactive-map/index.html?lang=vi-vn",
    "--map-genshin": "https://act.hoyolab.com/ys/app/interactive-map/index.html?lang=vi-vn",

    # Wiki
    "--wiki-starrail": "https://wiki.hoyolab.com/pc/hsr/home?lang=vi-vn",
    "--wiki-genshin": "https://wiki.hoyolab.com/pc/genshin/home?lang=vi-vn",
    "--wiki-zzz": "https://wiki.hoyolab.com/pc/zzz/home?lang=vi-vn",
    
    # Home
    "--home": "https://www.hoyolab.com/home?lang=vi-vn"
}

# --- XÁC ĐỊNH URL MỤC TIÊU ---
TARGET_URL = None
for arg in sys.argv:
    if arg in URL_MAP:
        TARGET_URL = URL_MAP[arg]
        break

# Nếu không có alias nào hợp lệ -> Kết thúc luôn
if not TARGET_URL:
    sys.exit(0)

# --- CẤU HÌNH HỆ THỐNG ---
CURRENT_OS = platform.system()
IS_WINDOWS = (CURRENT_OS == "Windows")
CURRENT_DIR = os.getcwd()

# --- ĐƯỜNG DẪN APP DATA ---
def get_appdata_dir():
    try:
        path = os.environ.get('APPDATA')
        if not path:
            home = os.path.expanduser("~")
            path = os.path.join(home, 'AppData', 'Roaming') if sys.platform == "win32" else \
                   (os.path.join(home, 'Library', 'Application Support') if sys.platform == "darwin" else \
                    os.environ.get('XDG_CONFIG_HOME', os.path.join(home, '.config')))
        widget_dir = os.path.join(path, "Hoyoverse_Widget")
        return widget_dir
    except Exception:
        return os.path.dirname(os.path.abspath(__file__))

# --- ĐƯỜNG DẪN ZEN BROWSER ---
ZEN_ROOT = os.path.join(CURRENT_DIR, "Zen-Browser")
DATA_ARCHIVE = os.path.join(ZEN_ROOT, "data.tar.gz")
DATA_DIR = os.path.join(ZEN_ROOT, "data")
PROFILE_PATH = os.path.join(DATA_DIR, "Widget")

# File Cookie nguồn (từ Widget)
SOURCE_COOKIE = os.path.join(get_appdata_dir(), "cookies.sqlite")
# File Cookie đích (vào Browser)
DEST_COOKIE = os.path.join(PROFILE_PATH, "cookies.sqlite")

if IS_WINDOWS:
    ZEN_EXE = os.path.join(ZEN_ROOT, "app", "win", "zen.exe")
    PROCESS_NAME = "zen.exe"
else:
    ZEN_EXE = os.path.join(ZEN_ROOT, "app", "lin", "zen")
    PROCESS_NAME = "zen"

# --- CÁC HÀM HỖ TRỢ ---

def is_process_running(process_name):
    """Kiểm tra xem Zen Browser có đang chạy không"""
    try:
        if IS_WINDOWS:
            # Lệnh tasklist của Windows
            output = subprocess.check_output(f'tasklist /FI "IMAGENAME eq {process_name}" /NH', shell=True).decode('utf-8', errors='ignore')
            if process_name.lower() in output.lower():
                return True
        else:
            # Lệnh pgrep của Linux/Mac
            try:
                subprocess.check_output(["pgrep", "-f", process_name])
                return True
            except subprocess.CalledProcessError:
                return False
        return False
    except:
        return False

def make_executable(path):
    if not IS_WINDOWS and os.path.exists(path):
        try:
            st = os.stat(path)
            os.chmod(path, st.st_mode | stat.S_IEXEC)
        except OSError:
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

def setup_environment():
    """Chỉ chạy khi khởi động lần đầu (Clean start)"""
    # 1. Dọn dẹp cũ
    force_kill_zen()
    time.sleep(1)
    if os.path.exists(DATA_DIR):
        try: shutil.rmtree(DATA_DIR)
        except: pass

    # 2. Giải nén data.tar.gz
    if not os.path.exists(DATA_ARCHIVE):
        return False
    
    try:
        with tarfile.open(DATA_ARCHIVE, "r:gz") as tar:
            if hasattr(tarfile, 'data_filter'):
                tar.extractall(path=ZEN_ROOT, filter='data')
            else:
                tar.extractall(path=ZEN_ROOT)
    except:
        return False

    # 3. COPY COOKIES TỪ WIDGET VÀO PROFLIE
    if os.path.exists(SOURCE_COOKIE):
        if not os.path.exists(PROFILE_PATH):
            os.makedirs(PROFILE_PATH)
        
        try:
            shutil.copy2(SOURCE_COOKIE, DEST_COOKIE)
            # Copy thêm wal/shm nếu có để đảm bảo DB toàn vẹn
            if os.path.exists(SOURCE_COOKIE + "-wal"):
                shutil.copy2(SOURCE_COOKIE + "-wal", DEST_COOKIE + "-wal")
            if os.path.exists(SOURCE_COOKIE + "-shm"):
                shutil.copy2(SOURCE_COOKIE + "-shm", DEST_COOKIE + "-shm")
        except:
            pass
            
    return True

def cleanup_final():
    """Chỉ chạy sau khi tắt hoàn toàn trình duyệt"""
    force_kill_zen()
    time.sleep(1)
    if os.path.exists(DATA_DIR):
        try: shutil.rmtree(DATA_DIR)
        except: pass

# --- MAIN ---

def main():
    make_executable(ZEN_EXE)
    if not os.path.exists(ZEN_EXE):
        sys.exit(1)

    # CHECK 1: TRÌNH DUYỆT ĐANG CHẠY?
    if is_process_running(PROCESS_NAME):
        # -> Đang chạy: Mở cửa sổ mới (New Window) dùng chung Profile
        try:
            subprocess.Popen([ZEN_EXE, "-profile", PROFILE_PATH, "-new-window", TARGET_URL])
        except:
            pass
        # Kết thúc script ngay, KHÔNG xóa dữ liệu (vì process chính vẫn đang dùng)
        sys.exit(0)

    # CHECK 2: KHỞI ĐỘNG MỚI (COLD START)
    else:
        # -> Chưa chạy: Setup môi trường sạch sẽ
        if not setup_environment():
            sys.exit(1)

        # Khởi chạy Process chính
        try:
            # Process này sẽ sống cho đến khi người dùng tắt trình duyệt
            proc = subprocess.Popen([ZEN_EXE, "-profile", PROFILE_PATH, TARGET_URL])
        except:
            cleanup_final()
            sys.exit(1)

        # Vòng lặp giám sát (Chỉ dành cho Process chính)
        time.sleep(3)
        browser_started = False
        
        while True:
            is_alive = False
            
            if IS_WINDOWS:
                if is_process_running(PROCESS_NAME):
                    is_alive = True
                    browser_started = True
                else:
                    if not browser_started: is_alive = True
                    else: is_alive = False
            else:
                if proc.poll() is None:
                    is_alive = True
                else:
                    is_alive = False
            
            if not is_alive:
                break
                
            time.sleep(2)

        # Khi người dùng tắt hẳn trình duyệt -> Dọn dẹp
        cleanup_final()
        sys.exit(0)

if __name__ == "__main__":
    main()