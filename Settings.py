import sys
import os
import asyncio
import configparser
import logging
import subprocess
import shutil
import time
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QLineEdit, QTabWidget, QFormLayout, QSpinBox, 
                             QDoubleSpinBox, QCheckBox, QPushButton, QMessageBox, 
                             QComboBox, QFrame, QGroupBox, QScrollArea, QColorDialog,
                             QGridLayout, QTimeEdit)
from PyQt5.QtCore import Qt, QTime
from PyQt5.QtGui import QIcon, QColor
import genshin
from qasync import QEventLoop

# ==============================================================================
# CẤU HÌNH MẶC ĐỊNH CHO WIDGET (Ẩn)
# ==============================================================================
HIDDEN_DEFAULTS = {
    "always_on_top": "0",
    "show_in_taskbar": "0",
    "show_background": "1",
    "margins": "13",
    "show_notes": "1",
    "corner_radius": "10",
    "allow_resizing": "1",
    "draggable": "1",
    "fit_window_to_text": "1",
    "update_interval_minutes": "1",
    "warning_font_color": "#FF3737" # Mặc định màu đỏ sáng cho tất cả
}

# --- Setup Logging ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- Helper Functions ---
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

CONFIG_FILE_PATH = os.path.join(get_appdata_dir(), 'settings.ini')

def kill_all_processes():
    """Diệt tất cả Widget và Main đang chạy"""
    targets = ["Starrail_Widget.py", "Genshin_Widget.py", "ZZZ_Widget.py", "Main.py"]
    logger.info("Đang đóng tất cả tiến trình liên quan...")
    
    if sys.platform == 'win32':
        for target in targets:
            try:
                cmd = f'wmic process where "name=\'python.exe\' and commandline like \'%{target}%\'" call terminate'
                subprocess.run(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception: pass
    else:
        for target in targets:
            try:
                subprocess.run(["pkill", "-f", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception: pass

class GameTab(QWidget):
    """Giao diện tab cài đặt cho từng game"""
    def __init__(self, game_name, section_name, parent=None):
        super().__init__(parent)
        self.game_name = game_name
        self.section_name = section_name # GI, HSR, ZZZ
        self.current_uid = None
        self.warn_color_hex = "#FF3737" # Mặc định mới
        self.row_idx = 0 # Dùng cho Grid Layout
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content_widget = QWidget()
        layout = QFormLayout(content_widget)
        
        # --- Phần chọn UID ---
        self.combo_uid = QComboBox()
        self.combo_uid.setPlaceholderText("Đang tải dữ liệu...")
        
        # --- Phần cài đặt hiển thị chung ---
        self.chk_enable = QCheckBox("Bật/Tắt Widget này")
        self.chk_enable.setChecked(True)
        
        self.inp_font_size = QSpinBox()
        self.inp_font_size.setRange(8, 72)
        self.inp_font_size.setValue(20)
        
        self.inp_font_color = QLineEdit("#FFFFFF")
        self.inp_bg_color = QLineEdit("#000000")
        
        self.inp_trans_bg = QDoubleSpinBox()
        self.inp_trans_bg.setRange(0.0, 1.0)
        self.inp_trans_bg.setSingleStep(0.1)
        self.inp_trans_bg.setValue(0.3)
        
        self.inp_trans_font = QDoubleSpinBox()
        self.inp_trans_font.setRange(0.1, 1.0)
        self.inp_trans_font.setSingleStep(0.1)
        self.inp_trans_font.setValue(1.0)

        # --- Phần hiển thị chi tiết (Group Box) ---
        gb_details = QGroupBox(f"Chi tiết hiển thị ({self.game_name})")
        
        # Sử dụng Grid Layout cho GI và ZZZ để thẳng hàng
        if self.section_name in ["ZZZ", "GI"]:
            gb_layout = QGridLayout()
            gb_layout.setVerticalSpacing(10)
            gb_layout.setHorizontalSpacing(15)
        else:
            gb_layout = QVBoxLayout() # HSR tạm giữ nguyên hoặc nâng cấp sau
        
        self.chk_ign = QCheckBox("Show Nickname (IGN)")
        self.chk_uid = QCheckBox("Show UID")
        self.chk_lv = QCheckBox("Show Level")
        self.chk_auto_claim = QCheckBox("Tự động điểm danh (Auto Check-in)")
        
        self.chk_ign.setChecked(True)
        self.chk_uid.setChecked(True)
        self.chk_lv.setChecked(True)

        # Add Checkbox chung
        if self.section_name in ["ZZZ", "GI"]:
            gb_layout.addWidget(self.chk_ign, 0, 0, 1, 3)
            gb_layout.addWidget(self.chk_uid, 1, 0, 1, 3)
            gb_layout.addWidget(self.chk_lv, 2, 0, 1, 3)
            gb_layout.addWidget(self.chk_auto_claim, 3, 0, 1, 3)
            self.row_idx = 4
        else:
            gb_layout.addWidget(self.chk_ign)
            gb_layout.addWidget(self.chk_uid)
            gb_layout.addWidget(self.chk_lv)
            gb_layout.addWidget(self.chk_auto_claim)
        
        self.checkboxes = {
            "show_ign": self.chk_ign,
            "show_uid": self.chk_uid,
            "show_lv": self.chk_lv,
            "claim_daily_reward": self.chk_auto_claim
        }
        
        # === LOGIC RIÊNG TỪNG GAME ===
        
        # --- HONKAI: STAR RAIL ---
        if self.section_name == "HSR":
            self.chk_stamina = QCheckBox("Show Sức Mạnh Khai Phá")
            self.chk_reserve = QCheckBox("Show Sức Mạnh Khai Phá Dự Bị")
            self.chk_daily = QCheckBox("Show Huấn Luyện Hằng Ngày")
            self.chk_assignments = QCheckBox("Show Ủy thác")
            self.chk_echo = QCheckBox("Show Dư Âm Chiến Đấu")
            
            gb_layout.addWidget(self.chk_stamina)
            gb_layout.addWidget(self.chk_reserve)
            gb_layout.addWidget(self.chk_daily)
            gb_layout.addWidget(self.chk_assignments)
            gb_layout.addWidget(self.chk_echo)
            
            self.checkboxes["show_stamina"] = self.chk_stamina
            self.checkboxes["show_reserve_stamina"] = self.chk_reserve
            self.checkboxes["show_daily_training"] = self.chk_daily
            self.checkboxes["show_assignments"] = self.chk_assignments
            self.checkboxes["show_echo_of_war"] = self.chk_echo
            
        # --- GENSHIN IMPACT (GRID LAYOUT) ---
        elif self.section_name == "GI":
            # 1. Nhựa (Resin) - Có Cảnh báo
            sb_resin = QSpinBox(); sb_resin.setRange(0, 99999); sb_resin.setValue(120)
            self.spin_warning_resin = sb_resin
            self.add_grid_row(gb_layout, "Show Nhựa", "show_resin", "Cảnh báo (phút):", sb_resin)

            # 2. Ủy Thác (Daily) - Có Thiết lập thời gian
            self.time_daily = QTimeEdit()
            self.time_daily.setDisplayFormat("HH:mm")
            self.time_daily.setTime(QTime(21, 0)) # Default 21:00
            self.add_grid_row(gb_layout, "Show Ủy Thác Hằng Ngày", "show_daily_training", "Thiết lập thời gian:", self.time_daily)

            # 3. Động Tiên (Realm) - Có Cảnh báo
            sb_realm = QSpinBox(); sb_realm.setRange(0, 99999); sb_realm.setValue(120)
            self.spin_warning_realm = sb_realm
            self.add_grid_row(gb_layout, "Show Tiền Động Tiên", "show_realm_currency", "Cảnh báo (phút):", sb_realm)

            # 4. Các mục khác (Full width)
            self.chk_expeditions = QCheckBox("Show Thám Hiểm")
            self.chk_transformer = QCheckBox("Show Biến Tham Số")
            
            gb_layout.addWidget(self.chk_expeditions, self.row_idx, 0, 1, 3); self.row_idx += 1
            gb_layout.addWidget(self.chk_transformer, self.row_idx, 0, 1, 3); self.row_idx += 1
            
            self.checkboxes["show_expeditions"] = self.chk_expeditions
            self.checkboxes["show_parametric_transformer"] = self.chk_transformer

        # --- ZENLESS ZONE ZERO (GRID LAYOUT) ---
        elif self.section_name == "ZZZ":
            # 1. Điện Lượng
            sb_bat = QSpinBox(); sb_bat.setRange(0, 99999); sb_bat.setValue(60)
            self.spin_warning_battery = sb_bat
            self.add_grid_row(gb_layout, "Show Điện Lượng", "show_battery", "Cảnh báo (phút):", sb_bat)

            # 2. Lỗ Hổng Số 0
            sb_hollow = QSpinBox(); sb_hollow.setRange(0, 99999); sb_hollow.setValue(1440)
            self.spin_warning_hollow_zero = sb_hollow
            self.add_grid_row(gb_layout, "Show Lỗ Hổng Số 0", "show_hollow_zero", "Cảnh báo (phút):", sb_hollow)

            # 3. Điểm Ridu
            sb_weekly = QSpinBox(); sb_weekly.setRange(0, 99999); sb_weekly.setValue(1440)
            self.spin_warning_weakly_task = sb_weekly
            self.add_grid_row(gb_layout, "Show Điểm Ridu", "show_weakly_task", "Cảnh báo (phút):", sb_weekly)

            # 4. Năng Động (Time)
            self.time_engagement = QTimeEdit()
            self.time_engagement.setDisplayFormat("HH:mm")
            self.time_engagement.setTime(QTime(21, 0)) # Default 21:00
            self.add_grid_row(gb_layout, "Show Năng Động", "show_engagement", "Thiết lập thời gian:", self.time_engagement)

            # 5. Khác
            self.chk_scratch = QCheckBox("Show Vé cào")
            self.chk_video = QCheckBox("Show Tiệm băng")
            
            gb_layout.addWidget(self.chk_scratch, self.row_idx, 0, 1, 3); self.row_idx += 1
            gb_layout.addWidget(self.chk_video, self.row_idx, 0, 1, 3); self.row_idx += 1
            
            self.checkboxes["show_scratch_card"] = self.chk_scratch
            self.checkboxes["show_video_store"] = self.chk_video

        # --- SETUP GRID STRETCH (GI & ZZZ) ---
        if self.section_name in ["ZZZ", "GI"]:
            gb_layout.setColumnStretch(0, 2)
            gb_layout.setColumnStretch(1, 1)
            gb_layout.setColumnStretch(2, 1)
            
            # --- COLOR PICKER (CHUNG CHO CẢ 3 GAME) ---
            color_row_widget = QWidget()
            color_layout = QHBoxLayout(color_row_widget)
            color_layout.setContentsMargins(0, 10, 0, 0)
            color_layout.addWidget(QLabel("Màu font cảnh báo:"))
            
            self.btn_color = QPushButton(self.warn_color_hex)
            self.btn_color.clicked.connect(self.choose_color)
            self.update_color_btn_style()
            
            color_layout.addWidget(self.btn_color)
            color_layout.addStretch()
            
            gb_layout.addWidget(color_row_widget, self.row_idx, 0, 1, 3)
        
        # Nếu là HSR (VBox) thì add Color Picker kiểu khác
        else: 
            color_row = QHBoxLayout()
            color_row.addWidget(QLabel("Màu font cảnh báo:"))
            self.btn_color = QPushButton(self.warn_color_hex)
            self.btn_color.clicked.connect(self.choose_color)
            self.update_color_btn_style()
            color_row.addWidget(self.btn_color)
            color_row.addStretch()
            gb_layout.addLayout(color_row)

        gb_details.setLayout(gb_layout)

        layout.addRow("Chọn UID/Nick:", self.combo_uid)
        layout.addRow(QFrame())
        layout.addRow("Trạng thái:", self.chk_enable)
        layout.addRow("Cỡ chữ:", self.inp_font_size)
        layout.addRow("Màu chữ (Hex):", self.inp_font_color)
        layout.addRow("Màu nền (Hex):", self.inp_bg_color)
        layout.addRow("Độ mờ NỀN (0.0-1.0):", self.inp_trans_bg)
        layout.addRow("Độ mờ CHỮ (0.1-1.0):", self.inp_trans_font)
        layout.addRow(gb_details)
        
        scroll.setWidget(content_widget)
        main_layout.addWidget(scroll)

    def add_grid_row(self, layout, chk_text, chk_key, label_text, widget_input):
        """Helper để thêm 1 dòng vào Grid Layout"""
        chk = QCheckBox(chk_text)
        self.checkboxes[chk_key] = chk
        
        lbl = QLabel(label_text)
        lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        layout.addWidget(chk, self.row_idx, 0)
        layout.addWidget(lbl, self.row_idx, 1)
        layout.addWidget(widget_input, self.row_idx, 2)
        self.row_idx += 1

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.warn_color_hex), self, "Chọn màu cảnh báo")
        if color.isValid():
            self.warn_color_hex = color.name().upper()
            self.btn_color.setText(self.warn_color_hex)
            self.update_color_btn_style()

    def update_color_btn_style(self):
        bg_color = QColor(self.warn_color_hex)
        text_color = "black" if bg_color.lightness() > 128 else "white"
        self.btn_color.setStyleSheet(f"background-color: {self.warn_color_hex}; color: {text_color}; font-weight: bold; border: 1px solid #555;")

    def update_account_list(self, accounts):
        self.combo_uid.clear()
        if not accounts:
            self.combo_uid.addItem(f"Không tìm thấy UID ({self.current_uid or '?'})", self.current_uid)
            return

        found_current = False
        for acc in accounts:
            display_text = f"{acc.nickname} ({acc.uid})"
            self.combo_uid.addItem(display_text, str(acc.uid))
            if str(acc.uid) == str(self.current_uid):
                self.combo_uid.setCurrentIndex(self.combo_uid.count() - 1)
                found_current = True
        
        if not found_current and self.combo_uid.count() > 0:
            self.combo_uid.setCurrentIndex(0)

    def get_selected_uid(self):
        return self.combo_uid.currentData()

    def get_settings(self):
        uid = self.get_selected_uid()
        settings = {
            'enable': '1' if self.chk_enable.isChecked() else '0',
            'font_size': str(self.inp_font_size.value()),
            'font_color': self.inp_font_color.text(),
            'background_color': self.inp_bg_color.text(),
            'transparency_bg': str(self.inp_trans_bg.value()),
            'transparency_font': str(self.inp_trans_font.value()),
            'transparency': '1.0', 
            f'uid_{self.section_name}': str(uid) if uid else '',
            'warning_font_color': self.warn_color_hex # Save color for all games
        }
        
        for key, chk in self.checkboxes.items():
            settings[key] = '1' if chk.isChecked() else '0'
            
        # --- ZZZ SAVE ---
        if self.section_name == "ZZZ":
            settings['time_warning_battery'] = str(self.spin_warning_battery.value())
            settings['time_warning_hollow_zero'] = str(self.spin_warning_hollow_zero.value())
            settings['time_warning_weakly_task'] = str(self.spin_warning_weakly_task.value())
            
            t = self.time_engagement.time()
            settings['time_warning_after_engagement'] = str(t.hour() * 60 + t.minute())

        # --- GI SAVE ---
        if self.section_name == "GI":
            settings['time_warning_resin'] = str(self.spin_warning_resin.value())
            settings['time_warning_realm_currency'] = str(self.spin_warning_realm.value())
            
            t = self.time_daily.time()
            settings['time_warning_daily_training'] = str(t.hour() * 60 + t.minute())

        return settings

    def load_settings(self, config):
        sec = self.section_name
        if config.has_section(sec):
            self.chk_enable.setChecked(config.get(sec, 'enable', fallback='1') == '1')
            self.inp_font_size.setValue(config.getint(sec, 'font_size', fallback=20))
            self.inp_font_color.setText(config.get(sec, 'font_color', fallback='#FFFFFF'))
            self.inp_bg_color.setText(config.get(sec, 'background_color', fallback='#000000'))
            
            self.inp_trans_bg.setValue(config.getfloat(sec, 'transparency_bg', fallback=0.3))
            self.inp_trans_font.setValue(config.getfloat(sec, 'transparency_font', fallback=1.0))
            
            for key, chk in self.checkboxes.items():
                chk.setChecked(config.get(sec, key, fallback='1') == '1')
                if key == 'claim_daily_reward' and not config.has_option(sec, key):
                    chk.setChecked(False)
            
            uid_key = f'uid_{self.section_name}'
            self.current_uid = config.get(sec, uid_key, fallback=None)
            if self.current_uid:
                self.combo_uid.addItem(f"Đã lưu: {self.current_uid}", self.current_uid)
            
            # Load Color
            self.warn_color_hex = config.get(sec, 'warning_font_color', fallback='#FF3737')
            self.btn_color.setText(self.warn_color_hex)
            self.update_color_btn_style()

            # --- LOAD ZZZ ---
            if sec == "ZZZ":
                self.spin_warning_battery.setValue(config.getint(sec, 'time_warning_battery', fallback=60))
                self.spin_warning_hollow_zero.setValue(config.getint(sec, 'time_warning_hollow_zero', fallback=1440))
                self.spin_warning_weakly_task.setValue(config.getint(sec, 'time_warning_weakly_task', fallback=1440))
                
                eng_mins = config.getint(sec, 'time_warning_after_engagement', fallback=1260)
                h, m = divmod(eng_mins, 60)
                self.time_engagement.setTime(QTime(h, m))

            # --- LOAD GI ---
            if sec == "GI":
                self.spin_warning_resin.setValue(config.getint(sec, 'time_warning_resin', fallback=60))
                self.spin_warning_realm.setValue(config.getint(sec, 'time_warning_realm_currency', fallback=1440))
                
                daily_mins = config.getint(sec, 'time_warning_daily_training', fallback=1260) # Default 21:00
                h, m = divmod(daily_mins, 60)
                self.time_daily.setTime(QTime(h, m))

# --- TAB QUẢN LÝ METADATA ---
class MetadataTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        
        lbl_info = QLabel("Quản lý dữ liệu ứng dụng (Cẩn thận khi thao tác)")
        lbl_info.setStyleSheet("font-weight: bold; color: #f39c12;")
        lbl_info.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_info)
        
        # Group 1: Dọn dẹp
        gb_clean = QGroupBox("Dọn dẹp")
        layout_clean = QVBoxLayout()
        
        btn_clear_log = QPushButton("Xóa Logs (Starrail, Genshin, ZZZ)")
        btn_clear_log.clicked.connect(self.clear_logs)
        
        btn_reset_data = QPushButton("Xóa Dữ Liệu Tài khoản (Reset App)")
        btn_reset_data.setStyleSheet("background-color: #e67e22; color: white;")
        btn_reset_data.clicked.connect(self.reset_data)
        
        layout_clean.addWidget(btn_clear_log)
        layout_clean.addWidget(btn_reset_data)
        gb_clean.setLayout(layout_clean)
        
        # Group 2: Nguy hiểm
        gb_danger = QGroupBox("Vùng Nguy Hiểm")
        gb_danger.setStyleSheet("QGroupBox { border: 1px solid #c0392b; }")
        layout_danger = QVBoxLayout()
        
        btn_uninstall = QPushButton("UNINSTALL (Xóa toàn bộ Project này)")
        btn_uninstall.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; padding: 10px;")
        btn_uninstall.clicked.connect(self.uninstall_app)
        
        layout_danger.addWidget(btn_uninstall)
        gb_danger.setLayout(layout_danger)
        
        layout.addWidget(gb_clean)
        layout.addWidget(gb_danger)
        layout.addStretch()

    def clear_logs(self):
        folder = get_appdata_dir()
        targets = ["widget_Starrail.log", "widget_Genshin.log", "widget_ZZZ.log"]
        deleted = []
        
        for t in targets:
            path = os.path.join(folder, t)
            if os.path.exists(path):
                try:
                    os.remove(path)
                    deleted.append(t)
                except: pass
        
        if deleted:
            QMessageBox.information(self, "Xong", f"Đã xóa: {', '.join(deleted)}")
        else:
            QMessageBox.information(self, "Thông báo", "Không tìm thấy file log nào để xóa.")

    def reset_data(self):
        confirm = QMessageBox.warning(self, "Cảnh báo Reset", 
                                      "Hành động này sẽ:\n1. Tắt toàn bộ Widget\n2. Xóa toàn bộ cài đặt/Token trong AppData\n\nBạn có chắc không?",
                                      QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            # 1. Kill Process trước để nhả file
            kill_all_processes()
            time.sleep(1) # Đợi 1s cho chắc
            
            # 2. Xóa folder
            folder = get_appdata_dir()
            try:
                if os.path.exists(folder):
                    shutil.rmtree(folder)
                QMessageBox.information(self, "Thành công", "Đã xóa dữ liệu. Ứng dụng sẽ đóng.")
                sys.exit(0)
            except Exception as e:
                QMessageBox.critical(self, "Lỗi", f"Không thể xóa folder (có thể đang mở):\n{e}")

    def uninstall_app(self):
        confirm = QMessageBox.critical(self, "Xác nhận gỡ cài đặt", 
                                       "BẠN CÓ CHẮC CHẮN MUỐN XÓA TOÀN BỘ PROJECT NÀY?\n\n- Dữ liệu cài đặt sẽ bị xóa.\n- Thư mục chứa code hiện tại sẽ bị xóa vĩnh viễn.",
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            # 1. Kill Process
            kill_all_processes()
            time.sleep(1)
            
            # 2. Xóa AppData
            try:
                folder = get_appdata_dir()
                if os.path.exists(folder): shutil.rmtree(folder)
            except: pass
            
            # 3. Tự hủy thư mục hiện tại bằng CMD
            current_dir = os.path.dirname(os.path.abspath(__file__))
            # Lệnh CMD: Chờ 2s -> Xóa thư mục -> Tắt
            cmd = f'cmd /c "timeout /t 2 & rmdir /s /q "{current_dir}""'
            subprocess.Popen(cmd, shell=True)
            sys.exit(0)

class SettingsMenu(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Quản lý Hoyoverse Widget")
        self.setMinimumSize(500, 650)
        self.config = configparser.ConfigParser()
        
        main_layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        
        self.tab_gi = GameTab("Genshin Impact", "GI")
        self.tab_hsr = GameTab("Honkai Starrail", "HSR")
        self.tab_zzz = GameTab("Zenless Zone Zero", "ZZZ")
        self.tab_meta = MetadataTab()
        
        self.tabs.addTab(self.tab_gi, "Genshin")
        self.tabs.addTab(self.tab_hsr, "Starrail")
        self.tabs.addTab(self.tab_zzz, "Z.Z.Z")
        self.tabs.addTab(self.tab_meta, "Quản lý Metadata")
        
        main_layout.addWidget(self.tabs)
        
        # --- Nút Bấm ---
        btn_layout = QHBoxLayout()
        
        self.btn_exit = QPushButton("THOÁT (Kill All)")
        self.btn_exit.setStyleSheet("background-color: #7f8c8d; color: white; font-weight: bold; padding: 10px;")
        self.btn_exit.clicked.connect(self.exit_app)

        self.btn_save = QPushButton("ÁP DỤNG (Restart)")
        self.btn_save.clicked.connect(self.apply_and_restart)
        self.btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px;")
        
        btn_layout.addWidget(self.btn_exit)
        btn_layout.addWidget(self.btn_save)
        main_layout.addLayout(btn_layout)
        
        self.load_config()
        
        # TỰ ĐỘNG TẢI DANH SÁCH UID KHI MỞ
        if self.config.has_option('Auth', 'ltoken_v2'):
            asyncio.ensure_future(self.fetch_accounts(silent=True))

    def load_config(self):
        if os.path.exists(CONFIG_FILE_PATH):
            try:
                self.config.read(CONFIG_FILE_PATH, encoding='utf-8')
                self.tab_gi.load_settings(self.config)
                self.tab_hsr.load_settings(self.config)
                self.tab_zzz.load_settings(self.config)
            except Exception as e:
                logger.error(f"Lỗi đọc config: {e}")

    async def fetch_accounts(self, silent):
        if not self.config.has_section('Auth'): return

        cookies = {
            "ltuid_v2": self.config.get('Auth', 'ltuid_v2', fallback=''),
            "account_mid_v2": self.config.get('Auth', 'account_mid_v2', fallback=''),
            "ltoken_v2": self.config.get('Auth', 'ltoken_v2', fallback=''),
            "cookie_token_v2": self.config.get('Auth', 'cookie_token_v2', fallback='')
        }
        
        if not cookies["ltoken_v2"] or not cookies["cookie_token_v2"]: return

        try:
            client = genshin.Client(cookies=cookies)
            all_accounts = await client.get_game_accounts()
            
            gi_accs = [a for a in all_accounts if a.game_biz == "hk4e_global"]
            hsr_accs = [a for a in all_accounts if a.game_biz == "hkrpg_global"]
            zzz_accs = [a for a in all_accounts if a.game_biz in ["nap_global", "zzz_global"]]
            
            self.tab_gi.update_account_list(gi_accs)
            self.tab_hsr.update_account_list(hsr_accs)
            self.tab_zzz.update_account_list(zzz_accs)
            
            # LOGIC CẬP NHẬT: Chỉ tự động bật/tắt nếu trong cấu hình CHƯA CÓ dòng 'enable'
            if not self.config.has_option('GI', 'enable'):
                self.tab_gi.chk_enable.setChecked(len(gi_accs) > 0)
            
            if not self.config.has_option('HSR', 'enable'):
                self.tab_hsr.chk_enable.setChecked(len(hsr_accs) > 0)
                
            if not self.config.has_option('ZZZ', 'enable'):
                self.tab_zzz.chk_enable.setChecked(len(zzz_accs) > 0)

        except Exception: pass

    def save_to_file(self):
        try:
            if os.path.exists(CONFIG_FILE_PATH):
                self.config.read(CONFIG_FILE_PATH, encoding='utf-8')
            
            tabs = [self.tab_gi, self.tab_hsr, self.tab_zzz]
            for tab in tabs:
                sec = tab.section_name
                if not self.config.has_section(sec): self.config.add_section(sec)
                
                for hk, hv in HIDDEN_DEFAULTS.items():
                    # ZZZ riêng time warning engagement
                    if hk == "time_warning_after_engagement" and sec != "ZZZ": continue
                    if not self.config.has_option(sec, hk):
                        self.config.set(sec, hk, hv)

                settings = tab.get_settings()
                for key, val in settings.items():
                    self.config.set(sec, key, val)
                
                uid_key = f'uid_{sec}'
                if uid_key in settings and settings[uid_key]:
                     if not self.config.has_section('Auth'): self.config.add_section('Auth')
                     self.config.set('Auth', uid_key, settings[uid_key])

            with open(CONFIG_FILE_PATH, 'w', encoding='utf-8') as f:
                self.config.write(f)
            return True
        except Exception as e:
            QMessageBox.critical(self, "Lỗi Lưu", f"Không thể lưu file: {e}")
            return False

    def exit_app(self):
        kill_all_processes()
        sys.exit(0)

    def apply_and_restart(self):
        if self.save_to_file():
            kill_all_processes() 
            main_script = "Main.py"
            if os.path.exists(main_script):
                subprocess.Popen([sys.executable, main_script], shell=False)
                sys.exit(0)
            else:
                QMessageBox.critical(self, "Lỗi", "Không tìm thấy file Main.py!")

if __name__ == '__main__':
    if hasattr(Qt, 'AA_EnableHighDpiScaling'):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    
    app = QApplication(sys.argv)
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    with loop:
        window = SettingsMenu()
        window.show()
        loop.run_forever()