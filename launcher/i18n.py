"""Small bilingual layer for the PyQt launcher (Chinese -> English)."""
import locale

EN = {
    "SASES 启动器": "SASES Launcher",
    "📜 运行日志": "📜 Logs",
    "🧠 模型管理": "🧠 Models",
    "👤 节点账号": "👤 Account",
    "🔑 卡密激活": "🔑 License",
    "⚙️ 设置": "⚙️ Settings",
    "📜 运行日志": "📜 Logs",
    "运行日志": "Logs",
    "模型管理": "Models",
    "节点账号": "Account",
    "卡密激活": "License",
    "设置": "Settings",
    "未运行": "Stopped",
    "启动服务": "Start",
    "打开网页": "Open Web",
    "未加载": "not loaded",
    "版本：未加载": "Version: not loaded",
    "刷新版本": "Refresh",
    "模型服务配置": "Model Service",
    "服务器地址": "Server URL",
    "节点名称": "Node Name",
    "账号": "Account",
    "服务器地址（如 http://47.96.87.147:8001）": "Server URL (e.g. http://47.96.87.147:8001)",
    "节点名称（留空则使用本机名）": "Node name (blank = hostname)",
    "账号（首次使用会自动注册）": "Account (auto-register on first use)",
    "密码": "Password",
    "登录并生成节点身份": "Sign in and Provision",
    "接口地址（如 https://api.deepseek.com/v1）": "Base URL (e.g. https://api.deepseek.com/v1)",
    "模型名称（如 deepseek-chat）": "Model name (e.g. deepseek-chat)",
    "请输入 SASES 卡密（例如 SASES-VIP-8888）：": "Enter your SASES license key (e.g. SASES-VIP-8888):",
    "在此输入卡密...": "Enter license key...",

    "登录并生成节点身份": "Sign in and Provision",
    "保存配置": "Save",
    "系统行为": "System",
    "开机自启：已开启": "Start with Windows: On",
    "开机自启：已关闭": "Start with Windows: Off",
    "维护与诊断": "Maintenance",
    "检查并安装更新": "Check for Updates",
    "生成诊断报告": "Export Diagnostics",
    "语言 / Language：中文": "Language: 中文",
    "语言 / Language：English": "Language: English",
    "账号与节点身份": "Account & Node",
    "请输入 SASES 卡密": "Enter SASES license key",
    "立即连接云端激活": "Activate",
    "当前未激活或授权已失效": "Not activated or license expired",
    "请输入您的 SASES 卡密（例如: SASES-VIP-8888）：": "Enter your SASES license key (e.g. SASES-VIP-8888):",
    "配置已保存，重启服务生效。": "Configuration saved. Restart the service to apply.",
    "✅ 激活成功！": "✅ Activated!",
    "服务未开放": "Service unavailable",
    "激活成功": "Activated",
    "激活失败": "Activation failed",
    "成功": "Success",
    "失败": "Failed",
    "提示": "Notice",
    "错误": "Error",
    "配置警告": "Configuration warning",
    "登录失败": "Sign-in failed",
    "生成失败": "Provisioning failed",
    "请填写服务器地址、账号、密码": "Enter server, account and password",
}


def _is_zh() -> bool:
    try:
        return (locale.getdefaultlocale()[0] or "").lower().startswith("zh")
    except Exception:
        return False


def detect_language(config: dict | None = None) -> str:
    lang = str((config or {}).get("language") or "").strip().lower()
    if lang.startswith("en"):
        return "en"
    if lang.startswith("zh"):
        return "zh"
    return "zh" if _is_zh() else "en"


def translate(text: str, lang: str) -> str:
    if lang != "en":
        return text
    return EN.get(str(text or ""), str(text or ""))


def translate_prefix(text: str, lang: str) -> str:
    if lang != "en":
        return text
    value = str(text or "")
    if value.startswith("运行中"):
        return value.replace("运行中", "Running", 1)
    if value.startswith("版本："):
        return "Version: " + translate(value[len("版本："):], lang)
    return EN.get(value, value)
