import subprocess
import time
import re
import datetime


class SimpleFPSMonitor:
    def __init__(self, package_name):
        self.package_name = package_name
        self.last_total_frames = None
        self.last_time = None

    def get_total_frames(self):
        """
        获取 App 从启动到现在渲染的总帧数 (Total frames rendered)
        """
        cmd = f"adb shell dumpsys gfxinfo {self.package_name}"
        try:
            # 执行命令
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            output = result.stdout

            # 使用正则找到 'Total frames rendered: 12345'
            match = re.search(r'Total frames rendered: (\d+)', output)
            if match:
                return int(match.group(1))
            return None
        except Exception:
            return None

    def run(self):
        print(f"[*] 开始监测: {self.package_name}")
        print("[*] 逻辑：每秒统计新增的帧数")
        print("-" * 50)

        while True:
            # 1. 获取当前时间和总帧数
            current_total = self.get_total_frames()
            current_time = time.time()

            if current_total is not None:
                # 如果不是第一次运行（即有上一次的记录）
                if self.last_total_frames is not None:
                    # === 核心逻辑 ===
                    # 新增帧数 = 当前总数 - 上次总数
                    delta_frames = current_total - self.last_total_frames

                    # 时间差 (为了防止 loop 不是精确的 1秒，计算 FPS 更准)
                    delta_time = current_time - self.last_time

                    # 计算 FPS
                    fps = delta_frames / delta_time

                    # 打印结果
                    time_str = datetime.datetime.now().strftime("%H:%M:%S")
                    print(f"[{time_str}] 新增帧数: {delta_frames} | 耗时: {delta_time:.2f}s | 实时FPS: {fps:.1f}")

                # 更新"上一次"的数据
                self.last_total_frames = current_total
                self.last_time = current_time
            else:
                print("无法获取数据 (App可能未启动)")

            # 休眠 1 秒
            time.sleep(1)


if __name__ == "__main__":
    # 改成你的包名
    target_package = "com.ss.android.ugc.aweme"

    monitor = SimpleFPSMonitor(target_package)
    monitor.run()