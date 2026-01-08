import subprocess
import threading
import re
import time
import sys
import signal
import argparse
from typing import Callable, Optional, List, Set
from datetime import datetime
class IMEStatusMonitor:
    """监测 Android 输入法 (InputMethod) 的打开与关闭状态"""
    
    def __init__(self, device: Optional[str] = None, adb_cmd: str = "adb"):
        self.device = device
        self.adb_cmd = adb_cmd
        self._stop = threading.Event()
        self._log_thread: Optional[threading.Thread] = None
        self._last_status: Optional[str] = None
        
    def _adb_base(self) -> List[str]:
        base = [self.adb_cmd]
        if self.device:
            base += ["-s", self.device]
        return base
    
    def _ime_worker(self):
        """输入法监测工作线程"""
        # 清除旧日志
        subprocess.run(
            self._adb_base() + ["logcat", "-c"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        
        # 启动 adb logcat，只监听 WindowManager 标签
        cmd = self._adb_base() + ["logcat", "-v", "time", "-s", "WindowManager"]
        
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        # 正则表达式：匹配 InputMethod 的 viewVisibility
        pattern = re.compile(r"Relayout Window\{.*InputMethod.*\}: viewVisibility=(\d+)")
        
        try:
            for line in iter(process.stdout.readline, b''):
                if self._stop.is_set():
                    break
                    
                line_str = line.decode('utf-8', errors='ignore').strip()
                match = pattern.search(line_str)
                
                if match:
                    visibility = match.group(1)
                    
                    # 判断输入法状态
                    if visibility == '0':
                        current_status = "OPEN"
                        if current_status != self._last_status:
                            timestamp = datetime.now().strftime('%H:%M:%S')
                            print(f"[{timestamp}] ✅ [输入法打开] 检测到 viewVisibility=0")
                            self._last_status = current_status
                            
                    elif visibility == '8':
                        current_status = "CLOSED"
                        if current_status != self._last_status:
                            timestamp = datetime.now().strftime('%H:%M:%S')
                            print(f"[{timestamp}] ❌ [输入法关闭] 检测到 viewVisibility=8")
                            self._last_status = current_status
        finally:
            try:
                process.terminate()
            except Exception:
                pass
    
    def start(self):
        """启动输入法监测"""
        if self._log_thread and self._log_thread.is_alive():
            return
        self._stop.clear()
        self._log_thread = threading.Thread(target=self._ime_worker, daemon=True)
        self._log_thread.start()
    
    def stop(self):
        """停止输入法监测"""
        self._stop.set()
        if self._log_thread:
            self._log_thread.join(timeout=1.0)


class PageChangeDetector:
    """监测 Android 应用页面变化"""
    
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
        if m:
            return m.group("cmp")

        m = self._re_resume.search(line)
        if m:
            return m.group("cmp")

        m = self._re_start_cmp.search(line)
        if m:
            return m.group("cmp")

        return None

    def register_callback(self, fn: Callable[[str], None]):
        """注册页面变化回调函数"""
        self._callbacks.append(fn)

    def _notify(self, cmp: str):
        """通知所有注册的回调函数"""
        for cb in self._callbacks:
            try:
                cb(cmp)
            except Exception:
                pass

    def _normalize_component(self, cmp: str) -> str:
        """规范化组件名称"""
        if "/" not in cmp:
            return cmp
        pkg, act = cmp.split("/", 1)
        if act.startswith("."):
            act = pkg + act
        return f"{pkg}/{act}"

    def _extract_package(self, cmp: str) -> str:
        """提取包名"""
        if "/" in cmp:
            return cmp.split("/", 1)[0]
        return cmp

    def _handle_detected_component(self, cmp: str):
        """处理检测到的组件"""
        normalized = self._normalize_component(cmp)
        pkg = self._extract_package(normalized)

        # 1. 黑名单过滤
        if pkg in self._ignored_packages:
            return

        # 2. App 启动检测
        if pkg != self.locked_package:
            timestamp = datetime.now().strftime('%H:%M:%S')
            print(f"[{timestamp}] [APP 启动] {pkg}")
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

            timestamp = datetime.now().strftime('%H:%M:%S')
            print(f"[{timestamp}] [页面变化] -> {short_name}")
            self._notify(normalized)

    def _logcat_worker(self):
        """页面变化监测工作线程"""
        # 清除缓存
        subprocess.run(
            self._adb_base() + ["logcat", "-c"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        cmd = self._adb_base() + ["logcat", "-v", "time", "-b", "main", "-b", "system"]

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            errors="ignore"
        )

        if not proc.stdout:
            return

        try:
            for raw in proc.stdout:
                if self._stop.is_set():
                    break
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
        """启动页面变化监测"""
        if self._log_thread and self._log_thread.is_alive():
            return
        self._stop.clear()
        self._log_thread = threading.Thread(target=self._logcat_worker, daemon=True)
        self._log_thread.start()

    def stop(self):
        """停止页面变化监测"""
        self._stop.set()
        if self._log_thread:
            self._log_thread.join(timeout=1.0)


# ========================
# Main Entry
# ========================
def main():
    parser = argparse.ArgumentParser(description="合并监测工具：页面变化 + 输入法状态")
    parser.add_argument("-s", "--serial", type=str, help="设备序列号", default=None)
    args = parser.parse_args()

    # 创建两个监测器
    page_detector = PageChangeDetector(device=args.serial)
    ime_monitor = IMEStatusMonitor(device=args.serial)

    def stop_all(signum, frame):
        print("\n[!] 正在停止所有监测...")
        page_detector.stop()
        ime_monitor.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop_all)
    signal.signal(signal.SIGTERM, stop_all)

    print(f"{'=' * 60}")
    print(f" 合并监测工具运行中...")
    print(f" 功能1: 应用页面变化监测")
    print(f" 功能2: 输入法状态监测")
    print(f"")
    print(f" 提示：")
    print(f" - 打开任意 App，脚本会自动检测页面变化")
    print(f" - 输入法打开/关闭时，会实时显示状态")
    print(f" - 按 Ctrl+C 停止监测")
    print(f"{'=' * 60}\n")

    # 同时启动两个监测功能
    page_detector.start()
    ime_monitor.start()

    # 主线程保持运行
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop_all(None, None)


if __name__ == "__main__":
    main()

