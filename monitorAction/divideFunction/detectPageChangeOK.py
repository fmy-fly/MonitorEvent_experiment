import subprocess
import threading
import re
import time
import sys
import signal
import argparse
from typing import Callable, Optional, List, Set


class PageChangeDetector:
    def __init__(self, device: Optional[str] = None, adb_cmd: str = "adb"):
        self.device = device
        self.adb_cmd = adb_cmd

        # === 核心变量 ===
        self.locked_package: Optional[str] = None  # 当前锁定的 App 包名
        self._last_component: Optional[str] = None  # 上一次显示的页面

        self._stop = threading.Event()
        self._log_thread: Optional[threading.Thread] = None
        self._callbacks: List[Callable[[str], None]] = []

        # === 忽略名单 (黑名单) ===
        # 这些应用活动时，不会触发锁定切换，也不会打断当前监控
        # 比如：在使用微信时弹出输入法，我们不希望锁定转移到输入法上
        self._ignored_packages: Set[str] = {
            "com.android.systemui",  # 系统UI (通知栏/状态栏/音量条)
            "com.google.android.inputmethod.latin",  # Gboard
            "com.sohu.inputmethod.sogou",  # 搜狗输入法
            "com.baidu.input",  # 百度输入法
            "com.iflytek.inputmethod",  # 讯飞输入法
            "android",  # Android 系统核心进程
        }
        # === 正则表达式 ===
        self._re_displayed = re.compile(r"Displayed\s+(?P<cmp>[\w\.\-\$\/]+)")
        self._re_resume = re.compile(
            r"(?i)ActivityTaskManager.*?resumed.*?(?P<cmp>[a-zA-Z0-9_\.\-/]+/[a-zA-Z0-9_\.\$]+)")
        self._re_start_cmp = re.compile(r"START.*cmp=(?P<cmp>[\w\.\-\$\/]+)")

    def _adb_base(self) -> List[str]:
        base = [self.adb_cmd]
        if self.device:
            base += ["-s", self.device]
        return base

    def _parse_log_line(self, line: str) -> Optional[str]:
        # 匹配优先级：Displayed > Resumed > START
        m = self._re_displayed.search(line)
        if m: return m.group("cmp")

        m = self._re_resume.search(line)
        if m: return m.group("cmp")

        m = self._re_start_cmp.search(line)
        if m: return m.group("cmp")

        return None

    def register_callback(self, fn: Callable[[str], None]):
        self._callbacks.append(fn)

    def _notify(self, cmp: str):
        for cb in self._callbacks:
            try:
                cb(cmp)
            except Exception:
                pass

    def _normalize_component(self, cmp: str) -> str:
        if "/" not in cmp: return cmp
        pkg, act = cmp.split("/", 1)
        if act.startswith("."): act = pkg + act
        return f"{pkg}/{act}"

    def _extract_package(self, cmp: str) -> str:
        if "/" in cmp: return cmp.split("/", 1)[0]
        return cmp

    def _handle_detected_component(self, cmp: str):
        normalized = self._normalize_component(cmp)
        pkg = self._extract_package(normalized)

        # 1. 黑名单过滤
        if pkg in self._ignored_packages:
            return

        # 2. App 启动检测
        if pkg != self.locked_package:
            print(f"\n[APP 启动] {pkg}")  # ⭐ 新增：启动打印
            self.locked_package = pkg
            self._last_component = None  # 重置上一页面

        # 3. 页面变化检测
        if normalized != self._last_component:
            self._last_component = normalized

            act_name = normalized.split("/")[-1]
            if act_name.startswith(pkg):
                short_name = act_name[len(pkg):]
            else:
                short_name = act_name

            print(f"[{time.strftime('%H:%M:%S')}] 页面 -> {short_name}")
            self._notify(normalized)

    def _logcat_worker(self):
        # 清除缓存
        subprocess.run(self._adb_base() + ["logcat", "-c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        cmd = self._adb_base() + ["logcat", "-v", "time", "-b", "main", "-b", "system"]

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            errors="ignore"
        )

        if not proc.stdout: return

        try:
            for raw in proc.stdout:
                if self._stop.is_set(): break
                line = raw.strip()

                if "Displayed" in line or "ActivityTaskManager" in line or "START" in line:
                    cmp = self._parse_log_line(line)
                    if cmp:
                        self._handle_detected_component(cmp)
        finally:
            try:
                proc.terminate()
            except Exception:
                pass

    def start(self):
        if self._log_thread and self._log_thread.is_alive(): return
        self._stop.clear()
        self._log_thread = threading.Thread(target=self._logcat_worker, daemon=True)
        self._log_thread.start()

    def stop(self):
        self._stop.set()
        if self._log_thread:
            self._log_thread.join(timeout=1.0)


# ========================
# Main Entry
# ========================
def main():
    parser = argparse.ArgumentParser(description="Auto-Lock App Monitor")
    parser.add_argument("-s", "--serial", type=str, help="设备序列号", default=None)
    args = parser.parse_args()

    detector = PageChangeDetector(device=args.serial)

    def stop_all(signum, frame):
        print("\n停止监控...")
        detector.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop_all)
    signal.signal(signal.SIGTERM, stop_all)





    print(f"{'=' * 60}")
    print(f" 智能锁定模式运行中...")
    print(f" 1. 打开任意 App，脚本会自动锁定该 App。")
    print(f" 2. 只有当你切换到另一个非系统 App 时，锁定才会转移。")
    print(f" 3. 输入法、通知栏等干扰会被自动忽略。")
    print(f"{'=' * 60}")
    detector.start()
    while True:
        time.sleep(1)



if __name__ == "__main__":
    main()