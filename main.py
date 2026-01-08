import subprocess
import re
from collections import defaultdict
from datetime import datetime
import sys


# 用于去重和处理连续事件
EVENT_CACHE = defaultdict(dict)

# 当前记录的前台 (package, activity)，用于只在变化时输出
CURRENT_FOREGROUND = None


def get_device_log():
    try:
        # 运行 adb logcat 命令并获取日志,忽略无法解码的字符
        log_output = subprocess.check_output(["adb", "logcat", "-d"], stderr=subprocess.STDOUT, universal_newlines=True,
                                             encoding='utf-8', errors='ignore')
        return log_output
    except subprocess.CalledProcessError as e:
        print(f"Error occurred while fetching logs: {e.output}")
        return None


def parse_event(line):
    """解析日志行并识别特定事件: 触摸、滑动、App启动、页面切换、页面恢复"""
    global CURRENT_FOREGROUND
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

    # ==================== 1. 检测App启动 ====================
    if "ActivityManager" in line or "START" in line:
        if "Starting activity" in line or "START u" in line:
            # 提取包名和 Activity 信息
            pkg_match = re.search(r'cmp=([^\s\}]+)', line)
            if pkg_match:
                component = pkg_match.group(1)
                event_message = f"[{timestamp}] 📱 App启动: {component}"
                print(event_message)
                return event_message

    # ==================== 2. 检测页面切换 ====================
    if "Resuming" in line or "onResume" in line or ("Displayed" in line and "ActivityManager" in line):
        activity_match = (
            re.search(r'Resuming ([^\s]+)', line) or
            re.search(r'onResume: ([^\s]+)', line) or
            re.search(r'([^\s]+) is now visible', line) or
            re.search(r'ActivityRecord\{[^}]+\s([^\s]+)\}', line)
        )
        if activity_match:
            activity = activity_match.group(1)
            activity = activity.rstrip(':')
            event_message = f"[{timestamp}] 🚀 页面切换（进入）: {activity}"
            print(event_message)
            return event_message

    # ==================== 3. 检测页面离开 ====================
    if "Pausing" in line or "onPause" in line:
        activity_match = (
            re.search(r'Pausing ([^\s]+)', line) or
            re.search(r'onPause: ([^\s]+)', line)
        )
        if activity_match:
            activity = activity_match.group(1)
            activity = activity.rstrip(':')
            event_message = f"[{timestamp}] ⏸️ 页面切换（离开）: {activity}"
            print(event_message)
            return event_message

    # ==================== 4. 检测触摸事件 ====================
    if "MotionEvent" in line or "ACTION_DOWN" in line or "ACTION_UP" in line or "ACTION_MOVE" in line:
        if "ACTION_DOWN" in line:
            coord_match = re.search(r'(?:x|X)[=:\s]+(\d+(?:\.\d+)?)\s*(?:,|;)\s*(?:y|Y)[=:\s]+(\d+(?:\.\d+)?)', line)
            if coord_match:
                x, y = coord_match.group(1), coord_match.group(2)
                event_message = f"[{timestamp}] 👆 触摸按下: ({x}, {y})"
                print(event_message)

                return event_message
            else:
                event_message = f"[{timestamp}] 👆 触摸按下"
                print(event_message)

                return event_message
        elif "ACTION_UP" in line:
            event_message = f"[{timestamp}] ✋ 触摸释放"
            print(event_message)
            return event_message

    # ==================== 5. 检测滑动事件 ====================
    if "onFling" in line or ("Gesture" in line and "fling" in line.lower()):
        direction_match = re.search(r'(left|right|up|down)', line, re.IGNORECASE)
        direction = direction_match.group(1).lower() if direction_match else "unknown"
        event_message = f"[{timestamp}] 👉 滑动手势: {direction}"
        print(event_message)
        return event_message

    return None


def monitor_log(debug=False):
    print("=" * 70)
    print("📊 Android事件监控程序已启动")
    print("-" * 70)
    print("监控事件: 触摸、滑动、App启动、页面切换、应用切换")
    print("-" * 70)
    if debug:
        print("⚠️  调试模式已启用")
    print("按 Ctrl+C 停止监控")
    print("=" * 70)

    try:
        subprocess.run(["adb", "logcat", "-c"], capture_output=True)
        print("✅ 设备日志已清空\n")

        process = subprocess.Popen(
            ["adb", "logcat", "-v", "threadtime"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            encoding='utf-8',
            errors='ignore'
        )

        line_count = 0
        for line in process.stdout:
            line_count += 1
            event = parse_event(line)

            # 输出调试信息
            if debug and not event:
                keywords = ["ActivityManager", "MotionEvent", "Gesture", "RecyclerView", "onResume", "onPause", "Switch"]
                if any(keyword in line for keyword in keywords):
                    print(f"[DEBUG] {line.strip()[:120]}")

    except KeyboardInterrupt:
        print("\n" + "=" * 70)
        print(f"✅ 监控已停止 (共处理 {line_count} 行日志)")
        print("=" * 70)
        process.terminate()
    except Exception as e:
        print(f"❌ 监控日志时发生错误: {e}")
        process.terminate()


if __name__ == "__main__":
    DEBUG_MODE = "--debug" in sys.argv or "-d" in sys.argv
    monitor_log(debug=DEBUG_MODE)
