import json
import os
import sys
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QPointF, QRectF, QSize, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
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

INK = "#0B0B0B"
SURFACE = "#FFFFFF"
CANVAS = "#F4F4F4"
FILL = "#F1F1F1"
ROW_FILL = "#F6F6F6"
LINE = "#E7E7E7"
MUTED = "#6E6E6E"
FAINT = "#9A9A9A"
ON_DARK = "#F2F2F2"
ON_DARK_MUTED = "#9A9A9A"
DARK_FILL = "#1C1C1C"
DARK_LINE = "#333333"


def get_config_path() -> str:
    """Store config in %LOCALAPPDATA%\\SamadYar so Program Files install never hits PermissionError."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    app_dir = os.path.join(base, "SamadYar")
    os.makedirs(app_dir, exist_ok=True)
    return os.path.join(app_dir, "config.json")


CONFIG_FILE = get_config_path()


def apply_bubble_shadow(widget: QWidget, blur: int = 26, y_offset: int = 5, alpha: int = 16):
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(blur)
    shadow.setOffset(0, y_offset)
    shadow.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(shadow)


# ---------------------------------------------------------------------------
# Hand-drawn bubble iconography (monochrome only)
# ---------------------------------------------------------------------------


def draw_app_icon(p: QPainter, x: float, y: float, s: float):
    p.save()
    p.translate(x, y)
    k = s / 64.0
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(INK))
    p.drawRoundedRect(QRectF(4 * k, 4 * k, 56 * k, 56 * k), 18 * k, 18 * k)

    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QPointF(32 * k, 17 * k), 3 * k, 3 * k)
    p.drawPie(QRectF(16 * k, 20 * k, 32 * k, 32 * k), 0, 180 * 16)
    p.drawRoundedRect(QRectF(12.5 * k, 40 * k, 39 * k, 5 * k), 2.5 * k, 2.5 * k)

    pen = QPen(QColor("#FFFFFF"), 1.6 * k)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.setOpacity(0.55)
    p.drawEllipse(QPointF(47 * k, 17 * k), 4.2 * k, 4.2 * k)
    p.restore()


def create_app_icon() -> QIcon:
    icon = QIcon()
    for size in (24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        draw_app_icon(p, 0, 0, size)
        p.end()
        icon.addPixmap(pm)
    return icon


def create_glyph_pixmap(kind: str, color: str = INK, size: int = 20) -> QPixmap:
    """Bubbly line glyphs drawn with round caps."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    k = size / 24.0
    pen = QPen(QColor(color), max(1.5, 2.0 * k))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if kind == "wallet":
        p.drawRoundedRect(QRectF(3.5 * k, 6 * k, 17 * k, 12.5 * k), 3.5 * k, 3.5 * k)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(15.3 * k, 12.2 * k), 1.25 * k, 1.25 * k)
    elif kind == "person":
        p.drawEllipse(QPointF(12 * k, 9 * k), 3.6 * k, 3.6 * k)
        path = QPainterPath()
        path.moveTo(5 * k, 20 * k)
        path.cubicTo(5 * k, 16.2 * k, 8.1 * k, 14.3 * k, 12 * k, 14.3 * k)
        path.cubicTo(15.9 * k, 14.3 * k, 19 * k, 16.2 * k, 19 * k, 20 * k)
        p.drawPath(path)
    elif kind == "minus":
        p.drawLine(QPointF(7 * k, 12 * k), QPointF(17 * k, 12 * k))
    elif kind == "refresh":
        rect = QRectF(5 * k, 5 * k, 14 * k, 14 * k)
        p.drawArc(rect, 60 * 16, 290 * 16)
        path = QPainterPath()
        path.moveTo(16.5 * k, 3.4 * k)
        path.lineTo(16.5 * k, 7.2 * k)
        path.lineTo(12.7 * k, 7.2 * k)
        p.drawPath(path)
    p.end()
    return pm


def create_status_bubble(status: str, size: int = 34) -> QPixmap:
    """Draw the circular bubble status icon used on day rows."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    s = float(size)
    c = s / 2.0
    r = c - 1.5
    pen_w = max(2.1, s * 0.085)

    if status == "OK":
        p.setBrush(QColor(INK))
        p.drawEllipse(QPointF(c, c), r, r)
        pen = QPen(QColor("#FFFFFF"), pen_w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(c - r * 0.36, c + r * 0.02), QPointF(c - r * 0.08, c + r * 0.30))
        p.drawLine(QPointF(c - r * 0.08, c + r * 0.30), QPointF(c + r * 0.40, c - r * 0.26))
    elif status == "FAILED":
        p.setBrush(QColor(INK))
        p.drawEllipse(QPointF(c, c), r, r)
        pen = QPen(QColor("#FFFFFF"), pen_w, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        d = r * 0.32
        p.drawLine(QPointF(c - d, c - d), QPointF(c + d, c + d))
        p.drawLine(QPointF(c + d, c - d), QPointF(c - d, c + d))
    elif status == "OPEN":
        p.setBrush(QColor(FILL))
        p.drawEllipse(QPointF(c, c), r, r)
        p.setBrush(QColor(INK))
        p.drawEllipse(QPointF(c, c), r * 0.34, r * 0.34)
    elif status == "SKIPPED":
        p.setBrush(QColor(FILL))
        p.drawEllipse(QPointF(c, c), r, r)
        pen = QPen(QColor(MUTED), pen_w, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(c - r * 0.34, c), QPointF(c + r * 0.34, c))
    else:
        p.setBrush(QColor(FILL))
        p.drawEllipse(QPointF(c, c), r, r)
        pen = QPen(QColor(FAINT), pen_w, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(c - r * 0.34, c), QPointF(c + r * 0.34, c))

    p.end()
    return pm


class PillToggleSwitch(QAbstractButton):
    """Bubbly toggle designed for the black control card."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(58, 32)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)

        if self.isChecked():
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(0, 0, self.width(), self.height(), 16, 16)
            p.setBrush(QColor(INK))
            thumb_x = self.width() - 28
        else:
            p.setBrush(QColor("#2B2B2B"))
            p.drawRoundedRect(0, 0, self.width(), self.height(), 16, 16)
            p.setBrush(QColor("#FFFFFF"))
            thumb_x = 4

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
        self.setWindowTitle("SamadYar Account")
        self.setFixedWidth(400)
        self.setStyleSheet(
            """
            QDialog { background-color: #FFFFFF; }
            QLabel { color: #0B0B0B; font-size: 12px; background: transparent; }
            QLineEdit {
                border: none; border-radius: 16px;
                padding: 12px 14px; background: #F1F1F1; color: #0B0B0B; font-size: 13px;
            }
            QLineEdit:focus { background: #FFFFFF; border: 1.5px solid #0B0B0B; }
            QCheckBox { color: #6E6E6E; font-size: 11.5px; spacing: 8px; }
            QCheckBox::indicator { width: 16px; height: 16px; border: 1.5px solid #0B0B0B; border-radius: 5px; background: #FFFFFF; }
            QCheckBox::indicator:checked { background: #0B0B0B; }
            QPushButton#btnSave {
                background-color: #0B0B0B; color: #FFFFFF; border: none; border-radius: 18px;
                padding: 0px 26px; font-weight: bold; font-size: 11px; letter-spacing: 0.8px;
            }
            QPushButton#btnSave:hover { background-color: #272727; }
            QPushButton#btnCancel {
                background-color: #F1F1F1; color: #0B0B0B; border: none;
                border-radius: 18px; padding: 0px 22px; font-weight: bold; font-size: 11px; letter-spacing: 0.8px;
            }
            QPushButton#btnCancel:hover { background-color: #E4E4E4; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(28, 28, 28, 24)

        # Bubble badge
        badge = QLabel()
        badge.setFixedSize(52, 52)
        badge.setPixmap(create_app_icon().pixmap(52, 52))
        badge.setStyleSheet("background: transparent;")
        layout.addWidget(badge)

        title = QLabel("Samad account")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #0B0B0B;")
        layout.addWidget(title)

        note = QLabel("Stored only on this PC and sent directly to stu.iust.ac.ir.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #6E6E6E; font-size: 12px;")
        layout.addWidget(note)
        layout.addSpacing(8)

        lbl_u = QLabel("STUDENT ID")
        lbl_u.setStyleSheet("font-weight: bold; font-size: 10.5px; letter-spacing: 1px; color: #6E6E6E;")
        self.et_user = QLineEdit(username)
        self.et_user.setPlaceholderText("e.g. 402531054")
        layout.addWidget(lbl_u)
        layout.addWidget(self.et_user)

        lbl_p = QLabel("PASSWORD")
        lbl_p.setStyleSheet("font-weight: bold; font-size: 10.5px; letter-spacing: 1px; color: #6E6E6E;")
        self.et_pass = QLineEdit(password)
        self.et_pass.setEchoMode(QLineEdit.Password)
        self.et_pass.setPlaceholderText("Samad password")
        layout.addWidget(lbl_p)
        layout.addWidget(self.et_pass)

        self.chk_show = QCheckBox("Show password")
        self.chk_show.toggled.connect(
            lambda checked: self.et_pass.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)
        )
        layout.addWidget(self.chk_show)
        layout.addSpacing(6)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        if cancelable:
            btn_cancel = QPushButton("CANCEL")
            btn_cancel.setObjectName("btnCancel")
            btn_cancel.setFixedHeight(36)
            btn_cancel.setMinimumWidth(108)
            btn_cancel.setCursor(Qt.PointingHandCursor)
            btn_cancel.clicked.connect(self.reject)
            btn_row.addWidget(btn_cancel)

        btn_save = QPushButton("SAVE")
        btn_save.setObjectName("btnSave")
        btn_save.setFixedHeight(36)
        btn_save.setMinimumWidth(108)
        btn_save.setCursor(Qt.PointingHandCursor)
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
        self.setMinimumSize(900, 640)
        self.resize(960, 680)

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
            f"""
            QMainWindow {{ background-color: {CANVAS}; }}
            QWidget {{ color: {INK}; }}
            QFrame#BubbleCard {{
                background-color: {SURFACE};
                border: 1px solid {LINE};
                border-radius: 28px;
            }}
            QFrame#DarkBubbleCard {{
                background-color: {INK};
                border: none;
                border-radius: 28px;
            }}
            QFrame#HeaderCard {{
                background-color: {SURFACE};
                border: 1px solid {LINE};
                border-radius: 28px;
            }}
            QLabel {{ background: transparent; }}
            QComboBox {{
                background-color: {DARK_FILL};
                border: 1px solid {DARK_LINE};
                border-radius: 16px;
                padding: 11px 16px;
                color: {ON_DARK};
                font-size: 13px;
                font-weight: 600;
            }}
            QComboBox:hover {{ border: 1px solid #555555; }}
            QComboBox::drop-down {{ border: none; width: 30px; }}
            QComboBox QAbstractItemView {{
                background-color: {INK}; color: {ON_DARK};
                border: 1px solid {DARK_LINE}; border-radius: 12px;
                selection-background-color: {SURFACE}; selection-color: {INK};
                outline: none; padding: 6px;
            }}
            QPushButton#PillWhite {{
                background-color: {SURFACE}; color: {INK};
                border: none; border-radius: 21px; padding: 0px 26px;
                font-weight: bold; font-size: 11.5px; letter-spacing: 0.8px;
            }}
            QPushButton#PillWhite:hover {{ background-color: #E9E9E9; }}
            QPushButton#PillWhite:pressed {{ background-color: #DADADA; }}
            QPushButton#PillWhite:disabled {{ background-color: #6B6B6B; color: #D4D4D4; }}
            QPushButton#PillSoft {{
                background-color: {FILL}; color: {INK};
                border: none; border-radius: 17px;
                padding: 8px 16px; font-weight: bold; font-size: 11px; letter-spacing: 0.5px;
            }}
            QPushButton#PillSoft:hover {{ background-color: #E4E4E4; }}
            QPushButton#PillDark {{
                background-color: {DARK_FILL}; color: {ON_DARK};
                border: none; border-radius: 15px;
                padding: 0px 16px; font-weight: bold; font-size: 10.5px; letter-spacing: 0.6px;
            }}
            QPushButton#PillDark:hover {{ background-color: #2C2C2C; }}
            QPushButton#NavPill {{
                background-color: transparent; color: {MUTED};
                border: none; border-radius: 16px;
                padding: 8px 20px; font-weight: bold; font-size: 11.5px;
            }}
            QPushButton#NavPill:hover {{ color: {INK}; }}
            QPushButton#NavPill:checked {{
                background-color: {INK}; color: {SURFACE};
            }}
            QPushButton#DayChip {{
                background-color: {DARK_FILL}; color: {ON_DARK_MUTED};
                border: 1px solid {DARK_LINE}; border-radius: 16px;
                padding: 8px 0px; font-weight: bold; font-size: 11px;
            }}
            QPushButton#DayChip:hover {{ border: 1px solid #666666; }}
            QPushButton#DayChip:checked {{
                background-color: {SURFACE}; color: {INK};
                border: 1px solid {SURFACE};
            }}
            QPushButton#AccountBubble {{
                background-color: {FILL}; border: none; border-radius: 22px;
            }}
            QPushButton#AccountBubble:hover {{ background-color: #E4E4E4; }}
            QTextEdit#LogsBox {{
                background-color: {INK}; color: #E4E4E4;
                border: none; selection-background-color: #FFFFFF; selection-color: {INK};
            }}
            QScrollBar:vertical {{
                background: transparent; width: 8px; margin: 2px;
            }}
            QScrollBar::handle:vertical {{
                background: #3A3A3A; border-radius: 4px; min-height: 30px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
            """
        )

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 18, 22, 22)
        outer.setSpacing(16)

        # ================= HEADER =================
        top_bar = QFrame()
        top_bar.setObjectName("HeaderCard")
        apply_bubble_shadow(top_bar, blur=22, y_offset=4, alpha=12)
        tb_l = QHBoxLayout(top_bar)
        tb_l.setContentsMargins(16, 10, 14, 10)
        tb_l.setSpacing(12)

        brand_badge = QLabel()
        brand_badge.setPixmap(create_app_icon().pixmap(42, 42))
        tb_l.addWidget(brand_badge)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        lbl_brand = QLabel("SamadYar")
        lbl_brand.setStyleSheet(f"color: {INK}; font-size: 19px; font-weight: bold;")
        self.tv_account_info = QLabel("ID: NOT SET")
        self.tv_account_info.setStyleSheet(
            f"color: {MUTED}; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;"
        )
        brand_col.addWidget(lbl_brand)
        brand_col.addWidget(self.tv_account_info)
        tb_l.addLayout(brand_col)
        tb_l.addStretch()

        # Pill nav switcher
        nav_wrap = QFrame()
        nav_wrap.setObjectName("NavWrap")
        nav_wrap.setStyleSheet(f"QFrame#NavWrap {{ background-color: {FILL}; border-radius: 20px; }}")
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

        # Wallet pill
        wallet_pill = QFrame()
        wallet_pill.setObjectName("WalletPill")
        wallet_pill.setStyleSheet(
            f"QFrame#WalletPill {{ background-color: {SURFACE}; border-radius: 18px; border: 1px solid {LINE}; }}"
        )
        w_layout = QHBoxLayout(wallet_pill)
        w_layout.setContentsMargins(12, 6, 14, 6)
        w_layout.setSpacing(7)
        w_icon = QLabel()
        w_icon.setPixmap(create_glyph_pixmap("wallet", INK, 17))
        self.tv_wallet = QLabel("— IRR")
        self.tv_wallet.setStyleSheet(f"color: {INK}; font-size: 12px; font-weight: bold; border: none;")
        w_layout.addWidget(w_icon)
        w_layout.addWidget(self.tv_wallet)
        tb_l.addWidget(wallet_pill)

        # Account bubble
        btn_account = QPushButton()
        btn_account.setObjectName("AccountBubble")
        btn_account.setFixedSize(44, 44)
        btn_account.setIcon(QIcon(create_glyph_pixmap("person", INK, 20)))
        btn_account.setIconSize(QSize(20, 20))
        btn_account.setCursor(Qt.PointingHandCursor)
        btn_account.setToolTip("Account settings")
        btn_account.clicked.connect(lambda: self.open_account_dialog(cancelable=True))
        tb_l.addWidget(btn_account)
        outer.addWidget(top_bar)

        # ================= PAGES =================
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, stretch=1)

        # ---- PAGE 0: DASHBOARD ----
        dash_page = QWidget()
        dash_layout = QHBoxLayout(dash_page)
        dash_layout.setContentsMargins(0, 0, 0, 0)
        dash_layout.setSpacing(16)

        # ---- LEFT: black control card ----
        ctrl_card = QFrame()
        ctrl_card.setObjectName("DarkBubbleCard")
        apply_bubble_shadow(ctrl_card, blur=30, y_offset=6, alpha=26)
        c_layout = QVBoxLayout(ctrl_card)
        c_layout.setContentsMargins(24, 24, 24, 24)
        c_layout.setSpacing(12)

        c_top = QHBoxLayout()
        c_top.setSpacing(10)
        c_st = QVBoxLayout()
        c_st.setSpacing(2)
        c_sub = QLabel("AUTO MONITOR")
        c_sub.setStyleSheet(
            f"color: {ON_DARK_MUTED}; font-size: 10px; font-weight: bold; letter-spacing: 1.6px;"
        )
        self.tv_state = QLabel("STANDBY")
        self.tv_state.setStyleSheet(f"color: {ON_DARK}; font-size: 28px; font-weight: bold;")
        c_st.addWidget(c_sub)
        c_st.addWidget(self.tv_state)
        c_top.addLayout(c_st)
        c_top.addStretch()

        self.toggle_auto = PillToggleSwitch()
        self.toggle_auto.clicked.connect(self.on_toggle_auto)
        c_top.addWidget(self.toggle_auto, alignment=Qt.AlignVCenter)
        c_layout.addLayout(c_top)
        c_layout.addSpacing(6)

        lbl_self = QLabel("DINING HALL")
        lbl_self.setStyleSheet(
            f"color: {ON_DARK_MUTED}; font-size: 10px; font-weight: bold; letter-spacing: 1.6px;"
        )
        c_layout.addWidget(lbl_self)

        self.cmb_self = QComboBox()
        self.cmb_self.setCursor(Qt.PointingHandCursor)
        self.cmb_self.currentIndexChanged.connect(self.on_self_changed)
        c_layout.addWidget(self.cmb_self)
        c_layout.addSpacing(4)

        lbl_days_filter = QLabel("RESERVE THESE DAYS")
        lbl_days_filter.setStyleSheet(
            f"color: {ON_DARK_MUTED}; font-size: 10px; font-weight: bold; letter-spacing: 1.6px;"
        )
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
        c_bot.setSpacing(10)
        self.tv_next_check = QLabel("Every 5m in background")
        self.tv_next_check.setStyleSheet(
            f"color: {ON_DARK_MUTED}; font-size: 12px; font-weight: 500; background: transparent;"
        )
        c_bot.addWidget(self.tv_next_check, stretch=1)

        self.btn_check_now = QPushButton("CHECK NOW")
        self.btn_check_now.setObjectName("PillWhite")
        self.btn_check_now.setFixedHeight(42)
        self.btn_check_now.setCursor(Qt.PointingHandCursor)
        self.btn_check_now.clicked.connect(self.run_check_cycle)
        c_bot.addWidget(self.btn_check_now)
        c_layout.addLayout(c_bot)

        dash_layout.addWidget(ctrl_card, stretch=4)

        # ---- RIGHT: white schedule card ----
        sched_card = QFrame()
        sched_card.setObjectName("BubbleCard")
        apply_bubble_shadow(sched_card)
        s_layout = QVBoxLayout(sched_card)
        s_layout.setContentsMargins(24, 22, 24, 22)
        s_layout.setSpacing(10)

        s_hdr = QHBoxLayout()
        lbl_sched = QLabel("NEXT WEEK LUNCH")
        lbl_sched.setStyleSheet(
            f"color: {MUTED}; font-size: 10px; font-weight: bold; letter-spacing: 1.6px;"
        )
        s_hdr.addWidget(lbl_sched)
        s_hdr.addStretch()
        s_icon = QLabel()
        s_icon.setPixmap(create_glyph_pixmap("refresh", MUTED, 16))
        s_hdr.addWidget(s_icon)
        s_layout.addLayout(s_hdr)

        self.tv_banner = QLabel("Tap CHECK NOW or enable Auto Monitor.")
        self.tv_banner.setWordWrap(True)
        self.tv_banner.setStyleSheet(
            f"background-color: {FILL}; color: {MUTED}; border: 1px solid {FILL}; border-radius: 16px; "
            "padding: 12px 16px; font-size: 12.5px; font-weight: 500;"
        )
        s_layout.addWidget(self.tv_banner)

        self.days_container = QVBoxLayout()
        self.days_container.setSpacing(8)
        empty_lbl = QLabel("No schedule loaded yet.")
        empty_lbl.setStyleSheet(f"color: {MUTED}; font-size: 12.5px; padding: 8px;")
        self.days_container.addWidget(empty_lbl)
        s_layout.addLayout(self.days_container)
        s_layout.addStretch()

        dash_layout.addWidget(sched_card, stretch=5)
        self.pages.addWidget(dash_page)

        # ---- PAGE 1: LOGS ----
        logs_page = QWidget()
        lp_layout = QVBoxLayout(logs_page)
        lp_layout.setContentsMargins(0, 0, 0, 0)

        logs_card = QFrame()
        logs_card.setObjectName("DarkBubbleCard")
        apply_bubble_shadow(logs_card, blur=30, y_offset=6, alpha=26)
        l_layout = QVBoxLayout(logs_card)
        l_layout.setContentsMargins(24, 20, 24, 20)
        l_layout.setSpacing(12)

        l_hdr = QHBoxLayout()
        lbl_logs = QLabel("LIVE LOGS")
        lbl_logs.setStyleSheet(
            f"color: {ON_DARK_MUTED}; font-size: 10.5px; font-weight: bold; letter-spacing: 1.6px;"
        )
        l_hdr.addWidget(lbl_logs)
        l_hdr.addStretch()

        btn_clear = QPushButton("CLEAR")
        btn_clear.setObjectName("PillDark")
        btn_clear.setFixedHeight(30)
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.clicked.connect(lambda: self.te_logs.setPlainText(
            f"[{datetime.now().strftime('%H:%M:%S')}] Logs cleared."
        ))
        l_hdr.addWidget(btn_clear)
        l_layout.addLayout(l_hdr)

        self.te_logs = QTextEdit()
        self.te_logs.setObjectName("LogsBox")
        self.te_logs.setReadOnly(True)
        self.te_logs.setFont(QFont("Cascadia Mono", 10))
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

    def _set_banner(self, text: str, kind: str):
        self.tv_banner.setText(text)
        if kind == "success":
            self.tv_banner.setStyleSheet(
                f"background-color: {INK}; color: {SURFACE}; border: 1px solid {INK}; "
                "border-radius: 16px; padding: 12px 16px; font-size: 12.5px; font-weight: bold;"
            )
        elif kind == "error":
            self.tv_banner.setStyleSheet(
                f"background-color: {SURFACE}; color: {INK}; border: 1.5px solid {INK}; "
                "border-radius: 16px; padding: 12px 16px; font-size: 12.5px; font-weight: bold;"
            )
        else:
            self.tv_banner.setStyleSheet(
                f"background-color: {FILL}; color: {MUTED}; border: 1px solid {FILL}; "
                "border-radius: 16px; padding: 12px 16px; font-size: 12.5px; font-weight: 500;"
            )

    def _on_cycle_result(self, res: CycleResult):
        self.btn_check_now.setEnabled(True)
        self._update_after_cycle_status()

        self._set_banner(f"{res.overall_status}  —  {res.server_message}", res.banner_status)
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
        self._set_banner(err, "error")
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
                item.widget().setParent(None)
                item.widget().deleteLater()

        if not days:
            lbl = QLabel("No schedule loaded yet.")
            lbl.setStyleSheet(f"color: {MUTED}; font-size: 12.5px; padding: 8px;")
            self.days_container.addWidget(lbl)
            return

        for d in days:
            row_frame = QFrame()
            row_frame.setObjectName("DayRow")
            row_frame.setStyleSheet(f"QFrame#DayRow {{ background-color: {ROW_FILL}; border-radius: 18px; }}")
            row_l = QHBoxLayout(row_frame)
            row_l.setContentsMargins(12, 11, 14, 11)
            row_l.setSpacing(12)

            dot_lbl = QLabel()
            dot_lbl.setFixedSize(34, 34)
            dot_lbl.setPixmap(create_status_bubble(d.status, 34))
            row_l.addWidget(dot_lbl)

            text_col = QVBoxLayout()
            text_col.setSpacing(1)
            day_lbl = QLabel(f"{d.day_name.upper()}  •  {d.jalali_date}")
            day_lbl.setStyleSheet(f"color: {INK}; font-size: 12.5px; font-weight: bold; letter-spacing: 0.4px;")
            detail_lbl = QLabel(d.detail)
            detail_lbl.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
            text_col.addWidget(day_lbl)
            text_col.addWidget(detail_lbl)
            row_l.addLayout(text_col, 1)

            if d.status == "OK":
                b_txt, bg, fg, border = "RESERVED", INK, "#FFFFFF", INK
            elif d.status == "FAILED":
                b_txt, bg, fg, border = "FULL", "#1F1F1F", "#FFFFFF", "#1F1F1F"
            elif d.status == "OPEN":
                b_txt, bg, fg, border = "OPEN", SURFACE, INK, INK
            elif d.status == "SKIPPED":
                b_txt, bg, fg, border = "SKIPPED", FILL, MUTED, FILL
            else:
                b_txt = "LOCKED" if d.status == "DISABLED" else "EMPTY"
                bg, fg, border = FILL, MUTED, FILL

            badge = QLabel(b_txt)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                f"background-color: {bg}; color: {fg}; border: 1px solid {border}; border-radius: 12px; "
                "padding: 5px 12px; font-size: 9.5px; font-weight: bold; letter-spacing: 0.8px;"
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
