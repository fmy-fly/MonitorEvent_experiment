import subprocess
import threading
import re
import time
import sys
import signal
from typing import Optional, Set


class AndroidUIAndIMEMonitor:
    def __init__(self, device: Optional[str] = None, adb_cmd: str = "adb"):
        self.device = device
        self.adb_cmd = adb_cmd

        self.current_package: Optional[str] = None
        self.current_activity: Optional[str] = None
        self.ime_open: bool = False

        self._stop = threading.Event()

        # === 忽略的包名 ===
        self.ignored_packages: Set[str] = {
            "com.android.systemui",
            "android",
            "com.google.android.inputmethod.latin",
            "com.sohu.inputmethod.sogou",
            "com.baidu.input",
            "com.iflytek.inputmethod",
        }

        # ===== 页面切换相关正则 =====
        self.re_displayed = re.compile(r"Displayed\s+(?P<cmp>[\w\.\-\$\/]+)")
        self.re_resumed = re.compile(r"ResumedActivity.*?(?P<cmp>[\w\.\-\$\/]+)")
        self.re_start = re.compile(r"START.*cmp=(?P<cmp>[\w\.\-\$\/]+)")

        # ===== 输入法相关正则 =====
        self.re_ime = re.compile(
            r"Relayout Window\{.*InputMethod.*\}: viewVisibility=(\d+)"
        )

    # =========================
    # adb 基础
    # =========================
    def _adb_base(self):
        base = [self.adb_cmd]
        if self.device:
            base += ["-s", self.device]
        return base

    # =========================
    # Activity 处理
    # =========================
    def _normalize_cmp(self, cmp: str) -> str:
        if "/" not in cmp:
            return cmp
        pkg, act = cmp.split("/", 1)
        if act.startswith("."):
            act = pkg + act
        return f"{pkg}/{act}"

    def _extract_pkg(self, cmp: str) -> str:
        return cmp.split("/", 1)[0] if "/" in cmp else cmp

    def _handle_page(self, cmp: str):
        cmp = self._normalize_cmp(cmp)
        pkg = self._extract_pkg(cmp)

        if pkg in self.ignored_packages:
            return

        if pkg != self.current_package:
            self.current_package = pkg
            self.current_activity = None
            print(f"\n📱 [App 启动] {pkg}")

        if cmp != self.current_activity:
            self.current_activity = cmp
            act = cmp.split("/")[-1]
            print(f"[{time.strftime('%H:%M:%S')}] 页面 -> {act}")

    # =========================
    # 输入法处理
    # =========================
    def _handle_ime(self, visibility: str):
        if visibility == "0" and not self.ime_open:
            self.ime_open = True
            print("⌨️  [输入法打开]")
        elif visibility == "8" and self.ime_open:
            self.ime_open = False
            print("⌨️  [输入法关闭]")

    # =========================
    # 主循环
    # =========================
    def start(self):
        subprocess.run(
            self._adb_base() + ["logcat", "-c"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        cmd = self._adb_base() + [
            "logcat", "-v", "time",
            "-b", "main", "-b", "system"
        ]

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            errors="ignore"
        )

        print("=" * 60)
        print("📊 Android UI 状态监控启动")
        print("监控内容：页面切换 + 输入法状态")
        print("Ctrl + C 退出")
        print("=" * 60)

        try:
            for line in proc.stdout:
                if self._stop.is_set():
                    break

                # ===== 页面切换 =====
                if "Displayed" in line:
                    m = self.re_displayed.search(line)
                    if m:
                        self._handle_page(m.group("cmp"))
                        continue

                if "ResumedActivity" in line:
                    m = self.re_resumed.search(line)
                    if m:
                        self._handle_page(m.group("cmp"))
                        continue

                if "START" in line:
                    m = self.re_start.search(line)
                    if m:
                        self._handle_page(m.group("cmp"))
                        continue

                # ===== 输入法 =====
                if "InputMethod" in line:
                    m = self.re_ime.search(line)
                    if m:
                        self._handle_ime(m.group(1))

        finally:
            proc.terminate()

    def stop(self):
        self._stop.set()


# =========================
# Main
# =========================
def main():
    monitor = AndroidUIAndIMEMonitor()

    def stop(sig, frame):
        print("\n🛑 停止监控")
        monitor.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    monitor.start()


if __name__ == "__main__":
    main()
