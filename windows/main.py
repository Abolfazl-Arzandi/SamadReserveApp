import json
import os
import sys
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from samad_client import CycleResult, DEFAULT_SELFS, SamadClient

CONFIG_FILE = "config.json"
INTERVAL_MS = 5 * 60 * 1000  # 5 minutes


def create_app_icon() -> QIcon:
    """Draw the monochrome SamadYar icon programmatically."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

    p.setBrush(QColor("#111111"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)

    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(29, 16, 6, 6)
    p.drawPie(16, 20, 32, 32, 0 * 16, 180 * 16)
    p.drawRoundedRect(14, 39, 36, 4, 2, 2)

    p.setBrush(QColor("#22C55E"))
    p.drawEllipse(42, 14, 8, 8)
    p.end()
    return QIcon(pm)


def create_wallet_pixmap() -> QPixmap:
    """Draw a crisp minimalist wallet icon."""
    pm = QPixmap(18, 18)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor("#111111"), 1.6)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(2, 4, 14, 10, 2.5, 2.5)
    p.drawRoundedRect(10, 7, 6, 4, 1.5, 1.5)
    p.setBrush(QColor("#111111"))
    p.drawEllipse(12, 8.5, 1.5, 1.5)
    p.end()
    return pm


def load_config() -> dict:
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"username": "", "password": "", "self_id": "29", "selfs": DEFAULT_SELFS}


def save_config(cfg: dict) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


class ReserveWorker(QThread):
    log_sig = Signal(str)
    meta_sig = Signal(list, object)
    result_sig = Signal(object)
    error_sig = Signal(str)

    def __init__(self, client: SamadClient, username: str, password: str, self_id: str):
        super().__init__()
        self.client = client
        self.username = username
        self.password = password
        self.self_id = self_id

    def run(self):
        self.client.on_log = lambda msg: self.log_sig.emit(msg)
        self.client.on_meta_updated = lambda selfs, credit: self.meta_sig.emit(selfs, credit)
        try:
            res = self.client.check_and_reserve_next_week(
                self.username, self.password, self.self_id
            )
            self.result_sig.emit(res)
        except Exception as e:
            self.error_sig.emit(f"Error: {e}")


class LoginDialog(QDialog):
    def __init__(self, parent=None, username: str = "", password: str = "", cancelable: bool = True):
        super().__init__(parent)
        self.setWindowTitle("SAMADYAR ACCOUNT")
        self.setFixedWidth(360)
        self.setStyleSheet(
            """
            QDialog { background-color: #FFFFFF; }
            QLabel { color: #111111; font-size: 12px; }
            QLineEdit {
                border: 1px solid #D4D4D8; border-radius: 10px;
                padding: 8px 10px; background: #FAFAFA; color: #111111; font-size: 13px;
            }
            QLineEdit:focus { border: 1.5px solid #111111; background: #FFFFFF; }
            QPushButton#btnSave {
                background-color: #111111; color: #FFFFFF; border-radius: 16px;
                padding: 8px 20px; font-weight: bold; font-size: 12px;
            }
            QPushButton#btnCancel {
                background-color: #FFFFFF; color: #111111; border: 1px solid #D4D4D8;
                border-radius: 16px; padding: 8px 18px; font-weight: bold; font-size: 12px;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 20, 20, 20)

        note = QLabel("Credentials are stored locally on your PC and sent directly to stu.iust.ac.ir.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #71717A; font-size: 11px;")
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
        self.chk_show.setStyleSheet("color: #52525B; font-size: 11px;")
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
        self.setMinimumSize(460, 720)
        self.resize(480, 760)

        self.cfg = load_config()
        self.client = SamadClient()
        self.worker: ReserveWorker | None = None
        self.is_auto_running = False
        self.current_selfs: list[tuple[str, str]] = [
            tuple(x) for x in self.cfg.get("selfs", DEFAULT_SELFS)
        ]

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
            QMainWindow { background-color: #F4F4F5; }
            QFrame#Card {
                background-color: #FFFFFF;
                border: 1px solid #E4E4E7;
                border-radius: 20px;
            }
            QFrame#DarkCard {
                background-color: #111111;
                border-radius: 20px;
            }
            QComboBox {
                background-color: #FAFAFA;
                border: 1px solid #D4D4D8;
                border-radius: 12px;
                padding: 8px 12px;
                color: #111111;
                font-size: 12.5px;
            }
            QComboBox::drop-down { border: none; width: 26px; }
            QPushButton#PillBlack {
                background-color: #111111; color: #FFFFFF;
                border-radius: 18px; padding: 8px 18px;
                font-weight: bold; font-size: 11px; letter-spacing: 0.5px;
            }
            QPushButton#PillBlack:hover { background-color: #27272A; }
            QPushButton#PillOutline {
                background-color: #FFFFFF; color: #111111;
                border: 1px solid #D4D4D8; border-radius: 15px;
                padding: 5px 14px; font-weight: bold; font-size: 10.5px;
            }
            QPushButton#PillOutline:hover { background-color: #F4F4F5; }
            QCheckBox#ToggleSwitch::indicator {
                width: 46px; height: 26px; border-radius: 13px;
            }
            QCheckBox#ToggleSwitch::indicator:unchecked {
                background-color: #D4D4D8; border: 2px solid #D4D4D8;
            }
            QCheckBox#ToggleSwitch::indicator:checked {
                background-color: #111111; border: 2px solid #111111;
            }
            """
        )

        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(16, 14, 16, 16)
        main_layout.setSpacing(12)

        # ---- Top Header ----
        header_box = QVBoxLayout()
        header_box.setSpacing(4)

        row1 = QHBoxLayout()
        title_lbl = QLabel("SAMADYAR —")
        title_lbl.setStyleSheet("color: #111111; font-size: 20px; font-weight: bold; letter-spacing: 1px;")
        row1.addWidget(title_lbl)
        row1.addStretch()

        # Wallet Pill in Top-Right Corner
        wallet_pill = QFrame()
        wallet_pill.setStyleSheet(
            "background-color: #FFFFFF; border: 1px solid #D4D4D8; border-radius: 16px;"
        )
        w_layout = QHBoxLayout(wallet_pill)
        w_layout.setContentsMargins(10, 5, 12, 5)
        w_layout.setSpacing(6)
        w_icon = QLabel()
        w_icon.setPixmap(create_wallet_pixmap())
        w_icon.setStyleSheet("border: none;")
        self.tv_wallet = QLabel("— IRR")
        self.tv_wallet.setStyleSheet("color: #111111; font-size: 12px; font-weight: bold; border: none;")
        w_layout.addWidget(w_icon)
        w_layout.addWidget(self.tv_wallet)
        row1.addWidget(wallet_pill)
        header_box.addLayout(row1)

        row2 = QHBoxLayout()
        self.tv_account_info = QLabel("ID: NOT SET")
        self.tv_account_info.setStyleSheet("color: #71717A; font-size: 12px; font-weight: bold;")
        row2.addWidget(self.tv_account_info)
        row2.addStretch()
        btn_account = QPushButton("ACCOUNT")
        btn_account.setObjectName("PillOutline")
        btn_account.clicked.connect(lambda: self.open_account_dialog(cancelable=True))
        row2.addWidget(btn_account)
        header_box.addLayout(row2)
        main_layout.addLayout(header_box)

        # ---- Card 01: Monitor Control & Self Dropdown ----
        card1 = QFrame()
        card1.setObjectName("Card")
        c1_layout = QVBoxLayout(card1)
        c1_layout.setContentsMargins(16, 16, 16, 16)
        c1_layout.setSpacing(10)

        top_c1 = QHBoxLayout()
        st_col = QVBoxLayout()
        st_col.setSpacing(2)
        sub_lbl = QLabel("AUTO MONITOR —")
        sub_lbl.setStyleSheet("color: #71717A; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;")
        self.tv_state = QLabel("STANDBY")
        self.tv_state.setStyleSheet("color: #111111; font-size: 20px; font-weight: bold;")
        st_col.addWidget(sub_lbl)
        st_col.addWidget(self.tv_state)
        top_c1.addLayout(st_col)
        top_c1.addStretch()

        self.toggle_auto = QCheckBox()
        self.toggle_auto.setObjectName("ToggleSwitch")
        self.toggle_auto.setCursor(Qt.PointingHandCursor)
        self.toggle_auto.clicked.connect(self.on_toggle_auto)
        top_c1.addWidget(self.toggle_auto)
        c1_layout.addLayout(top_c1)

        self_lbl = QLabel("DINING HALL (SELF)")
        self_lbl.setStyleSheet("color: #71717A; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;")
        c1_layout.addWidget(self_lbl)

        self.cmb_self = QComboBox()
        self.cmb_self.currentIndexChanged.connect(self.on_self_changed)
        c1_layout.addWidget(self.cmb_self)

        bot_c1 = QHBoxLayout()
        self.tv_next_check = QLabel("Every 5m in background")
        self.tv_next_check.setStyleSheet("color: #71717A; font-size: 12px;")
        bot_c1.addWidget(self.tv_next_check)
        bot_c1.addStretch()
        self.btn_check_now = QPushButton("CHECK NOW")
        self.btn_check_now.setObjectName("PillBlack")
        self.btn_check_now.setCursor(Qt.PointingHandCursor)
        self.btn_check_now.clicked.connect(self.run_check_cycle)
        bot_c1.addWidget(self.btn_check_now)
        c1_layout.addLayout(bot_c1)
        main_layout.addWidget(card1)

        # ---- Card 02: Next Week Lunch Schedule ----
        card2 = QFrame()
        card2.setObjectName("Card")
        c2_layout = QVBoxLayout(card2)
        c2_layout.setContentsMargins(16, 16, 16, 16)
        c2_layout.setSpacing(8)

        lbl_sched = QLabel("NEXT WEEK LUNCH —")
        lbl_sched.setStyleSheet("color: #71717A; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;")
        c2_layout.addWidget(lbl_sched)

        self.tv_banner = QLabel("Click CHECK NOW or toggle Auto Monitor.")
        self.tv_banner.setWordWrap(True)
        self.tv_banner.setStyleSheet(
            "background-color: #F4F4F5; color: #3F3F46; border-radius: 8px; padding: 8px 10px; font-size: 12px;"
        )
        c2_layout.addWidget(self.tv_banner)

        self.days_container = QVBoxLayout()
        self.days_container.setSpacing(6)
        empty_lbl = QLabel("No schedule loaded yet.")
        empty_lbl.setStyleSheet("color: #71717A; font-size: 12px;")
        self.days_container.addWidget(empty_lbl)
        c2_layout.addLayout(self.days_container)
        main_layout.addWidget(card2)

        # ---- Card 03: Dark Minimal Logs Card ----
        card3 = QFrame()
        card3.setObjectName("DarkCard")
        c3_layout = QVBoxLayout(card3)
        c3_layout.setContentsMargins(14, 14, 14, 14)
        c3_layout.setSpacing(6)

        log_hdr = QHBoxLayout()
        lbl_logs = QLabel("LIVE LOGS —")
        lbl_logs.setStyleSheet("color: #A1A1AA; font-size: 10.5px; font-weight: bold; letter-spacing: 1px;")
        log_hdr.addWidget(lbl_logs)
        log_hdr.addStretch()
        btn_clear = QPushButton("CLEAR")
        btn_clear.setStyleSheet(
            "background: transparent; color: #FFFFFF; font-weight: bold; font-size: 10.5px; border: none;"
        )
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.clicked.connect(lambda: self.te_logs.setPlainText("Logs cleared."))
        log_hdr.addWidget(btn_clear)
        c3_layout.addLayout(log_hdr)

        self.te_logs = QTextEdit()
        self.te_logs.setReadOnly(True)
        self.te_logs.setFont(QFont("Consolas", 9))
        self.te_logs.setStyleSheet(
            "background-color: #111111; color: #E4E4E7; border: none;"
        )
        self.te_logs.setPlainText(f"[{datetime.now().strftime('%H:%M:%S')}] SamadYar ready.")
        c3_layout.addWidget(self.te_logs)
        main_layout.addWidget(card3, stretch=1)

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
            self.append_log(f"Dining hall changed to ID {sid}")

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

        self.worker = ReserveWorker(
            self.client,
            self.cfg["username"],
            self.cfg["password"],
            self_id,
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

        self.tv_banner.setText(f"{res.overall_status}\n{res.server_message}")
        if res.banner_status == "success":
            self.tv_banner.setStyleSheet(
                "background-color: #ECFDF5; color: #065F46; border-radius: 8px; padding: 8px 10px; font-size: 12px;"
            )
        elif res.banner_status == "error":
            self.tv_banner.setStyleSheet(
                "background-color: #FEF2F2; color: #991B1B; border-radius: 8px; padding: 8px 10px; font-size: 12px;"
            )
        else:
            self.tv_banner.setStyleSheet(
                "background-color: #F4F4F5; color: #3F3F46; border-radius: 8px; padding: 8px 10px; font-size: 12px;"
            )

        self._render_days(res.days)

        # Windows notification on first successful reservation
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
            "background-color: #FEF2F2; color: #991B1B; border-radius: 8px; padding: 8px 10px; font-size: 12px;"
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
            lbl.setStyleSheet("color: #71717A; font-size: 12px;")
            self.days_container.addWidget(lbl)
            return

        for d in days:
            row_frame = QFrame()
            row_frame.setStyleSheet("background-color: #FAFAFA; border-radius: 10px;")
            row_l = QHBoxLayout(row_frame)
            row_l.setContentsMargins(12, 8, 12, 8)

            left = QLabel(f"{d.day_name.upper()}  {d.jalali_date}")
            left.setStyleSheet("color: #111111; font-size: 12px; font-weight: bold;")
            row_l.addWidget(left)
            row_l.addStretch()

            if d.status == "OK":
                b_txt, bg, fg = "RESERVED", "#111111", "#FFFFFF"
            elif d.status == "FAILED":
                b_txt, bg, fg = "FULL / FAILED", "#FEE2E2", "#991B1B"
            elif d.status == "OPEN":
                b_txt, bg, fg = "OPEN", "#E4E4E7", "#111111"
            else:
                b_txt, bg, fg = "EMPTY", "#F4F4F5", "#71717A"

            badge = QLabel(b_txt)
            badge.setStyleSheet(
                f"background-color: {bg}; color: {fg}; border-radius: 6px; "
                "padding: 3px 10px; font-size: 10px; font-weight: bold;"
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
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
