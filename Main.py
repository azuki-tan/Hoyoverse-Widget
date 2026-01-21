import sys
import os
import asyncio
import logging
import configparser
import subprocess
import socket
import time
import genshin
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel, 
                             QPushButton, QMessageBox, QDialog, QProgressBar, QHBoxLayout)
from PyQt5.QtCore import Qt, QTimer, QSize
from qasync import QEventLoop

# --- FIX WORKING DIRECTORY (QUAN TRỌNG CHO FILE .BAT) ---
# Ép thư mục làm việc về nơi chứa file Main.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)

# --- LOGGING SETUP ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- PATH HELPERS ---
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
        return BASE_DIR

CONFIG_PATH = os.path.join(get_appdata_dir(), 'settings.ini')

# --- STYLE SHEET CHUNG ---
DARK_STYLE = """
    QDialog { background-color: #2b2b2b; color: white; border: 1px solid #555; }
    QLabel { color: white; font-size: 12px; }
    QPushButton { background-color: #3498db; color: white; padding: 6px; border-radius: 4px; font-weight: bold; }
    QPushButton:hover { background-color: #2980b9; }
    QPushButton#cancel { background-color: #e74c3c; }
    QPushButton#cancel:hover { background-color: #c0392b; }
"""

# --- DIALOG HỎI Ý KIẾN ---
class ConfirmDialog(QDialog):
    def __init__(self, title, message, btn_ok_text="Đồng ý"):
        super().__init__()
        self.setWindowTitle(title)
        self.setFixedSize(380, 160)
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setStyleSheet(DARK_STYLE)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #f1c40f;")
        lbl_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_title)
        
        lbl_msg = QLabel(message)
        lbl_msg.setWordWrap(True)
        lbl_msg.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_msg)
        
        btn_layout = QHBoxLayout()
        btn_cancel = QPushButton("Thoát")
        btn_cancel.setObjectName("cancel")
        btn_cancel.clicked.connect(self.reject)
        
        btn_ok = QPushButton(btn_ok_text)
        btn_ok.clicked.connect(self.accept)
        
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)

def is_connected():
    """Kiểm tra kết nối internet nhanh"""
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=3)
        return True
    except OSError: return False

def kill_existing_widgets():
    logger.info("Dọn dẹp các Widget cũ...")
    targets = ["Starrail_Widget.py", "Genshin_Widget.py", "ZZZ_Widget.py"]
    if sys.platform == 'win32':
        for target in targets:
            try:
                cmd = f'wmic process where "name=\'python.exe\' and commandline like \'%{target}%\'" call terminate'
                subprocess.run(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except: pass
    else:
        for target in targets:
            try: subprocess.run(["pkill", "-f", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except: pass

# --- MAIN LAUNCHER ---
class MainLauncher:
    def __init__(self):
        self.config = configparser.ConfigParser()
        self.tokens = {}

    def wait_for_internet(self):
        """
        Logic mới: 
        - Tự động retry âm thầm trong 60s.
        - Sau 60s nếu vẫn mất mạng -> Hiện Popup (Thoát/Thử lại).
        """
        start_time = time.time()
        
        while True:
            if is_connected():
                return True # Đã có mạng

            # Kiểm tra thời gian trôi qua
            elapsed = time.time() - start_time
            
            if elapsed > 60:
                # Quá 1 phút -> Hiện Popup
                msg = QMessageBox()
                msg.setIcon(QMessageBox.Warning)
                msg.setWindowTitle("Mất kết nối Internet")
                msg.setText("Không thể kết nối đến máy chủ Hoyoverse.\n(Đã thử lại trong 60 giây)")
                
                btn_retry = msg.addButton("Thử lại", QMessageBox.AcceptRole)
                btn_exit = msg.addButton("Thoát", QMessageBox.RejectRole)
                
                # Cần đảm bảo msg hiện lên trên cùng vì main window ẩn
                msg.setWindowFlags(Qt.WindowStaysOnTopHint)
                msg.exec_()
                
                if msg.clickedButton() == btn_exit:
                    sys.exit(0)
                else:
                    # Nếu chọn Thử lại -> Reset thời gian đếm và tiếp tục vòng lặp
                    start_time = time.time()
            
            # Nghỉ 2s trước khi thử lại để tránh spam CPU
            time.sleep(2)

    def load_config(self):
        if os.path.exists(CONFIG_PATH):
            self.config.read(CONFIG_PATH, encoding='utf-8')
            if 'Auth' in self.config:
                self.tokens = dict(self.config['Auth'])
                if self.tokens.get('ltoken_v2') and self.tokens.get('cookie_token_v2'):
                    return True
        return False

    def run_get_info_script(self):
        script_path = "Get_Info.py"
        if not os.path.exists(script_path):
            QMessageBox.critical(None, "Lỗi", f"Không tìm thấy file {script_path}!")
            return False
        
        logger.info("--> Khởi chạy Get_Info.py...")
        try:
            subprocess.run([sys.executable, script_path, "--get-data"], check=True, shell=False)
            return True
        except subprocess.CalledProcessError:
            logger.error("Get_Info.py gặp lỗi.")
            return False

    def run_settings_script(self):
        target = "menu_settings.py"
        if not os.path.exists(target): target = "Settings.py"
        
        if os.path.exists(target):
            logger.info(f"--> Mở Settings ({target})...")
            subprocess.Popen([sys.executable, target], shell=False, cwd=BASE_DIR)
            sys.exit(0)
        else:
            QMessageBox.critical(None, "Lỗi", "Không tìm thấy file menu_settings.py")

    async def validate_token(self):
        self.load_config()
        ltoken = self.config.get('Auth', 'ltoken_v2', fallback=None)
        cookie_token = self.config.get('Auth', 'cookie_token_v2', fallback=None)
        if not ltoken or not cookie_token: return False
        
        try:
            cookies = {'ltoken_v2': ltoken, 'cookie_token_v2': cookie_token, 
                       'ltuid_v2': self.config.get('Auth', 'ltuid_v2', fallback=''),
                       'account_mid_v2': self.config.get('Auth', 'account_mid_v2', fallback='')}
            client = genshin.Client(cookies=cookies)
            await client.get_game_accounts()
            logger.info("Token trạng thái: HỢP LỆ (OK)")
            return True
        except Exception as e:
            logger.warning(f"Token không hợp lệ: {e}")
            return False

    def launch_widgets(self):
        kill_existing_widgets()
        time.sleep(0.5)
        logger.info("--> Kiểm tra và khởi động Widget...")
        
        # 1. Đọc lại Config mới nhất
        self.config.read(CONFIG_PATH, encoding='utf-8')
        
        # 2. Định nghĩa danh sách các game: (Section Name, Script File, UID Key)
        games = [
            ("GI", "Genshin_Widget.py", "uid_GI"),
            ("HSR", "Starrail_Widget.py", "uid_HSR"),
            ("ZZZ", "ZZZ_Widget.py", "uid_ZZZ")
        ]
        
        launched_count = 0

        for section, filename, uid_key in games:
            # Kiểm tra file có tồn tại không
            if not os.path.exists(filename):
                logger.warning(f"Bỏ qua {section}: Không tìm thấy file {filename}")
                continue
            
            # Đọc biến 'enable'. Mặc định True (1)
            is_enabled = self.config.getboolean(section, 'enable', fallback=True)
            
            if is_enabled:
                # Lấy UID từ section game, nếu không có thì lấy từ Auth
                uid = self.config.get(section, uid_key, fallback=self.config.get('Auth', uid_key, fallback=None))
                
                if uid:
                    logger.info(f"Đang mở: {filename} (UID: {uid})")
                    # Gửi Alias UID qua tham số dòng lệnh (VD: --123456)
                    cmd = [sys.executable, filename, f"--{uid}"]
                    subprocess.Popen(cmd, shell=False, cwd=BASE_DIR)
                    launched_count += 1
                else:
                    logger.warning(f"Bỏ qua: {filename} (Bật nhưng không tìm thấy UID)")
            else:
                logger.info(f"Bỏ qua: {filename} (Enable=0)")

        # Nếu không có cái nào được bật
        if launched_count == 0:
            QMessageBox.information(None, "Thông báo", "Tất cả Widget đang bị tắt hoặc thiếu UID.\nTool sẽ mở phần Cài đặt để bạn kiểm tra.")
            self.run_settings_script()
            return

        logger.info("Hoàn tất khởi chạy. Main.py tự kết thúc.")
        sys.exit(0)

    async def run_flow(self):
        # 1. KIỂM TRA MẠNG (Logic Mới: Silent Retry -> Popup)
        self.wait_for_internet()

        # 2. KIỂM TRA CONFIG (SETUP LẦN ĐẦU)
        has_config = self.load_config()
        
        if not has_config:
            msg = "Chưa tìm thấy cấu hình Widget.\nBạn có muốn mở trình duyệt để tự động lấy Token không?"
            dialog = ConfirmDialog("Cài Đặt Lần Đầu", msg, "Bắt đầu Setup")
            
            if dialog.exec_() == QDialog.Accepted:
                if self.run_get_info_script():
                    self.run_settings_script()
                else:
                    QMessageBox.critical(None, "Lỗi Setup", "Không lấy được Token.")
            sys.exit(0)

        # 3. KIỂM TRA TÍNH HỢP LỆ TOKEN
        logger.info("[MODE] Kiểm tra Token...")
        is_valid = await self.validate_token()
        
        if is_valid:
            self.launch_widgets()
        else:
            msg = "Token hiện tại đã hết hạn hoặc không hợp lệ.\nBạn có muốn tự động lấy lại Token mới không?"
            dialog = ConfirmDialog("Token Hết Hạn", msg, "Lấy lại Token")
            
            if dialog.exec_() == QDialog.Accepted:
                if self.run_get_info_script():
                    if await self.validate_token():
                        self.launch_widgets()
                    else:
                        QMessageBox.warning(None, "Lỗi", "Token mới vẫn không dùng được.\nHãy thử đăng nhập lại tài khoản trên trình duyệt.")
                else:
                    QMessageBox.warning(None, "Lỗi", "Không thể tự động cập nhật Token.")
            
            sys.exit(0)

if __name__ == '__main__':
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    app = QApplication(sys.argv)
    main_window = QWidget()
    # Ẩn cửa sổ chính, chỉ dùng để hiện Popup
    main_window.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint)
    
    launcher = MainLauncher()
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    try:
        loop.run_until_complete(launcher.run_flow())
    except Exception as e:
        logger.error(f"Fatal Error: {e}")
        sys.exit(1)