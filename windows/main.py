import json
import os
import sys
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from samad_client import CycleResult, DEFAULT_SELFS, SamadClient

INTERVAL_MS = 5 * 60 * 1000  # 5 minutes
ALL_RESERVE_DAYS = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday"]
SHORT_DAY_LABELS = {
    "Saturday": "Sat",
    "Sunday": "Sun",
    "Monday": "Mon",
    "Tuesday": "Tue",
    "Wednesday": "Wed",
}


def get_config_path() -> str:
    """Store config in %LOCALAPPDATA%\\SamadYar so Program Files install never hits PermissionError."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    app_dir = os.path.join(base, "SamadYar")
    os.makedirs(app_dir, exist_ok=True)
    return os.path.join(app_dir, "config.json")


CONFIG_FILE = get_config_path()


def apply_bubble_shadow(widget: QWidget, blur: int = 28, y_offset: int = 6, alpha: int = 15):
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(blur)
    shadow.setOffset(0, y_offset)
    shadow.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(shadow)


def create_app_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

    p.setBrush(QColor("#111111"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 18, 18)

    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(29, 15, 6, 6)
    p.drawPie(16, 19, 32, 32, 0 * 16, 180 * 16)
    p.drawRoundedRect(13, 39, 38, 5, 2.5, 2.5)

    p.setBrush(QColor("#22C55E"))
    p.drawEllipse(42, 13, 9, 9)
    p.end()
    return QIcon(pm)


def create_wallet_pixmap() -> QPixmap:
    pm = QPixmap(22, 22)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor("#111111"), 1.8)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(2, 4, 18, 13, 5, 5)
    p.drawRoundedRect(12, 8, 8, 5, 2.5, 2.5)
    p.setBrush(QColor("#111111"))
    p.drawEllipse(14.5, 9.8, 2, 2)
    p.end()
    return pm


def create_status_dot_pixmap(status: str) -> QPixmap:
    """Draw a bubbly circular status icon for each day card."""
    pm = QPixmap(26, 26)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)

    if status == "OK":
        p.setBrush(QColor("#111111"))
        p.drawEllipse(2, 2, 22, 22)
        p.setPen(QPen(QColor("#FFFFFF"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(8, 13, 11, 16)
        p.drawLine(11, 16, 18, 9)
    elif status == "FAILED":
        p.setBrush(QColor("#FEE2E2"))
        p.drawEllipse(2, 2, 22, 22)
        p.setPen(QPen(QColor("#DC2626"), 2.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(9, 9, 17, 17)
        p.drawLine(17, 9, 9, 17)
    elif status == "OPEN":
        p.setBrush(QColor("#FEF3C7"))
        p.drawEllipse(2, 2, 22, 22)
        p.setBrush(QColor("#D97706"))
        p.drawEllipse(9, 9, 8, 8)
    else:
        p.setBrush(QColor("#E4E4E7"))
        p.drawEllipse(2, 2, 22, 22)
        p.setPen(QPen(QColor("#71717A"), 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(9, 13, 17, 13)

    p.end()
    return pm


class PillToggleSwitch(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(58, 32)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)

        track_color = QColor("#111111") if self.isChecked() else QColor("#E4E4E7")
        p.setBrush(track_color)
        p.drawRoundedRect(0, 0, self.width(), self.height(), 16, 16)

        thumb_x = self.width() - 28 if self.isChecked() else 4
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(thumb_x, 4, 24, 24)
        p.end()


def load_config() -> dict:
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                if "selected_days" not in cfg:
                    cfg["selected_days"] = list(ALL_RESERVE_DAYS)
                return cfg
        except Exception:
            pass
    return {
        "username": "",
        "password": "",
        "self_id": "29",
        "selfs": DEFAULT_SELFS,
        "selected_days": list(ALL_RESERVE_DAYS),
    }


def save_config(cfg: dict) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


class ReserveWorker(QThread):
    log_sig = Signal(str)
    meta_sig = Signal(list, object)
    result_sig = Signal(object)
    error_sig = Signal(str)

    def __init__(self, client: SamadClient, username: str, password: str, self_id: str, allowed_days: set[str]):
        super().__init__()
        self.client = client
        self.username = username
        self.password = password
        self.self_id = self_id
        self.allowed_days = allowed_days

    def run(self):
        self.client.on_log = lambda msg: self.log_sig.emit(msg)
        self.client.on_meta_updated = lambda selfs, credit: self.meta_sig.emit(selfs, credit)
        try:
            res = self.client.check_and_reserve_next_week(
                self.username,
                self.password,
                self.self_id,
                allowed_days=self.allowed_days,
            )
            self.result_sig.emit(res)
        except Exception as e:
            self.error_sig.emit(f"Error: {e}")


class LoginDialog(QDialog):
    def __init__(self, parent=None, username: str = "", password: str = "", cancelable: bool = True):
        super().__init__(parent)
        self.setWindowTitle("SAMADYAR ACCOUNT")
        self.setFixedWidth(380)
        self.setStyleSheet(
            """
            QDialog { background-color: #FFFFFF; }
            QLabel { color: #111111; font-size: 12px; }
            QLineEdit {
                border: 1.5px solid #E4E4E7; border-radius: 16px;
                padding: 10px 14px; background: #F8FAFC; color: #111111; font-size: 13px;
            }
            QLineEdit:focus { border: 1.5px solid #111111; background: #FFFFFF; }
            QPushButton#btnSave {
                background-color: #111111; color: #FFFFFF; border-radius: 18px;
                padding: 9px 24px; font-weight: bold; font-size: 12px;
            }
            QPushButton#btnCancel {
                background-color: #F4F4F5; color: #111111; border: none;
                border-radius: 18px; padding: 9px 20px; font-weight: bold; font-size: 12px;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 24, 24, 24)

        title = QLabel("Samad Account")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #111111;")
        layout.addWidget(title)

        note = QLabel("Stored locally on your Windows account and sent directly to stu.iust.ac.ir.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #71717A; font-size: 11.5px;")
        layout.addWidget(note)

        lbl_u = QLabel("Student ID (Username)")
        lbl_u.setStyleSheet("font-weight: bold;")
        self.et_user = QLineEdit(username)
        self.et_user.setPlaceholderText("e.g. 402531054")
        layout.addWidget(lbl_u)
        layout.addWidget(self.et_user)

        lbl_p = QLabel("Password")
        lbl_p.setStyleSheet("font-weight: bold;")
        self.et_pass = QLineEdit(password)
        self.et_pass.setEchoMode(QLineEdit.Password)
        self.et_pass.setPlaceholderText("Samad password")
        layout.addWidget(lbl_p)
        layout.addWidget(self.et_pass)

        self.chk_show = QCheckBox("Show password")
        self.chk_show.setStyleSheet("color: #52525B; font-size: 11.5px;")
        self.chk_show.toggled.connect(
            lambda checked: self.et_pass.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)
        )
        layout.addWidget(self.chk_show)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        if cancelable:
            btn_cancel = QPushButton("CANCEL")
            btn_cancel.setObjectName("btnCancel")
            btn_cancel.clicked.connect(self.reject)
            btn_row.addWidget(btn_cancel)

        btn_save = QPushButton("DONE")
        btn_save.setObjectName("btnSave")
        btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(btn_save)
        layout.addLayout(btn_row)

    def _on_save(self):
        if not self.et_user.text().strip() or not self.et_pass.text().strip():
            return
        self.accept()

    def get_values(self) -> tuple[str, str]:
        return self.et_user.text().strip(), self.et_pass.text().strip()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SamadYar — IUST Food Automation")
        self.setWindowIcon(create_app_icon())
        self.setMinimumSize(860, 620)
        self.resize(900, 650)

        self.cfg = load_config()
        self.client = SamadClient()
        self.worker: ReserveWorker | None = None
        self.is_auto_running = False
        self.current_selfs: list[tuple[str, str]] = [
            tuple(x) for x in self.cfg.get("selfs", DEFAULT_SELFS)
        ]
        self.day_buttons: dict[str, QPushButton] = {}

        self.loop_timer = QTimer(self)
        self.loop_timer.setInterval(INTERVAL_MS)
        self.loop_timer.timeout.connect(self.run_check_cycle)

        self._setup_tray()
        self._setup_ui()
        self._refresh_account_header(None)
        self._populate_self_dropdown()

        if not self.cfg.get("username") or not self.cfg.get("password"):
            QTimer.singleShot(150, lambda: self.open_account_dialog(cancelable=False))

    def _setup_tray(self):
        self.tray = QSystemTrayIcon(create_app_icon(), self)
        menu = QMenu()
        act_show = menu.addAction("Open SamadYar")
        act_show.triggered.connect(self.showNormal)
        act_quit = menu.addAction("Quit")
        act_quit.triggered.connect(self.close)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.showNormal() if reason == QSystemTrayIcon.DoubleClick else None
        )
        self.tray.show()

    def _setup_ui(self):
        self.setStyleSheet(
            """
            QMainWindow { background-color: #F2F3F7; }
            QFrame#BubbleCard {
                background-color: #FFFFFF;
                border: 1px solid #EAECEF;
                border-radius: 28px;
            }
            QFrame#DarkBubbleCard {
                background-color: #111111;
                border-radius: 28px;
            }
            QComboBox {
                background-color: #F4F5F8;
                border: 1px solid #E4E4E7;
                border-radius: 18px;
                padding: 10px 14px;
                color: #111111;
                font-size: 12.5px;
                font-weight: 600;
            }
            QComboBox::drop-down { border: none; width: 30px; }
            QPushButton#PillBlack {
                background-color: #111111; color: #FFFFFF;
                border-radius: 20px; padding: 10px 24px;
                font-weight: bold; font-size: 11.5px; letter-spacing: 0.6px;
            }
            QPushButton#PillBlack:hover { background-color: #27272A; }
            QPushButton#PillBlack:disabled { background-color: #A1A1AA; }
            QPushButton#PillSoft {
                background-color: #F4F5F8; color: #111111;
                border: none; border-radius: 16px;
                padding: 8px 16px; font-weight: bold; font-size: 11px;
            }
            QPushButton#PillSoft:hover { background-color: #E4E4E7; }
            QPushButton#NavPill {
                background-color: transparent; color: #71717A;
                border: none; border-radius: 16px;
                padding: 7px 18px; font-weight: bold; font-size: 11.5px;
            }
            QPushButton#NavPill:checked {
                background-color: #111111; color: #FFFFFF;
            }
            QPushButton#DayChip {
                background-color: #F4F5F8; color: #A1A1AA;
                border: 1px solid #E4E4E7; border-radius: 16px;
                padding: 7px 0px; font-weight: bold; font-size: 11px;
            }
            QPushButton#DayChip:checked {
                background-color: #111111; color: #FFFFFF;
                border: 1px solid #111111;
            }
            """
        )

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 18, 22, 22)
        outer.setSpacing(16)

        # ================= TOP BUBBLE HEADER BAR =================
        top_bar = QFrame()
        top_bar.setObjectName("BubbleCard")
        apply_bubble_shadow(top_bar, blur=24, y_offset=4, alpha=12)
        tb_l = QHBoxLayout(top_bar)
        tb_l.setContentsMargins(20, 12, 20, 12)
        tb_l.setSpacing(14)

        # Brand Badge
        brand_dot = QLabel()
        brand_dot.setPixmap(create_app_icon().pixmap(34, 34))
        tb_l.addWidget(brand_dot)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        lbl_brand = QLabel("SAMADYAR")
        lbl_brand.setStyleSheet("color: #111111; font-size: 16px; font-weight: bold; letter-spacing: 1px;")
        self.tv_account_info = QLabel("ID: NOT SET")
        self.tv_account_info.setStyleSheet("color: #71717A; font-size: 11px; font-weight: bold;")
        brand_col.addWidget(lbl_brand)
        brand_col.addWidget(self.tv_account_info)
        tb_l.addLayout(brand_col)

        tb_l.addStretch()

        # Pill Tab Switcher (Dashboard / Logs)
        nav_wrap = QFrame()
        nav_wrap.setStyleSheet("background-color: #F4F5F8; border-radius: 20px;")
        nav_l = QHBoxLayout(nav_wrap)
        nav_l.setContentsMargins(4, 4, 4, 4)
        nav_l.setSpacing(4)

        self.btn_tab_dash = QPushButton("Dashboard")
        self.btn_tab_dash.setObjectName("NavPill")
        self.btn_tab_dash.setCheckable(True)
        self.btn_tab_dash.setChecked(True)
        self.btn_tab_dash.setCursor(Qt.PointingHandCursor)

        self.btn_tab_logs = QPushButton("Logs")
        self.btn_tab_logs.setObjectName("NavPill")
        self.btn_tab_logs.setCheckable(True)
        self.btn_tab_logs.setCursor(Qt.PointingHandCursor)

        self.btn_tab_dash.clicked.connect(lambda: self.switch_tab(0))
        self.btn_tab_logs.clicked.connect(lambda: self.switch_tab(1))
        nav_l.addWidget(self.btn_tab_dash)
        nav_l.addWidget(self.btn_tab_logs)
        tb_l.addWidget(nav_wrap)

        tb_l.addStretch()

        # Wallet Bubble Pill
        wallet_pill = QFrame()
        wallet_pill.setStyleSheet(
            "background-color: #F4F5F8; border-radius: 18px; border: 1px solid #E4E4E7;"
        )
        w_layout = QHBoxLayout(wallet_pill)
        w_layout.setContentsMargins(12, 6, 14, 6)
        w_layout.setSpacing(7)
        w_icon = QLabel()
        w_icon.setPixmap(create_wallet_pixmap())
        w_icon.setStyleSheet("border: none;")
        self.tv_wallet = QLabel("— IRR")
        self.tv_wallet.setStyleSheet("color: #111111; font-size: 12px; font-weight: bold; border: none;")
        w_layout.addWidget(w_icon)
        w_layout.addWidget(self.tv_wallet)
        tb_l.addWidget(wallet_pill)

        btn_account = QPushButton("ACCOUNT")
        btn_account.setObjectName("PillSoft")
        btn_account.setCursor(Qt.PointingHandCursor)
        btn_account.clicked.connect(lambda: self.open_account_dialog(cancelable=True))
        tb_l.addWidget(btn_account)

        outer.addWidget(top_bar)

        # ================= STACKED PAGES (0: Dashboard, 1: Logs) =================
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, stretch=1)

        # ---- PAGE 0: DASHBOARD ----
        dash_page = QWidget()
        dash_layout = QHBoxLayout(dash_page)
        dash_layout.setContentsMargins(0, 0, 0, 0)
        dash_layout.setSpacing(18)

        # Left Bubble Card: Monitor + Self + Day Filters
        ctrl_card = QFrame()
        ctrl_card.setObjectName("BubbleCard")
        apply_bubble_shadow(ctrl_card)
        c_layout = QVBoxLayout(ctrl_card)
        c_layout.setContentsMargins(22, 22, 22, 22)
        c_layout.setSpacing(14)

        c_top = QHBoxLayout()
        c_st = QVBoxLayout()
        c_st.setSpacing(3)
        c_sub = QLabel("AUTO MONITOR —")
        c_sub.setStyleSheet("color: #71717A; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;")
        self.tv_state = QLabel("STANDBY")
        self.tv_state.setStyleSheet("color: #111111; font-size: 24px; font-weight: bold;")
        c_st.addWidget(c_sub)
        c_st.addWidget(self.tv_state)
        c_top.addLayout(c_st)
        c_top.addStretch()

        self.toggle_auto = PillToggleSwitch()
        self.toggle_auto.clicked.connect(self.on_toggle_auto)
        c_top.addWidget(self.toggle_auto)
        c_layout.addLayout(c_top)

        lbl_self = QLabel("DINING HALL (SELF)")
        lbl_self.setStyleSheet("color: #71717A; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;")
        c_layout.addWidget(lbl_self)

        self.cmb_self = QComboBox()
        self.cmb_self.currentIndexChanged.connect(self.on_self_changed)
        c_layout.addWidget(self.cmb_self)

        lbl_days_filter = QLabel("RESERVE THESE DAYS")
        lbl_days_filter.setStyleSheet("color: #71717A; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;")
        c_layout.addWidget(lbl_days_filter)

        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        saved_days = set(self.cfg.get("selected_days", ALL_RESERVE_DAYS))
        for full_day in ALL_RESERVE_DAYS:
            btn = QPushButton(SHORT_DAY_LABELS[full_day])
            btn.setObjectName("DayChip")
            btn.setCheckable(True)
            btn.setChecked(full_day in saved_days)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(self.on_day_filter_changed)
            self.day_buttons[full_day] = btn
            chips_row.addWidget(btn)
        c_layout.addLayout(chips_row)

        c_layout.addStretch()

        c_bot = QHBoxLayout()
        self.tv_next_check = QLabel("Every 5m in background")
        self.tv_next_check.setStyleSheet(
            "background-color: #F4F5F8; color: #52525B; border-radius: 16px; "
            "padding: 8px 14px; font-size: 11.5px; font-weight: 600;"
        )
        c_bot.addWidget(self.tv_next_check)
        c_bot.addStretch()

        self.btn_check_now = QPushButton("CHECK NOW")
        self.btn_check_now.setObjectName("PillBlack")
        self.btn_check_now.setCursor(Qt.PointingHandCursor)
        self.btn_check_now.clicked.connect(self.run_check_cycle)
        c_bot.addWidget(self.btn_check_now)
        c_layout.addLayout(c_bot)

        dash_layout.addWidget(ctrl_card, stretch=4)

        # Right Bubble Card: Next Week Lunch Status
        sched_card = QFrame()
        sched_card.setObjectName("BubbleCard")
        apply_bubble_shadow(sched_card)
        s_layout = QVBoxLayout(sched_card)
        s_layout.setContentsMargins(22, 22, 22, 22)
        s_layout.setSpacing(12)

        lbl_sched = QLabel("NEXT WEEK LUNCH STATUS —")
        lbl_sched.setStyleSheet("color: #71717A; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;")
        s_layout.addWidget(lbl_sched)

        self.tv_banner = QLabel("Click CHECK NOW or enable Auto Monitor.")
        self.tv_banner.setWordWrap(True)
        self.tv_banner.setStyleSheet(
            "background-color: #F4F5F8; color: #3F3F46; border-radius: 16px; "
            "padding: 12px 16px; font-size: 12.5px; font-weight: 500;"
        )
        s_layout.addWidget(self.tv_banner)

        self.days_container = QVBoxLayout()
        self.days_container.setSpacing(10)
        empty_lbl = QLabel("No schedule loaded yet.")
        empty_lbl.setStyleSheet("color: #71717A; font-size: 12.5px; padding: 8px;")
        self.days_container.addWidget(empty_lbl)
        s_layout.addLayout(self.days_container)
        s_layout.addStretch()

        dash_layout.addWidget(sched_card, stretch=5)
        self.pages.addWidget(dash_page)

        # ---- PAGE 1: DEDICATED LOGS TAB ----
        logs_page = QWidget()
        lp_layout = QVBoxLayout(logs_page)
        lp_layout.setContentsMargins(0, 0, 0, 0)

        logs_card = QFrame()
        logs_card.setObjectName("DarkBubbleCard")
        apply_bubble_shadow(logs_card)
        l_layout = QVBoxLayout(logs_card)
        l_layout.setContentsMargins(22, 20, 22, 20)
        l_layout.setSpacing(10)

        l_hdr = QHBoxLayout()
        lbl_logs = QLabel("SYSTEM & SERVER LOGS —")
        lbl_logs.setStyleSheet("color: #A1A1AA; font-size: 11px; font-weight: bold; letter-spacing: 1px;")
        l_hdr.addWidget(lbl_logs)
        l_hdr.addStretch()

        btn_clear = QPushButton("CLEAR LOGS")
        btn_clear.setStyleSheet(
            "background-color: #27272A; color: #FFFFFF; border-radius: 14px; "
            "padding: 6px 14px; font-weight: bold; font-size: 10.5px;"
        )
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.clicked.connect(lambda: self.te_logs.setPlainText("Logs cleared."))
        l_hdr.addWidget(btn_clear)
        l_layout.addLayout(l_hdr)

        self.te_logs = QTextEdit()
        self.te_logs.setReadOnly(True)
        self.te_logs.setFont(QFont("Consolas", 10))
        self.te_logs.setStyleSheet("background-color: #111111; color: #E4E4E7; border: none;")
        self.te_logs.setPlainText(f"[{datetime.now().strftime('%H:%M:%S')}] SamadYar ready.")
        l_layout.addWidget(self.te_logs)

        lp_layout.addWidget(logs_card)
        self.pages.addWidget(logs_page)

    def switch_tab(self, index: int):
        self.pages.setCurrentIndex(index)
        self.btn_tab_dash.setChecked(index == 0)
        self.btn_tab_logs.setChecked(index == 1)

    def append_log(self, msg: str):
        now = datetime.now().strftime("%H:%M:%S")
        self.te_logs.append(f"[{now}] {msg}")

    def _refresh_account_header(self, credit: int | None):
        u = self.cfg.get("username", "").strip() or "NOT SET"
        self.tv_account_info.setText(f"ID: {u}")
        if credit is not None:
            self.tv_wallet.setText(f"{credit:,} IRR")
        else:
            self.tv_wallet.setText("— IRR")

    def _populate_self_dropdown(self):
        self.cmb_self.blockSignals(True)
        self.cmb_self.clear()
        saved_id = str(self.cfg.get("self_id", "29"))
        selected_idx = 0
        for idx, (sid, sname) in enumerate(self.current_selfs):
            self.cmb_self.addItem(sname, sid)
            if sid == saved_id:
                selected_idx = idx
        self.cmb_self.setCurrentIndex(selected_idx)
        self.cmb_self.blockSignals(False)

    def on_self_changed(self, index: int):
        if index < 0:
            return
        sid = self.cmb_self.itemData(index)
        if sid:
            self.cfg["self_id"] = str(sid)
            save_config(self.cfg)
            self.append_log(f"Dining hall changed to Self {sid}")

    def on_day_filter_changed(self):
        selected = [d for d in ALL_RESERVE_DAYS if self.day_buttons[d].isChecked()]
        self.cfg["selected_days"] = selected
        save_config(self.cfg)
        short = ", ".join(SHORT_DAY_LABELS[d] for d in selected) if selected else "None"
        self.append_log(f"Reserve days updated: {short}")

    def open_account_dialog(self, cancelable: bool = True):
        dlg = LoginDialog(
            self,
            username=self.cfg.get("username", ""),
            password=self.cfg.get("password", ""),
            cancelable=cancelable,
        )
        if dlg.exec() == QDialog.Accepted:
            u, p = dlg.get_values()
            self.cfg["username"] = u
            self.cfg["password"] = p
            save_config(self.cfg)
            self._refresh_account_header(None)
            self.append_log(f"Account saved: {u}")

    def on_toggle_auto(self, checked: bool):
        if not self.cfg.get("username") or not self.cfg.get("password"):
            self.toggle_auto.setChecked(False)
            self.open_account_dialog(cancelable=False)
            return

        self.is_auto_running = checked
        if checked:
            self.tv_state.setText("ACTIVE")
            self.loop_timer.start()
            self.append_log("Auto Monitor started (every 5 min).")
            self.run_check_cycle()
        else:
            self.loop_timer.stop()
            self.tv_state.setText("STANDBY")
            self.tv_next_check.setText("Every 5m in background")
            self.append_log("Auto Monitor stopped.")

    def run_check_cycle(self):
        if not self.cfg.get("username") or not self.cfg.get("password"):
            self.open_account_dialog(cancelable=False)
            return
        if self.worker and self.worker.isRunning():
            return

        self.tv_state.setText("CHECKING...")
        self.btn_check_now.setEnabled(False)
        self_id = str(self.cfg.get("self_id", "29"))
        allowed_days = {d for d in ALL_RESERVE_DAYS if self.day_buttons[d].isChecked()}

        self.worker = ReserveWorker(
            self.client,
            self.cfg["username"],
            self.cfg["password"],
            self_id,
            allowed_days,
        )
        self.worker.log_sig.connect(self.append_log)
        self.worker.meta_sig.connect(self._on_meta_updated)
        self.worker.result_sig.connect(self._on_cycle_result)
        self.worker.error_sig.connect(self._on_cycle_error)
        self.worker.start()

    def _on_meta_updated(self, selfs: list, credit):
        if selfs and selfs != self.current_selfs:
            self.current_selfs = selfs
            self.cfg["selfs"] = selfs
            save_config(self.cfg)
            self._populate_self_dropdown()
        if credit is not None:
            self._refresh_account_header(credit)

    def _on_cycle_result(self, res: CycleResult):
        self.btn_check_now.setEnabled(True)
        self._update_after_cycle_status()

        self.tv_banner.setText(f"{res.overall_status}  —  {res.server_message}")
        if res.banner_status == "success":
            self.tv_banner.setStyleSheet(
                "background-color: #ECFDF5; color: #065F46; border-radius: 16px; padding: 12px 16px; font-size: 12.5px; font-weight: 600;"
            )
        elif res.banner_status == "error":
            self.tv_banner.setStyleSheet(
                "background-color: #FEF2F2; color: #991B1B; border-radius: 16px; padding: 12px 16px; font-size: 12.5px; font-weight: 600;"
            )
        else:
            self.tv_banner.setStyleSheet(
                "background-color: #F4F5F8; color: #3F3F46; border-radius: 16px; padding: 12px 16px; font-size: 12.5px; font-weight: 500;"
            )

        self._render_days(res.days)

        newly_reserved = [d for d in res.days if "Reserved in this run" in d.detail]
        if newly_reserved or res.overall_status.startswith("SUCCESS"):
            summary = ", ".join(f"{d.day_name} ({d.jalali_date})" for d in newly_reserved) or res.overall_status
            self.tray.showMessage(
                "SamadYar: Reservation Confirmed!",
                f"Reserved: {summary}",
                QSystemTrayIcon.Information,
                8000,
            )
            self.append_log("Windows confirmation notification sent!")

    def _on_cycle_error(self, err: str):
        self.btn_check_now.setEnabled(True)
        self.append_log(err)
        self.tv_banner.setText(err)
        self.tv_banner.setStyleSheet(
            "background-color: #FEF2F2; color: #991B1B; border-radius: 16px; padding: 12px 16px; font-size: 12.5px; font-weight: 600;"
        )
        self._update_after_cycle_status()

    def _update_after_cycle_status(self):
        if self.is_auto_running:
            self.tv_state.setText("ACTIVE")
            next_t = (datetime.now() + timedelta(milliseconds=INTERVAL_MS)).strftime("%H:%M:%S")
            self.tv_next_check.setText(f"Next check at {next_t}")
        else:
            self.tv_state.setText("STANDBY")
            self.tv_next_check.setText("Every 5m in background")

    def _render_days(self, days: list):
        while self.days_container.count():
            item = self.days_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not days:
            lbl = QLabel("No schedule loaded yet.")
            lbl.setStyleSheet("color: #71717A; font-size: 12.5px; padding: 8px;")
            self.days_container.addWidget(lbl)
            return

        for d in days:
            row_frame = QFrame()
            row_frame.setStyleSheet("background-color: #F4F5F8; border-radius: 20px;")
            row_l = QHBoxLayout(row_frame)
            row_l.setContentsMargins(14, 12, 16, 12)
            row_l.setSpacing(12)

            dot_lbl = QLabel()
            dot_lbl.setPixmap(create_status_dot_pixmap(d.status))
            row_l.addWidget(dot_lbl)

            text_col = QVBoxLayout()
            text_col.setSpacing(1)
            day_lbl = QLabel(f"{d.day_name.upper()}  •  {d.jalali_date}")
            day_lbl.setStyleSheet("color: #111111; font-size: 12.5px; font-weight: bold;")
            detail_lbl = QLabel(d.detail)
            detail_lbl.setStyleSheet("color: #71717A; font-size: 11px;")
            text_col.addWidget(day_lbl)
            text_col.addWidget(detail_lbl)
            row_l.addLayout(text_col)
            row_l.addStretch()

            if d.status == "OK":
                b_txt, bg, fg = "RESERVED", "#111111", "#FFFFFF"
            elif d.status == "FAILED":
                b_txt, bg, fg = "FULL / FAILED", "#FEE2E2", "#991B1B"
            elif d.status == "OPEN":
                b_txt, bg, fg = "OPEN", "#E4E4E7", "#111111"
            elif d.status == "SKIPPED":
                b_txt, bg, fg = "SKIPPED", "#E4E4E7", "#52525B"
            else:
                b_txt, bg, fg = "EMPTY", "#FFFFFF", "#71717A"

            badge = QLabel(b_txt)
            badge.setStyleSheet(
                f"background-color: {bg}; color: {fg}; border-radius: 12px; "
                "padding: 5px 14px; font-size: 10.5px; font-weight: bold;"
            )
            row_l.addWidget(badge)
            self.days_container.addWidget(row_frame)

    def closeEvent(self, event):
        self.loop_timer.stop()
        if self.worker and self.worker.isRunning():
            self.worker.quit()
            self.worker.wait(1500)
        self.tray.hide()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
