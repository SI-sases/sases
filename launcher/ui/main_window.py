"""SASES 启动器主窗口（UI 优化满血版 - 顶栏与设置重构）。"""
import os, sys, time
import urllib.request
import urllib.error
import webbrowser
import socket
import subprocess
import ssl
import json
import io
import zipfile
import re
import shutil
import datetime
import winreg
import launcher_config
from i18n import detect_language, translate, translate_prefix

CURRENT_LAUNCHER_VERSION = "1.0.0"

from PyQt6.QtCore import QProcess, QProcessEnvironment, QTimer, Qt, QSize
from PyQt6.QtGui import QAction, QIcon, QFont, QPalette, QColor
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QPushButton, QPlainTextEdit,
    QVBoxLayout, QHBoxLayout, QMessageBox, QLabel,
    QSystemTrayIcon, QMenu, QStyle, QListWidget, QStackedWidget,
    QFrame, QLineEdit, QFileDialog, QCheckBox, QScrollArea, QDialog,
    QTabWidget, QTableWidget, QTableWidgetItem, QApplication
)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HIDDEN_NODE_PORTS = []

def _decode_child_line(raw):
    for enc in ('utf-8', 'gbk', 'cp936', 'latin-1'):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode('utf-8', 'replace')


class MainWindow(QMainWindow):
    def __init__(self, preloaded: bool = False):
        self._preloaded = bool(preloaded)
        self._preload_checks = 0
        self.cfg = launcher_config.ensure_default_config()
        self.language = detect_language(self.cfg)
        self.enable_cdk = os.environ.get("SASES_ENABLE_CDK", "0").lower() in ("1", "true", "yes")
        self.port = int(self.cfg.get("port", 8001))
        self.work_dir = launcher_config.resolve_path(self.cfg.get("work_dir", ""))
        self.script_path = launcher_config.resolve_path(self.cfg.get("script_path", ""))
        self.python_path = launcher_config.resolve_path(self.cfg.get("python_path", ""))
        super().__init__()
        self.proc = None
        self._chosen_port = self.port
        self._allow_close = False
        self._browser_opened = False
        self._ready_timer = None
        self._startup_logged = False
        self._start_success_logged = False
        self._session_user_id = 1
        self._session_token = ""
        
        self.setWindowTitle('SASES 启动器')
        self.resize(950, 650)
        
        # 设置图标
        if getattr(sys, 'frozen', False):
            _base_dir = sys._MEIPASS
        else:
            _base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        _ico = os.path.join(_base_dir, 'launcher', 'icon.ico')
        if not os.path.exists(_ico):
            _ico = os.path.join(_base_dir, 'icon.ico')
        if os.path.exists(_ico):
            self.setWindowIcon(QIcon(_ico))
            
        self._init_ui()
        self._setup_tray()
        self._apply_language()
        # Tail sases.log when reusing an already-running service; its stdout
        # is not attached to this launcher process.
        self._backend_log_pos = 0
        self._backend_log_timer = QTimer(self)
        self._backend_log_timer.setInterval(1500)
        self._backend_log_timer.timeout.connect(self._tail_backend_log)
        self._backend_log_timer.start()
        
        QTimer.singleShot(500, self._check_existing)

    def _logo_pixmap(self, size: int):
        if getattr(sys, 'frozen', False):
            base = sys._MEIPASS
        else:
            base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        path = os.path.join(base, 'launcher', 'icon.ico')
        if not os.path.exists(path):
            path = os.path.join(base, 'icon.ico')
        if not os.path.exists(path):
            return None
        return QIcon(path).pixmap(size, size)

    def _init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ========== 左侧导航（精简为两项） ==========
        sidebar_container = QWidget()
        sidebar_container.setFixedWidth(180)
        sidebar_container.setStyleSheet("background-color: #2b2b2b;")
        sidebar_layout = QVBoxLayout(sidebar_container)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        self.sidebar = QListWidget()
        self.sidebar.setStyleSheet("""
            QListWidget { border: none; outline: none; font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; font-size: 14px; }
            QListWidget::item { height: 50px; padding-left: 20px; border-bottom: 1px solid #3c3c3c; }
            QListWidget::item:selected { background-color: #3c3f41; color: #ffffff; border-left: 4px solid #4a90e2; }
            QListWidget::item:hover:!selected { background-color: #333333; }
        """)
        _pal = self.sidebar.palette()
        _pal.setColor(QPalette.ColorRole.Base, QColor("#2b2b2b"))
        _pal.setColor(QPalette.ColorRole.Window, QColor("#2b2b2b"))
        _pal.setColor(QPalette.ColorRole.Text, QColor("#aaaaaa"))
        self.sidebar.setPalette(_pal)
        self.sidebar.setAutoFillBackground(True)
        items = ["📜 运行日志", "🧠 模型管理", "👤 节点账号", "🔑 卡密激活", "⚙️ 设置"]
        self.sidebar.addItems(items)
        self.sidebar.currentRowChanged.connect(self._on_sidebar_changed)
        sidebar_layout.addWidget(self.sidebar)
        
        self.btn_node_editor = QPushButton()
        self.btn_node_editor.setToolTip("节点编辑器")
        self.btn_node_editor.setFixedHeight(50)
        self.btn_node_editor.setStyleSheet(
            "QPushButton { background: #2b2b2b; color: #aaaaaa; border: none; "
            "border-bottom: 1px solid #3c3c3c; text-align: left; } "
            "QPushButton:hover { background: #333333; }"
        )
        _row = QHBoxLayout(self.btn_node_editor)
        _row.setContentsMargins(20, 0, 16, 0)
        _row.setSpacing(8)
        _lbl = QLabel("节点编辑器")
        _lbl.setStyleSheet('color: #aaaaaa; font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; font-size: 14px; font-weight: 600;')
        _lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        _row.addSpacing(22)
        _row.addWidget(_lbl)
        _row.addStretch(1)
        _bottom_pix = self._logo_pixmap(36)
        if _bottom_pix is not None:
            _icon = QLabel()
            _icon.setPixmap(_bottom_pix)
            _icon.setFixedSize(36, 36)
            _icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            _row.addWidget(_icon)
        self.btn_node_editor.clicked.connect(self._open_node_editor)
        sidebar_layout.addWidget(self.btn_node_editor)

        ver_label = QLabel(f"v{CURRENT_LAUNCHER_VERSION}")
        ver_label.setStyleSheet("color: #666; padding: 15px; font-size: 12px;")
        ver_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sidebar_layout.addWidget(ver_label)
        
        # ========== 右侧主区域 ==========
        right_panel = QWidget()
        right_panel.setStyleSheet("background-color: #1e1e1e;")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        # 🌟 顶部状态栏与快捷按钮
        top_bar = QFrame()
        top_bar.setFixedHeight(60)
        top_bar.setStyleSheet("background-color: #1e1e1e; border-bottom: 1px solid #333;")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(20, 0, 20, 0)
        
        self.status_label = QLabel('未运行')
        self.status_label.setStyleSheet("color: #ff5c5c; font-weight: bold; font-size: 14px;")
        top_layout.addWidget(self.status_label)
        top_layout.addSpacing(20)

        # 快捷操作按钮
        self.btn_quick_start = QPushButton('启动服务')
        self.btn_quick_start.setStyleSheet("background-color: #4a90e2; color: white; padding: 5px 15px; border-radius: 4px; font-weight: bold;")
        self.btn_quick_start.clicked.connect(self.start)
        
        self.btn_quick_web = QPushButton('打开网页')
        self.btn_quick_web.setStyleSheet("background-color: #34c759; color: white; padding: 5px 15px; border-radius: 4px; font-weight: bold;")
        self.btn_quick_web.clicked.connect(self._open_browser_manual)
        self.btn_quick_web.setEnabled(False)

        self.btn_quick_wisdom = QPushButton('打开智维空间')
        self.btn_quick_wisdom.setStyleSheet("background-color: #5856d6; color: white; padding: 5px 15px; border-radius: 4px; font-weight: bold;")
        self.btn_quick_wisdom.clicked.connect(self._open_wisdom_manual)
        self.btn_quick_wisdom.setEnabled(False)

        top_layout.addWidget(self.btn_quick_start)
        top_layout.addWidget(self.btn_quick_web)
        top_layout.addWidget(self.btn_quick_wisdom)

        top_layout.addStretch(1)
        
        self.version_label = QLabel('版本：未加载')
        self.version_label.setStyleSheet("color: #aaaaaa; font-size: 12px;")
        self.btn_version = QPushButton('刷新版本')
        self.btn_version.clicked.connect(self._load_version_info)
        self.btn_version.setStyleSheet("background: transparent; color: #4a90e2; border: none; text-decoration: underline; cursor: pointer;")
        
        top_layout.addWidget(self.version_label)
        top_layout.addWidget(self.btn_version)
        
        # ========== 页面堆叠区 ==========
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.setStyleSheet("background-color: #1e1e1e;")

        # 页面 0：简洁运行日志
        page_log = QWidget()
        log_layout = QVBoxLayout(page_log)
        log_layout.setContentsMargins(10, 10, 10, 10)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(50000)
        self.log.setStyleSheet("background-color: #1e1e1e; color: #00ff00; border: none; font-family: Consolas, monospace; padding: 10px;")
        log_layout.addWidget(self.log)

        # 页面：模型管理
        page_model = QWidget()
        page_model.setStyleSheet("background-color: #1e1e1e;")
        model_layout = QVBoxLayout(page_model)
        model_layout.setContentsMargins(40, 30, 40, 30)
        model_layout.setSpacing(14)
        model_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        model_title = QLabel("模型管理")
        model_title.setStyleSheet("color: #fff; font-size: 18px; font-weight: bold;")
        model_layout.addWidget(model_title)

        # 页面：账号与身份（与模型/设置分开）
        page_account = QWidget()
        page_account.setStyleSheet("background-color: #1e1e1e;")
        account_layout = QVBoxLayout(page_account)
        account_layout.setContentsMargins(40, 30, 40, 30)
        account_layout.setSpacing(12)
        account_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        account_title = QLabel("账号与节点身份")
        account_title.setFixedHeight(30)
        account_title.setStyleSheet("color: #fff; font-size: 18px; font-weight: bold;")
        account_layout.addWidget(account_title)

        # 页面 1：统一设置页
        page_settings = QWidget()
        page_settings.setStyleSheet("background-color: #1e1e1e;")
        settings_scroll = QScrollArea()
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setStyleSheet("QScrollArea { border: none; background-color: #1e1e1e; }")
        
        settings_content = QWidget()
        settings_content.setStyleSheet("background-color: #1e1e1e;")
        settings_layout = QVBoxLayout(settings_content)
        settings_layout.setContentsMargins(40, 30, 40, 30)
        settings_layout.setSpacing(20)
        settings_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # -- 区块 1：模型配置 --
        cfg_title = QLabel("模型服务配置")
        cfg_title.setStyleSheet("color: #fff; font-size: 18px; font-weight: bold;")
        self.cfg_key_input = QLineEdit()
        self.cfg_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.cfg_key_input.setPlaceholderText("API Key（已保存；留空保持不变）")
        self.cfg_key_input.setStyleSheet("background-color: #2b2b2b; color: white; padding: 10px; border-radius: 4px;")
        self.cfg_url_input = QLineEdit()
        self.cfg_url_input.setPlaceholderText("接口地址 (如 https://api.deepseek.com/v1)")
        self.cfg_url_input.setStyleSheet("background-color: #2b2b2b; color: white; padding: 10px; border-radius: 4px;")
        self.cfg_model_input = QLineEdit()
        self.cfg_model_input.setPlaceholderText("模型名称 (如 deepseek-chat)")
        self.cfg_model_input.setStyleSheet("background-color: #2b2b2b; color: white; padding: 10px; border-radius: 4px;")
        self.cfg_server_input = QLineEdit()
        self.cfg_server_input.setPlaceholderText("服务器地址 (如 http://47.96.87.147:8001)")
        self.cfg_server_input.setStyleSheet("background-color: #2b2b2b; color: white; padding: 10px; border-radius: 4px;")
        self.cfg_server_input.setFixedHeight(40)
        self.cfg_node_input = QLineEdit()
        self.cfg_node_input.setPlaceholderText("节点名称 (留空则使用本机名)")
        self.cfg_node_input.setStyleSheet("background-color: #2b2b2b; color: white; padding: 10px; border-radius: 4px;")
        self.cfg_node_input.setFixedHeight(40)
        self.cfg_account_input = QLineEdit()
        self.cfg_account_input.setPlaceholderText("账号 (首次使用会自动注册)")
        self.cfg_account_input.setStyleSheet("background-color: #2b2b2b; color: white; padding: 10px; border-radius: 4px;")
        self.cfg_account_input.setFixedHeight(40)
        self.cfg_password_input = QLineEdit()
        self.cfg_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.cfg_password_input.setPlaceholderText("密码")
        self.cfg_password_input.setStyleSheet("background-color: #2b2b2b; color: white; padding: 10px; border-radius: 4px;")
        self.cfg_password_input.setFixedHeight(40)
        
        cc_p = os.path.join(self.work_dir, "client_config.json")
        if os.path.exists(cc_p):
            try:
                _cc = json.loads(open(cc_p, encoding="utf-8").read())
                self.cfg_server_input.setText(str(_cc.get("base_url") or ""))
                self.cfg_node_input.setText(str(_cc.get("node_id") or ""))
            except Exception:
                pass
        env_p = os.path.join(self.work_dir, ".env")
        if os.path.exists(env_p):
            with open(env_p, "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("DEEPSEEK_API_KEY="): self.cfg_key_input.setText(line.strip().split("=")[1])
                    elif line.startswith("DEEPSEEK_BASE_URL="): self.cfg_url_input.setText(line.strip().split("=")[1])
                    elif line.startswith("MODEL_NAME="): self.cfg_model_input.setText(line.strip().split("=")[1])

        btn_bind_identity = QPushButton("登录并生成节点身份")
        btn_bind_identity.setStyleSheet("background-color: #34c759; color: white; padding: 8px 16px; border-radius: 4px; font-weight: bold;")
        btn_bind_identity.clicked.connect(self._bind_identity)
        account_layout.addWidget(self.cfg_server_input)
        account_layout.addWidget(self.cfg_node_input)
        account_layout.addWidget(self.cfg_account_input)
        account_layout.addWidget(self.cfg_password_input)
        account_layout.addWidget(btn_bind_identity)
        account_layout.addStretch(1)
        btn_save_cfg = QPushButton("保存配置")
        btn_save_cfg.setStyleSheet("background-color: #4a90e2; color: white; padding: 8px 16px; border-radius: 4px; font-weight: bold;")
        btn_save_cfg.clicked.connect(self._save_config)

        model_layout.addWidget(cfg_title)
        model_layout.addWidget(self.cfg_key_input)
        model_layout.addWidget(self.cfg_url_input)
        model_layout.addWidget(self.cfg_model_input)
        model_layout.addWidget(btn_save_cfg)

        # -- 区块 2：系统行为 --
        sys_title = QLabel("系统行为")
        sys_title.setStyleSheet("color: #fff; font-size: 18px; font-weight: bold; margin-top: 20px;")
        self.chk_autostart = QPushButton()
        self.chk_autostart.setCheckable(True)
        self.chk_autostart.setFixedHeight(36)
        self.chk_autostart.setChecked(self._get_autostart_status())
        self.chk_autostart.toggled.connect(self._toggle_autostart)
        self._render_autostart(self.chk_autostart.isChecked())

        # -- 区块 3：维护工具 --
        tool_title = QLabel("维护与诊断")
        tool_title.setStyleSheet("color: #fff; font-size: 18px; font-weight: bold; margin-top: 20px;")
        
        btn_do_update = QPushButton("检查并安装更新")
        btn_do_update.setStyleSheet("background-color: #4a90e2; color: white; padding: 8px 16px; border-radius: 4px; font-weight: bold;")
        btn_do_update.clicked.connect(self._check_update)
        
        btn_do_diag = QPushButton("生成诊断报告")
        btn_do_diag.setStyleSheet("background-color: #ff9500; color: white; padding: 8px 16px; border-radius: 4px; font-weight: bold;")
        btn_do_diag.clicked.connect(self._export_diag)

        # 组装设置页
        
        link_label = QLabel('<a href="https://platform.deepseek.com/api_keys" style="color: #4a90e2; text-decoration: none;">👉 点击这里去 DeepSeek 官网获取 API Key</a>')
        link_label.setOpenExternalLinks(True)
        model_layout.addWidget(link_label)

        settings_layout.addWidget(sys_title)
        settings_layout.addWidget(self.chk_autostart)

        self.chk_node_editor_cdk = QCheckBox("节点编辑器 CDK（暂未开放）")
        self.chk_node_editor_cdk.setChecked(False)
        self.chk_node_editor_cdk.setEnabled(False)
        self.chk_node_editor_cdk.setStyleSheet("color: #dddddd; padding: 6px 0;")
        self.chk_node_editor_cdk.setToolTip("未来通过 CDK 开启节点编辑器与积分闭环；当前不开放")
        settings_layout.addWidget(self.chk_node_editor_cdk)

        self.language_button = QPushButton("语言 / Language：中文")
        self.language_button.setStyleSheet("background-color: #3c3f41; color: white; padding: 7px 14px; border-radius: 4px;")
        self.language_button.clicked.connect(self._toggle_language)
        settings_layout.addWidget(self.language_button)

        settings_layout.addWidget(tool_title)
        tool_layout = QHBoxLayout()
        tool_layout.addWidget(btn_do_update)
        tool_layout.addWidget(btn_do_diag)
        tool_layout.addStretch(1)
        settings_layout.addLayout(tool_layout)

        settings_scroll.setWidget(settings_content)
        p_set_layout = QVBoxLayout(page_settings)
        p_set_layout.setContentsMargins(0, 0, 0, 0)
        p_set_layout.addWidget(settings_scroll)

        
        # ===== 卡密页面（第三页） =====
        self.page_license = QWidget()
        license_layout = QVBoxLayout(self.page_license)
        license_layout.setContentsMargins(30, 30, 30, 30)
        license_layout.setSpacing(15) # 增加元素间距，告别拥挤
        
        title_lic = QLabel("卡密激活")
        title_lic.setStyleSheet("font-size: 18px; font-weight: bold; color: #ffffff; margin-bottom: 10px;")
        license_layout.addWidget(title_lic)
        
        desc_lbl = QLabel("请输入您的 SASES 卡密（例如: SASES-VIP-8888）：")
        desc_lbl.setStyleSheet("color: #aaaaaa; font-size: 13px;")
        license_layout.addWidget(desc_lbl)
        
        self.license_input = QLineEdit()
        self.license_input.setPlaceholderText("在此输入卡密...")
        self.license_input.setStyleSheet("padding: 10px; border: 1px solid #555; border-radius: 4px; background: #3c3f41; color: white; font-size: 14px;")
        license_layout.addWidget(self.license_input)
        
        self.btn_activate = QPushButton("立即连接云端激活")
        self.btn_activate.setStyleSheet("padding: 10px; background: #4a90e2; color: white; border-radius: 4px; font-weight: bold; margin-top: 10px;")
        self.btn_activate.clicked.connect(self._do_activate)
        license_layout.addWidget(self.btn_activate)
        
        self.lbl_license_expire = QLabel("")
        license_layout.addWidget(self.lbl_license_expire)
        self._update_license_expire()

        self.lbl_license_status = QLabel("")
        self.lbl_license_status.setStyleSheet("color: #ff9500; font-size: 13px; margin-top: 10px;")
        license_layout.addWidget(self.lbl_license_status)
        
        license_layout.addStretch()
        # ==============================
        # 固定页面顺序：日志 / 模型 / 账号 / 卡密 / 设置
        self.stacked_widget.addWidget(page_log)
        self.stacked_widget.addWidget(page_model)
        self.stacked_widget.addWidget(page_account)
        self.stacked_widget.addWidget(self.page_license)
        self.stacked_widget.addWidget(page_settings)
        # ==============================
        
        # ========== 底部操作区（保留大圆按钮） ==========
        bottom_bar = QWidget()
        bottom_bar.setStyleSheet("background-color: #1e1e1e;")
        bottom_layout = QHBoxLayout(bottom_bar)
        bottom_layout.setContentsMargins(0, 10, 30, 30)
        bottom_layout.addStretch(1)
        
        self.btn_toggle = QPushButton("▶")
        self.btn_toggle.setFixedSize(60, 60)
        self.btn_toggle.clicked.connect(self._toggle_service)
        self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._set_running_ui(False)
        
        bottom_layout.addWidget(self.btn_toggle)
        
        right_layout.addWidget(top_bar)
        right_layout.addWidget(self.stacked_widget)
        right_layout.addWidget(bottom_bar)
        
        main_layout.addWidget(sidebar_container)
        main_layout.addWidget(right_panel)
        
        self.sidebar.setCurrentRow(0)

    # ====== 开机自启与操作逻辑 ======
    def _apply_language(self):
        try:
            from PyQt6.QtWidgets import QLabel, QPushButton, QCheckBox, QListWidget, QLineEdit
            from PyQt6.QtGui import QAction
            if self.language == "en":
                self.setWindowTitle("SASES Launcher")
            for w in self.findChildren(QLabel):
                w.setText(translate_prefix(w.text(), self.language))
            for w in self.findChildren(QPushButton):
                w.setText(translate_prefix(w.text(), self.language))
            for w in self.findChildren(QCheckBox):
                w.setText(translate_prefix(w.text(), self.language))
            for w in self.findChildren(QLineEdit):
                w.setPlaceholderText(translate(w.placeholderText(), self.language))
            for w in self.findChildren(QListWidget):
                for i in range(w.count()):
                    item = w.item(i)
                    item.setText(translate_prefix(item.text(), self.language))
            for a in self.findChildren(QAction):
                a.setText(translate_prefix(a.text(), self.language))
            if hasattr(self, "language_button"):
                self.language_button.setText("Language: English" if self.language == "en" else "语言 / Language：中文")
        except Exception:
            pass

    def _toggle_language(self):
        self.language = "zh" if self.language == "en" else "en"
        try:
            path = os.path.join(self.work_dir, "launcher_config.json")
            data = {}
            if os.path.exists(path):
                data = json.loads(open(path, encoding="utf-8").read())
            data["language"] = "en-US" if self.language == "en" else "zh-CN"
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        self._apply_language()

    def _get_autostart_status(self):
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ)
            try:
                winreg.QueryValueEx(key, "SASES_Launcher")
                return True
            except FileNotFoundError:
                return False
            finally:
                winreg.CloseKey(key)
        except Exception:
            return False

    def _render_autostart(self, enabled: bool):
        if enabled:
            self.chk_autostart.setText("开机自启：已开启")
            self.chk_autostart.setStyleSheet("background-color: #34c759; color: white; border: none; border-radius: 6px; padding: 0 14px; font-weight: bold;")
        else:
            self.chk_autostart.setText("开机自启：已关闭")
            self.chk_autostart.setStyleSheet("background-color: #3c3f41; color: #dddddd; border: none; border-radius: 6px; padding: 0 14px; font-weight: bold;")

    def _toggle_autostart(self, state):
        enable = bool(state)
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
            if enable:
                if getattr(sys, 'frozen', False):
                    exe_path = f'"{sys.executable}"'
                else:
                    exe_path = f'"{sys.executable}" "{os.path.join(ROOT, "launcher", "launcher.py")}"'
                winreg.SetValueEx(key, "SASES_Launcher", 0, winreg.REG_SZ, exe_path)
            else:
                try:
                    winreg.DeleteValue(key, "SASES_Launcher")
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except Exception as e:
            QMessageBox.warning(self, "错误", f"修改开机启动失败: {e}")
            self.chk_autostart.setChecked(not enable)
        self._render_autostart(enable)

    def _save_config(self):
        key = self.cfg_key_input.text().strip()
        url = self.cfg_url_input.text().strip()
        model = self.cfg_model_input.text().strip()
        env_p = os.path.join(self.work_dir, ".env")
        _env = {}
        try:
            if os.path.exists(env_p):
                for _line in open(env_p, "r", encoding="utf-8", errors="ignore"):
                    if "=" in _line and not _line.lstrip().startswith("#"):
                        _k, _v = _line.split("=", 1)
                        _env[_k.strip()] = _v.rstrip("\n")
        except Exception:
            _env = {}
        if key:
            _env["DEEPSEEK_API_KEY"] = key
        if url:
            _env["DEEPSEEK_BASE_URL"] = url
        if model:
            _env["MODEL_NAME"] = model
        with open(env_p, "w", encoding="utf-8") as f:
            for _k, _v in _env.items():
                f.write(f"{_k}={_v}\n")
        try:
            cc_p = os.path.join(self.work_dir, "client_config.json")
            _cc = {}
            if os.path.exists(cc_p):
                _cc = json.loads(open(cc_p, encoding="utf-8").read())
            _server = self.cfg_server_input.text().strip()
            _node = self.cfg_node_input.text().strip()
            if _server: _cc["base_url"] = _server.rstrip("/")
            if _node:
                _cc["node_id"] = _node
                _cc["role"] = "remote"
            if _cc:
                with open(cc_p, "w", encoding="utf-8") as f:
                    json.dump(_cc, f, ensure_ascii=False, indent=2)
        except Exception as _e:
            QMessageBox.warning(self, "配置警告", "client_config.json 写入失败: " + str(_e))
        QMessageBox.information(self, "成功", translate("配置已保存，重启服务生效。", self.language))

    def _ensure_account(self, server: str, username: str, password: str) -> None:
        import urllib.request, urllib.error, json as _json
        base = server.rstrip("/")
        def _post(path, payload):
            req = urllib.request.Request(
                base + path,
                data=_json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=15) as resp:
                return resp.status, _json.loads(resp.read().decode("utf-8") or "{}")
        try:
            _, data = _post("/auth/login", {"username": username, "password": password})
        except urllib.error.HTTPError as exc:
            if exc.code != 401:
                raise
            _post("/auth/register", {"username": username, "password": password})
            _, data = _post("/auth/login", {"username": username, "password": password})
        self._session_user_id = int(data.get("user_id") or 1)
        self._session_token = str(data.get("access_token") or "")
        return data

    def _bind_identity(self):
        import subprocess
        server = self.cfg_server_input.text().strip().rstrip("/")
        node = self.cfg_node_input.text().strip() or socket.gethostname()
        username = self.cfg_account_input.text().strip()
        password = self.cfg_password_input.text()
        if not server or not username or not password:
            QMessageBox.warning(self, "提示", "请填写服务器地址、账号、密码")
            return
        self._save_config()
        try:
            self._ensure_account(server, username, password)
        except Exception as exc:
            QMessageBox.warning(self, "登录失败", str(exc))
            return
        python_exe = os.path.join(self.work_dir, "python-embed", "python.exe")
        if not os.path.isfile(python_exe):
            python_exe = self.python_path
        script = os.path.join(self.work_dir, "scripts", "register_client_node.py")
        if not os.path.isfile(script):
            QMessageBox.warning(self, "失败", "缺少 scripts/register_client_node.py")
            return
        env = os.environ.copy()
        env["SASES_USERNAME"] = username
        env["SASES_PASSWORD"] = password
        env["SASES_BASE_URL"] = server
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            result = subprocess.run(
                [python_exe, script, "--node-id", node, "--base-url", server],
                cwd=self.work_dir, env=env, capture_output=True, text=True,
                timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception as exc:
            QMessageBox.warning(self, "生成失败", str(exc))
            return
        if result.returncode != 0:
            QMessageBox.warning(self, "生成失败", (result.stderr or result.stdout or "unknown")[-800:])
            return
        QMessageBox.information(self, "成功", "节点身份已生成，可以启动服务。")

    def _update_license_expire(self):
        import os, json
        lic_path = os.path.join(self.work_dir, "license.json")
        if os.path.exists(lic_path):
            try:
                with open(lic_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    exp = data.get("expire_at", "")
                    if exp:
                        self.lbl_license_expire.setText(f"当前授权有效期至：{exp[:10]}")
                        self.lbl_license_expire.setStyleSheet("color: #34c759; font-size: 13px;")
                        return
            except: pass
        
        cfg_path = os.path.join(self.work_dir, "launcher_config.json")
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    exp = cfg.get("license_expire_at")
                    if exp:
                        self.lbl_license_expire.setText(f"当前授权有效期至：{exp[:10]}")
                        self.lbl_license_expire.setStyleSheet("color: #34c759; font-size: 13px;")
                        return
            except: pass
        self.lbl_license_expire.setText("当前未激活或授权已失效")
        self.lbl_license_expire.setStyleSheet("color: #ff9500; font-size: 13px;")

    def _do_activate(self):
        key = self.license_input.text().strip()
        if not key:
            self.lbl_license_status.setText("❌ 卡密不能为空")
            self.lbl_license_status.setStyleSheet("color: #ff3b30; margin-top: 10px;")
            return
            
        self.lbl_license_status.setText("正在连接云端验证...")
        self.lbl_license_status.setStyleSheet("color: #4a90e2; margin-top: 10px;")
        self.btn_activate.setEnabled(False)
        
        import urllib.request, urllib.error, json
        import launcher_config
        
        fp = "unknown_fp"
        try:
            from hardware import get_hardware_fingerprint
            fp = get_hardware_fingerprint()
        except: pass
            
        base = ""
        try:
            cc_p = os.path.join(self.work_dir, "client_config.json")
            if os.path.exists(cc_p):
                base = str(json.loads(open(cc_p, encoding="utf-8").read()).get("base_url") or "")
        except Exception:
            base = ""
        base = (base or self.cfg_server_input.text().strip() or "http://127.0.0.1:8001").rstrip("/")
        api_url = base + "/auth/license/activate"
        payload = json.dumps({"key_code": key, "device_fingerprint": fp,
                              "user_id": int(self._session_user_id)}).encode('utf-8')
        req = urllib.request.Request(api_url, data=payload, headers={'Content-Type': 'application/json'})
        
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=10) as response:
                res_data = json.loads(response.read().decode('utf-8'))
                self.lbl_license_status.setText(translate("✅ 激活成功！", self.language))
                self.lbl_license_status.setStyleSheet("color: #34c759; margin-top: 10px;")
                
                cfg_path = os.path.join(self.work_dir, "launcher_config.json")
                self.cfg["license_expire_at"] = res_data.get("expire_at")
                with open(cfg_path, "w", encoding="utf-8") as f:
                    json.dump(self.cfg, f, ensure_ascii=False, indent=2)
                self.enable_cdk = True
                self._start_ops_agent()
                    
        except urllib.error.HTTPError as e:
            err_body = e.read().decode('utf-8')
            self.lbl_license_status.setText(f"❌ 失败({e.code}): {err_body}")
            self.lbl_license_status.setStyleSheet("color: #ff3b30; margin-top: 10px;")
        except Exception as e:
            self.lbl_license_status.setText(f"❌ 网络错误: {str(e)}")
            self.lbl_license_status.setStyleSheet("color: #ff3b30; margin-top: 10px;")
            
        self.btn_activate.setEnabled(True)

    def _copy_diagnostics(self):
        try:
            tail = self.log.toPlainText()[-20000:]
            text = ("SASES diagnostics\n"
                    + "time: " + datetime.datetime.now().isoformat() + "\n"
                    + "root: " + ROOT + "\n"
                    + "launcher: " + CURRENT_LAUNCHER_VERSION + "\n"
                    + "python: " + sys.version.replace("\n", " ") + "\n"
                    + "---- log tail ----\n" + tail)
            QApplication.clipboard().setText(text)
            self.log.appendPlainText("[diag] 诊断信息已复制到剪贴板")
        except Exception as e:
            self.log.appendPlainText("[diag] 复制失败: " + str(e))

    def _load_trace_table(self):
        if not hasattr(self, "trace_table"):
            return
        try:
            import sqlite3
            path = os.path.join(ROOT, "users.db")
            if not os.path.exists(path):
                return
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT run_id, event_type, tool, status, content, created_at FROM run_trace ORDER BY id DESC LIMIT 200"
            ).fetchall()
            conn.close()
            self.trace_table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                vals = [str(r["run_id"] or ""), str(r["event_type"] or ""), str(r["tool"] or ""),
                        str(r["status"] or ""), str(r["content"] or "")[:120]]
                for j, v in enumerate(vals):
                    self.trace_table.setItem(i, j, QTableWidgetItem(v))
            self.trace_table.resizeColumnsToContents()
        except Exception as e:
            self.log.appendPlainText("[trace] 加载失败: " + str(e))

    def _export_trace_jsonl(self):
        try:
            import sqlite3
            path = os.path.join(ROOT, "users.db")
            if not os.path.exists(path):
                return
            out, _ = QFileDialog.getSaveFileName(
                self, "导出执行轨迹", os.path.join(ROOT, "trace_export.jsonl"),
                "JSON Lines (*.jsonl)")
            if not out:
                return
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT run_id, conversation_id, level, event_type, tool, status, content, duration_ms, created_at "
                "FROM run_trace ORDER BY id ASC LIMIT 5000"
            ).fetchall()
            conn.close()
            with open(out, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(dict(r), ensure_ascii=False) + "\n")
            self.log.appendPlainText("[trace] 已导出 " + str(len(rows)) + " 条到 " + out)
        except Exception as e:
            self.log.appendPlainText("[trace] 导出失败: " + str(e))

    def _on_sidebar_changed(self, index):
        self.stacked_widget.setCurrentIndex(index)


    def _set_running_ui(self, is_running):
        if is_running:
            self.status_label.setText(f"运行中 :{self._chosen_port}")
            self.status_label.setStyleSheet("color: #34c759; font-weight: bold; font-size: 14px;")
            self.btn_toggle.setText("⏹")
            self.btn_toggle.setStyleSheet("QPushButton { background-color: #ff5c5c; color: white; border-radius: 30px; font-size: 24px; } QPushButton:hover { background-color: #d94b4b; }")
            self.btn_quick_start.setVisible(False)
            self.btn_quick_web.setEnabled(True)
            self.btn_quick_wisdom.setEnabled(True)
        else:
            self.status_label.setText("未运行")
            self.status_label.setStyleSheet("color: #ff5c5c; font-weight: bold; font-size: 14px;")
            self.btn_toggle.setText("▶")
            self.btn_toggle.setStyleSheet("QPushButton { background-color: #4a90e2; color: white; border-radius: 30px; font-size: 24px; padding-left: 5px; } QPushButton:hover { background-color: #357abd; }")
            self.btn_quick_start.setVisible(True)
            self.btn_quick_web.setEnabled(False)
            self.btn_quick_wisdom.setEnabled(False)

    def _open_browser_manual(self):
        url = f"http://127.0.0.1:{self._chosen_port}/static/index.html"
        webbrowser.open(url)

    def _open_wisdom_manual(self):
        url = f"http://127.0.0.1:{self._chosen_port}/static/index.html#wisdom"
        webbrowser.open(url)

    def _open_node_editor(self):
        url = f"http://127.0.0.1:{self._chosen_port}/static/node_editor.html"
        webbrowser.open(url)

    def _toggle_service(self):
        if self.proc is None:
            self.start()
        else:
            self.stop()

    def _kill_port_process(self, port):
        try:
            out = subprocess.check_output(["netstat", "-ano"], text=True, encoding='gbk', errors='ignore')
            for line in out.splitlines():
                if f":{port}" in line and "LISTENING" in line:
                    parts = line.strip().split()
                    if len(parts) >= 5:
                        pid = parts[-1]
                        self._log(f"[启动器] 发现残留进程 PID={pid} 占用端口 {port}，正在清理...")
                        subprocess.run(f"taskkill /F /T /PID {pid}", shell=True, capture_output=True)
            time.sleep(1)
        except Exception as e:
            self._log(f"[启动器] 清理端口异常: {e}")

    def _load_version_info(self):
        proxy_handler = urllib.request.ProxyHandler({})
        opener = urllib.request.build_opener(proxy_handler)
        url = f"http://127.0.0.1:{self._chosen_port}/version"
        try:
            req = urllib.request.Request(url)
            with opener.open(req, timeout=3) as r:
                data = json.loads(r.read().decode())
            txt = f"v{data.get('commit','?')} ({data.get('branch','?')})"
        except Exception:
            txt = "版本：未加载"
        self.version_label.setText(txt)

    def _export_diag(self):
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"diag_{ts}.zip"
        save_path, _ = QFileDialog.getSaveFileName(self, "保存诊断包", default_name, "Zip Files (*.zip)")
        if not save_path: return
        try:
            with zipfile.ZipFile(save_path, 'w', zipfile.ZIP_DEFLATED) as z:
                for log_name in ["sases.log", "run.log", "fatal_error.log"]:
                    log_path = os.path.join(self.work_dir, log_name)
                    if os.path.exists(log_path):
                        with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                            z.writestr(log_name, "".join(f.readlines()[-1000:]))
                env_path = os.path.join(self.work_dir, ".env")
                if os.path.exists(env_path):
                    with open(env_path, "r", encoding="utf-8", errors="ignore") as f:
                        z.writestr(".env.masked", re.sub(r'(sk-[a-zA-Z0-9]{5})[a-zA-Z0-9]+', r'\1***', f.read()))
                z.writestr("diag_info.txt", f"Time: {ts}\nPython: {sys.version}\nCWD: {os.getcwd()}\n")
            QMessageBox.information(self, "成功", f"诊断包已生成：\n{save_path}")
        except Exception as e:
            QMessageBox.warning(self, "失败", f"生成失败: {e}")

    def _check_update(self):
        try:
            from scripts.client_updater import fetch_manifest, local_version, is_newer
            manifest, _url = fetch_manifest()
            local = local_version(self.work_dir)
            if not is_newer(manifest, local):
                QMessageBox.information(self, "已是最新", f"当前版本：{local.get('version') or '未知'}")
                return
            reply = QMessageBox.question(
                self, "发现新版本",
                f"云端：{manifest.get('version')}\n本地：{local.get('version') or '未知'}\n\n是否立即更新？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.stop()
                QTimer.singleShot(1000, self.start)
        except Exception:
            QMessageBox.information(self, "提示", "无法连接更新服务器或已是最新。")

    def _check_existing(self):
        try:
            proxy = urllib.request.ProxyHandler({})
            opener = urllib.request.build_opener(proxy)
            with opener.open(f"http://127.0.0.1:{self._chosen_port}/version", timeout=2):
                self._log("[启动器] 检测到服务已在后台运行")
                self._set_running_ui(True)
                self._load_version_info()
                self._open_browser()
        except Exception:
            # A preloaded process may still be booting.  Wait briefly instead
            # of starting a duplicate QProcess; after the budget expires fall
            # back to the normal start path.
            if self._preloaded and self._preload_checks < 8:
                self._preload_checks += 1
                self._log("[启动器] 等待预加载服务启动...")
                QTimer.singleShot(4000, self._check_existing)
                return
            # No running service: start automatically; the UI button is only a
            # fallback for a later manual restart.
            try:
                self.status_label.setText("正在启动...")
                self.status_label.setStyleSheet("color: #f5a623; font-weight: bold; font-size: 14px;")
                self.btn_quick_start.setVisible(False)
                self._log("[启动器] 未检测到服务，自动启动")
                QTimer.singleShot(300, self.start)
            except Exception:
                pass

    def _ensure_autostart(self):
        """Do not auto-start SASES. Remove the legacy SASES Run value."""
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE,
            )
            try:
                winreg.DeleteValue(key, "SASES")
            except FileNotFoundError:
                pass
            winreg.CloseKey(key)
        except Exception:
            pass

    def _ensure_wireguard_async(self):
        if not self.enable_cdk:
            self._log("[启动器] CDK 已关闭，跳过 WireGuard")
            return
        import threading

        def work():
            try:
                from launcher.tunnel import ensure_tunnel
                self._log("[启动器] 正在准备 WireGuard 通道...")
                result = ensure_tunnel(self.work_dir)
                self._log(f"[启动器] 通道已就绪：{result.get('address') or result.get('config')}")
            except Exception as exc:
                self._log(f"[启动器] WireGuard 未安装：{exc}")

        threading.Thread(target=work, daemon=True).start()

    def start(self):
        if self.proc is not None: return
        self._set_running_ui(True)
        self.sidebar.setCurrentRow(0)
        self._ensure_autostart()
        if self.enable_cdk:
            self._ensure_wireguard_async()
        self._real_start_service()
        self._start_ops_agent()
        self._start_link_agent()
        self._log("[启动器] 正在通过服务器检查代码更新...")
        import threading
        threading.Thread(target=self._bg_download_update, daemon=True).start()

    def _remote_enabled(self):
        try:
            import json
            path = os.path.join(self.work_dir, "client_config.json")
            with open(path, encoding="utf-8-sig") as handle:
                return bool(json.load(handle).get("remote_enabled"))
        except Exception:
            return False

    def _ensure_node_identity(self):
        path = os.path.join(self.work_dir, "node_identity.json")
        if os.path.isfile(path):
            return True
        try:
            from launcher.node_identity_store import load_or_create
            from core.master_config import master_url
            identity = load_or_create(self.work_dir)
            identity["node_id"] = identity.get("node_id") or "B"
            identity["profile"] = identity.get("profile") or "remote-ops"
            with open(path, "w", encoding="utf-8") as handle:
                import json as _json
                _json.dump(identity, handle, ensure_ascii=False, indent=2)
            if master_url():
                try:
                    from launcher.node_identity_store import refresh_manifest
                    refresh_manifest(self.work_dir, master_url())
                except Exception:
                    pass
            return os.path.isfile(path)
        except Exception as exc:
            self._log("[启动器] node_identity 生成失败: " + str(exc))
            return False

    def _start_ops_agent(self):
        if not self.enable_cdk and not self._remote_enabled():
            self._log("[启动器] Remote Ops 未启用，跳过")
            return
        script = os.path.join(self.work_dir, "scripts", "client_ops_agent.py")
        if not os.path.isfile(script):
            self._log("[启动器] Remote Ops 未启动：缺少 client_ops_agent.py")
            return
        if not self._ensure_node_identity():
            self._log("[启动器] Remote Ops 未启动：node_identity.json 不可用")
            return
        candidates = [
            os.path.join(self.work_dir, "python-embed", "python.exe"),
            os.path.join(self.work_dir, "python-embed", "pythonw.exe"),
        ]
        python = next((path for path in candidates if os.path.isfile(path)), "python")
        try:
            env = os.environ.copy()
            try:
                from core.master_config import master_url
                _master = master_url()
                if _master:
                    env["SASES_BASE_URL"] = _master
                    env["SASES_MASTER_URL"] = _master
            except Exception:
                pass
            subprocess.Popen(
                [python, script],
                cwd=self.work_dir,
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            pass

    def _start_link_agent(self):
        if not self.enable_cdk:
            return
        script = os.path.join(self.work_dir, "scripts", "link_agent.py")
        if not os.path.isfile(script):
            return
        if not os.path.isfile(os.path.join(self.work_dir, "node_identity.json")):
            return
        candidates = [
            os.path.join(self.work_dir, "python-embed", "python.exe"),
            os.path.join(self.work_dir, "python-embed", "pythonw.exe"),
        ]
        python = next((path for path in candidates if os.path.isfile(path)), "python")
        try:
            env = os.environ.copy()
            env.setdefault("SASES_LINK_BASE", "http://10.10.0.1:8001")
            subprocess.Popen(
                [python, script],
                cwd=self.work_dir,
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            pass

    def _bg_download_update(self):
        try:
            import sys
            if self.work_dir not in sys.path:
                sys.path.insert(0, self.work_dir)
            from scripts.client_updater import check_and_apply
            result = check_and_apply(self.work_dir)
            if result.get("updated"):
                QTimer.singleShot(0, lambda: self._log(
                    f"[启动器] ✅ 客户端已热更新到 {result.get('version')}（下次启动生效）"))
            else:
                QTimer.singleShot(0, lambda: self._log(
                    f"[启动器] 客户端已是最新：{result.get('local') or '未知'}"))
        except Exception as e:
            QTimer.singleShot(0, lambda: self._log(f"[启动器] 更新检查跳过或失败: {e}"))

    def _wait_for_existing_service(self, attempts=0):
        if self._sases_service_ready(self._chosen_port):
            self._set_running_ui(True)
            self._load_version_info()
            self._open_browser()
            return
        if attempts >= 60:
            self._log("[启动器] 等待现有服务超时，请手动检查 :" + str(self._chosen_port))
            self._set_running_ui(False)
            return
        QTimer.singleShot(1000, lambda: self._wait_for_existing_service(attempts + 1))

    def _sases_service_ready(self, port):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/health", timeout=1.5) as resp:
                if resp.status != 200:
                    return False
                data = json.loads(resp.read().decode("utf-8") or "{}")
                return bool(data.get("ok"))
        except Exception:
            return False

    def _port_in_use(self, port):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                return s.connect_ex(("127.0.0.1", int(port))) == 0
        except Exception:
            return False

    def _real_start_service(self):
        if self._sases_service_ready(self._chosen_port):
            self._log(f"[启动器] 检测到已有 SASES 服务 :{self._chosen_port}，跳过重复启动")
            self._set_running_ui(True)
            self._open_browser()
            return
        if self._port_in_use(self._chosen_port):
            self._log(f"[启动器] 端口 {self._chosen_port} 已被占用，等待现有服务就绪")
            self._set_running_ui(True)
            self._wait_for_existing_service()
            return
        self._log("[启动器] 启动中，请稍后...")
        self._log(f"[启动器] 正在启动 SASES 服务 :{self._chosen_port}")
        self._startup_logged = True
        self._start_success_logged = False
        self._browser_opened = False
        self._ready_timer = None
        self._startup_logged = False
        self._start_success_logged = False

        env = QProcessEnvironment.systemEnvironment()
        env.insert("SASES_PORT", str(self._chosen_port))
        try:
            from core.master_config import master_url, hive_peers
            _master = master_url()
            if _master:
                env.insert("SASES_MASTER_URL", _master)
                env.insert("HIVE_MASTER", _master)
            _peers = ",".join(hive_peers())
            if _peers:
                env.insert("SASES_HIVE_PEERS", _peers)
        except Exception:
            pass

        self.proc = QProcess(self)
        self.proc.setProcessEnvironment(env)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._read_out)
        self.proc.finished.connect(self._on_finished)
        self.proc.setWorkingDirectory(self.work_dir)

        try:
            self._log(f"[启动器] python={self.python_path} script={self.script_path} cwd={self.work_dir}")
            self.proc.errorOccurred.connect(lambda e: self._log(f"[启动器] QProcess error={e} {self.proc.errorString()}"))
        except Exception:
            pass
        self.proc.start(self.python_path, [self.script_path])
        QTimer.singleShot(5000, self._load_version_info)
        self._ready_timer = QTimer(self)
        self._ready_timer.setInterval(1000)
        self._ready_timer.timeout.connect(self._poll_ready_and_open)
        self._ready_timer.start()

    def _start_hidden_nodes(self):
        # Subtraction: Hive is disabled; hidden nodes only caused port 8101/8102
        # collisions with the main SASES instance.
        if not HIDDEN_NODE_PORTS:
            return
        for i, port in enumerate(HIDDEN_NODE_PORTS, start=1):
            db_dir = os.path.join(os.getcwd(), f"hive-nodes/{port}")
            os.makedirs(db_dir, exist_ok=True)
            env = os.environ.copy()
            env["SASES_PORT"] = str(port)
            env["SASES_NODE_ID"] = f"node-hidden-{i}"
            env["HIVE_ROLE"] = "slave"
            env["HIVE_MASTER"] = "http://127.0.0.1:8001"
            env["SASES_DB_PATH"] = os.path.join(db_dir, "replica.db")
            python_exe = os.path.join(os.getcwd(), "python-embed", "python.exe")
            if not os.path.exists(python_exe): python_exe = sys.executable
            subprocess.Popen([python_exe, "scripts/run_forever.py"], env=env, creationflags=subprocess.CREATE_NO_WINDOW)

    def stop(self):
        self._log("[启动器] 正在停止 SASES 服务...")
        self._stopping = True
        if self.proc:
            pid = self.proc.processId()
            if pid:
                try: subprocess.run(f"taskkill /F /T /PID {pid}", shell=True, capture_output=True)
                except Exception: pass
            self.proc.terminate()
            if not self.proc.waitForFinished(1000): self.proc.kill()
        self._on_finished()
        self._stopping = False

    def _on_finished(self):
        if self._ready_timer is not None:
            self._ready_timer.stop()
            self._ready_timer = None
        self._startup_logged = False
        self._start_success_logged = False
        self.proc = None
        # run_forever may exit after spawning the real service.  Do not show
        # "stopped" or force a second click when :8001 is still healthy.
        if not getattr(self, "_stopping", False) and self._sases_service_ready(self._chosen_port):
            self._set_running_ui(True)
            self._load_version_info()
            self._open_browser()
            self._log("[启动器] 启动进程退出，但 SASES 服务仍在运行")
            return
        if not getattr(self, "_stopping", False) and self._port_in_use(self._chosen_port):
            self._set_running_ui(True)
            self._log("[启动器] 启动进程退出，端口已占用，等待服务就绪")
            self._wait_for_existing_service()
            return
        self._set_running_ui(False)
        self._log("[启动器] 服务已停止")

    @staticmethod
    def _hide_noise(line):
        # Keep errors visible; hide only successful request noise and boot
        # diagnostics. Full raw output remains in launcher.log.
        if any(x in line for x in ("401", "403", "404", "500", "502", "503", "Traceback", "ERROR", "错误", "失败")):
            return False
        noise = (
            "[wrapper]", "[timing]", "[seed]",
            "[LocalEmbedding]", "[DashScope]",
            "[outbox] idle", "[cleanup]", "[ws] user ",
            "INFO:     127.0.0.1", "INFO:     connection open",
        )
        return any(item in line for item in noise)

    def _read_out(self):
        if not self.proc: return
        raw = self.proc.readAllStandardOutput().data()
        text = _decode_child_line(raw)
        for line in text.splitlines():
            if any(w in line for w in ["fatal: not a git repository", "PyTorch was not found", "[hive-register] no peers"]): continue
            # Readiness must be handled before the log filter: the readiness
            # line may itself be hidden, but it still has to open the browser.
            _ready = ("Application startup complete" in line or
                      "[bootstrap] ready" in line or "服务已就绪" in line)
            if _ready and not self._browser_opened:
                self._set_running_ui(True)
                self._load_version_info()
                self._open_browser()
            if self._hide_noise(line): continue
            self._log(line)
            if (not self._start_success_logged) and ("扫描完成" in line or "除虫机制" in line or "Application startup complete" in line):
                self._start_success_logged = True
                self._log("[启动器] SASES 启动成功")
            if "Application startup complete" in line or "服务已就绪" in line:
                self._set_running_ui(True)
                self._load_version_info()
                self._open_browser()

    def _poll_ready_and_open(self):
        if self._browser_opened:
            if self._ready_timer is not None:
                self._ready_timer.stop()
            return
        try:
            # Wait for the real health endpoint, not just /version: opening the
            # browser during bootstrap makes the first page load feel frozen.
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self._chosen_port}/health", timeout=1.5) as resp:
                if resp.status == 200:
                    if self._ready_timer is not None:
                        self._ready_timer.stop()
                    QTimer.singleShot(800, self._open_browser)
        except Exception:
            try:
                import time as _time
                if not hasattr(self, "_wait_started_at"):
                    self._wait_started_at = _time.time()
                elapsed = int(_time.time() - self._wait_started_at)
                if elapsed > 0 and elapsed % 5 == 0 and elapsed != getattr(self, "_last_wait_log", -1):
                    self._last_wait_log = elapsed
                    self._log(f"[启动器] 等待服务就绪 {elapsed}s ...")
                    self.status_label.setText(f"正在启动... {elapsed}s")
            except Exception:
                pass
            return

    def _open_browser(self):
        if not self._browser_opened:
            self._browser_opened = True
            url = f"http://127.0.0.1:{self._chosen_port}/static/index.html"
            self._log(f"[启动器] 打开浏览器 {url}")
            webbrowser.open(url)

    def _tail_backend_log(self):
        if getattr(self, "proc", None) is not None:
            return
        try:
            import os as _os
            path = _os.path.join(self.work_dir, "sases.log")
            if not _os.path.exists(path):
                return
            size = _os.path.getsize(path)
            if self._backend_log_pos <= 0 or size < self._backend_log_pos:
                start = max(0, size - 65536)
            else:
                start = self._backend_log_pos
            if start >= size:
                return
            with open(path, "rb") as handle:
                handle.seek(start)
                raw = handle.read()
            self._backend_log_pos = size
            text = raw.decode("utf-8", errors="replace")
            for line in text.splitlines():
                if not line.strip():
                    continue
                if any(w in line for w in ("fatal: not a git repository", "PyTorch was not found", "[hive-register] no peers")):
                    continue
                if self._hide_noise(line):
                    continue
                self._log(line)
        except Exception:
            pass

    def _log(self, text):
        try:
            import os as _os
            with open(_os.path.join(self.work_dir, "launcher.log"), "a", encoding="utf-8") as _f:
                _f.write(str(text) + "\n")
        except Exception:
            pass
        self.log.appendPlainText(text)
        sb = self.log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _setup_tray(self):
        self.tray = QSystemTrayIcon(self)
        _base_dir = sys._MEIPASS if getattr(sys, 'frozen', False) else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        _ico = os.path.join(_base_dir, 'launcher', 'icon.ico')
        if not os.path.exists(_ico): _ico = os.path.join(_base_dir, 'icon.ico')
        if os.path.exists(_ico): self.tray.setIcon(QIcon(_ico))
        else: self.tray.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        
        self.tray.setToolTip('SASES 启动器')
        menu = QMenu()
        act_show = QAction('显示主界面', self); act_show.triggered.connect(self._show_window)
        act_start = QAction('启动服务', self); act_start.triggered.connect(self.start)
        act_stop = QAction('停止服务', self); act_stop.triggered.connect(self.stop)
        act_quit = QAction('退出', self); act_quit.triggered.connect(self._real_quit)
        menu.addAction(act_show); menu.addSeparator()
        menu.addAction(act_start); menu.addAction(act_stop); menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger: self._show_window()

    def _show_window(self):
        self.showNormal()
        self.activateWindow()

    def closeEvent(self, event):
        if not self._allow_close:
            event.ignore()
            self.hide()
        else: event.accept()

    def _real_quit(self):
        self._allow_close = True
        self.stop()
        self.close()
        QTimer.singleShot(200, lambda: os._exit(0))
