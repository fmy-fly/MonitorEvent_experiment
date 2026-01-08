import subprocess
import re
import signal
import sys


def monitor_ime_status():
    """
    监测 Android 输入法 (InputMethod) 的打开与关闭状态
    基于 WindowManager 的 viewVisibility 日志
    """

    # 1. 清除旧日志，避免读取到历史数据
    subprocess.run(["adb", "logcat", "-c"])
    print("[-] 已清除旧日志，开始实时监听...")

    # 2. 启动 adb logcat
    # -s WindowManager 过滤标签，只看 WindowManager 的日志，减少噪音
    cmd = ["adb", "logcat", "-v", "time", "-s", "WindowManager"]

    # 使用 Popen 启动子进程
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    # 3. 定义正则表达式
    # 匹配模式：Relayout Window{... InputMethod}: viewVisibility=数字
    # \d+ 捕获 visibility 的数值 (0 或 8)
    pattern = re.compile(r"Relayout Window\{.*InputMethod.*\}: viewVisibility=(\d+)")

    # 用于记录上一次的状态，防止重复打印
    last_status = None

    print("[*] 正在等待输入法事件 (请在手机上操作输入法)...")

    try:
        # 实时读取输出流
        for line in iter(process.stdout.readline, b''):
            # 解码二进制行数据
            line_str = line.decode('utf-8', errors='ignore').strip()

            # 正则匹配
            match = pattern.search(line_str)

            if match:
                visibility = match.group(1)

                # 逻辑判断
                if visibility == '0':
                    current_status = "OPEN"
                    if current_status != last_status:
                        print(f"✅ [输入法打开] 检测到 viewVisibility=0")
                        last_status = current_status

                elif visibility == '8':
                    current_status = "CLOSED"
                    if current_status != last_status:
                        print(f"❌ [输入法关闭] 检测到 viewVisibility=8")
                        last_status = current_status

    except KeyboardInterrupt:
        print("\n[!] 用户停止监测")
    finally:
        # 确保子进程被杀死
        process.terminate()


if __name__ == "__main__":
    monitor_ime_status()