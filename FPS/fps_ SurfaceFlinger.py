# -*- coding: utf-8 -*-
"""
FPS监测工具 - 基于SurfaceFlinger
通过 dumpsys SurfaceFlinger 获取应用帧率信息
"""
import subprocess
import time
class FPSMonitor:
    def __init__(self, package_name):
        """
        初始化FPS监测器
        :param package_name: 应用包名，例如 'tv.danmaku.bili'
        """
        self.package_name = package_name
        # 所有匹配到的图层候选
        self.layer_candidates = []
        # 已经验证可用的图层（锁定后就一直用它）
        self.active_layer = None
        # 最近一次 dumpsys SurfaceFlinger --latency 的原始输出
        self.last_raw_latency_output = ""


    def get_foreground_app(self):
        """
        获取当前前台应用包名
        """
        try:
            result = subprocess.run(
                ['adb', 'shell', 'dumpsys', 'activity', 'activities'],
                capture_output=True,
                text=True,
                timeout=5
            )

            for line in result.stdout.splitlines():
                line = line.strip()
                if "mResumedActivity" in line or "mFocusedActivity" in line:
                    # 例: mResumedActivity: ActivityRecord{xxx u0 com.xx/.MainActivity}
                    parts = line.split()
                    for p in parts:
                        if "/" in p and "." in p:
                            # 例: com.xx/.MainActivity
                            pkg = p.split("/")[0]
                            return pkg

        except Exception as e:
            print("获取前台应用失败:", e)

        return None

    def find_activity(self):
        """
        通过 dumpsys SurfaceFlinger --list 查找应用的图层
        :return: True 表示找到至少一个候选图层，False 表示没找到
        """
        try:
            result = subprocess.run(
                ['adb', 'shell', 'dumpsys', 'SurfaceFlinger', '--list'],
                capture_output=True,
                text=True,
                timeout=5
            )

            if result.returncode != 0:
                print(f"执行命令失败: {result.stderr}")
                return False

            lines = result.stdout.strip().split('\n')
            matching_layers = []

            for line in lines:
                line = line.strip()
                if not line:
                    continue

                # 取这一行最后一个字段作为 layer 名
                layer_name = line.split()[-1]

                if self.package_name in layer_name:
                    # 去掉 (BLAST) 标签
                    if "(BLAST)" in layer_name:
                        layer_name = layer_name.replace("(BLAST)", "")
                    matching_layers.append(layer_name)

            if not matching_layers:
                print(f"未找到包名 {self.package_name} 的Activity图层")
                return False

            self.layer_candidates = matching_layers
            self.active_layer = None  # 每次重新查找时重置

            if len(matching_layers) > 1:
                print(f"找到 {len(matching_layers)} 个Activity图层:")
                for i, layer in enumerate(matching_layers):
                    print(f"  [{i}] {layer}")
            else:
                print(f"找到图层: {matching_layers[0]}")

            print("后续将从这些图层中尝试获取帧数据。")
            return True

        except subprocess.TimeoutExpired:
            print("命令执行超时")
            return False
        except Exception as e:
            print(f"查找Activity时出错: {e}")
            return False

    def _parse_latency_output(self, stdout):
        """
        解析一次 --latency 输出
        :return: (refresh_period, frame_data) 或 (None, None)
        frame_data 结构: [[ts0, ts1, ts2], ...]
        """
        raw_lines = [l.strip() for l in stdout.split('\n') if l.strip()]
        if not raw_lines:
            return None, None

        refresh_period = None
        frame_data = []
        INVALID_TS = 9223372036854775807  # SurfaceFlinger / ROM 用来标记无效时间戳的哨兵值

        for line in raw_lines:
            # 跳过类似 "---- TIME: 2025-12-08 20:19:29.241 ----"
            if line.startswith('---- TIME:'):
                continue

            # 先解析 refresh_period：第一行纯数字
            if refresh_period is None:
                if line.isdigit():
                    refresh_period = int(line)
                else:
                    # 有的机型可能多一行描述，继续跳过
                    continue
                continue

            # 后续每行应为三个时间戳
            parts = line.split()
            if len(parts) == 3 and all(p.isdigit() for p in parts):
                ts = [int(p) for p in parts]

                # 1) 过滤全 0 行
                if not any(ts):
                    continue

                # 2) 过滤包含 INVALID_TS 的行（例如第二列=9223372036854775807）
                if any(t == INVALID_TS for t in ts):
                    continue

                # 3) 过滤第一列为 0 的行（present 时间无效）
                if ts[0] == 0:
                    continue

                frame_data.append(ts)

        if refresh_period is None or not frame_data:
            return None, None

        return refresh_period, frame_data

    def get_latency_data(self):
        """
        获取帧时间戳数据
        优先使用已经锁定的 active_layer；
        如果拿不到帧数据，会重新刷新 list 并重新尝试所有图层。
        如果帧数据数量 < 120，也会认为图层不正确，重新找。
        并新增：当一轮遍历所有图层都失败后，再重新执行一次 --list 扫描。
        :return: (refresh_period, frame_data)
        """

        # ---------- 第一步：如果已经锁定了图层，先只试它 ----------
        if self.active_layer is not None:
            try:
                result = subprocess.run(
                    ['adb', 'shell', 'dumpsys', 'SurfaceFlinger', '--latency', self.active_layer],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
            except Exception:
                result = None

            if result and result.returncode == 0:
                self.last_raw_latency_output = result.stdout
                refresh_period, frame_data = self._parse_latency_output(result.stdout)

                # 帧数不足 120，说明图层错误
                if frame_data and len(frame_data) < 40:
                    print(f"图层 {self.active_layer} 帧数 {len(frame_data)} < 40，重新扫描图层列表")
                    self.active_layer = None
                    self.layer_candidates = []
                    return self.get_latency_data()

                if refresh_period and frame_data:
                    return refresh_period, frame_data

            # active_layer 已失效
            print(f"锁定图层 {self.active_layer} 已失效，重置图层列表")
            self.active_layer = None
            self.layer_candidates = []

        # ---------- 第二步：如果没有候选图层，重新扫描 ----------
        if not self.layer_candidates:
            if not self.find_activity():
                print("重新扫描图层失败，无法获取帧数据")
                return None, None

        # ---------- 第三步：逐个尝试候选图层 ----------
        for layer in list(self.layer_candidates):
            # 去掉 (BLAST) 标签
            if "(BLAST)" in layer:
                layer = layer.replace("(BLAST)", "")

            print(f"尝试获取图层 {layer} 的帧数据...")

            try:
                result = subprocess.run(
                    ['adb', 'shell', 'dumpsys', 'SurfaceFlinger', '--latency', layer],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
            except Exception:
                continue

            if result.returncode != 0:
                continue

            self.last_raw_latency_output = result.stdout
            refresh_period, frame_data = self._parse_latency_output(result.stdout)

            # ----- 帧数太少（非主渲染图层） -----
            if frame_data and len(frame_data) < 120:
                print(f"图层 {layer} 帧数 {len(frame_data)} < 120，跳过")
                continue

            if refresh_period and frame_data:
                self.active_layer = layer
                print(f"成功锁定图层: {layer}")
                return refresh_period, frame_data

        # ---------- 第四步：所有图层都失败 → 再重新扫描一次 ----------
        print("所有候选图层均失败，重新执行一次 SurfaceFlinger --list 扫描...")
        self.layer_candidates = []
        self.active_layer = None

        if self.find_activity():
            return self.get_latency_data()

        return None, None

    def calculate_fps(self, frame_data, interval):
        """
        按你的需求重写 FPS 计算逻辑：
        - 仅统计最近 1 秒内的帧数
        - 使用第三列显示时间戳（若无效，回退第二列）
        - 过滤异常值（无效时间戳、逆序、超出 1 秒窗口）
        """
        if not frame_data or len(frame_data) < 2:
            return 0.0

        INVALID_TS = 9223372036854775807

        # 从每一帧提取一个有效的 timestamp（优先第3列，其次第2列）
        timestamps = []
        for f in frame_data:
            ts = f[2]  # 第三列：frameDisplayedTime
            if ts == 0 or ts == INVALID_TS:
                ts = f[1]  # 回退第二列

            if ts == 0 or ts == INVALID_TS:
                continue

            timestamps.append(ts)

        if len(timestamps) < 2:
            return 0.0

        # 取最后一帧的时间作为窗口起点
        end_ts = timestamps[-1]
        window_start = end_ts - interval * 1_000_000_000  # 1 秒窗口（单位 ns）

        # 过滤最近 1 秒内的帧
        valid_frames = [ts for ts in timestamps if window_start < ts < end_ts]

        # 再过滤异常：相邻帧间隔 < 1ms 或 > 100ms 的帧序列可认为异常
        cleaned_frames = []
        last_ts = None
        for ts in valid_frames:
            # if last_ts is not None:
            #     dt = ts - last_ts
            # if dt < 1_000_000:  # <1ms，一般是重复/错误帧
            #     continue
            # if dt > 100_000_000:  # >100ms，属于卡顿跳变，可忽略
            #     # 可以继续，不删除 ts，只是不给计算差值
            #     pass
            cleaned_frames.append(ts)
            last_ts = ts

        fps = len(cleaned_frames)

        return float(fps)

    def monitor_fps(self, duration=10, interval=1.0):
        print(f"开始监测 {self.package_name} 的FPS...")
        print(f"监测时长: {duration}秒, 采样间隔: {interval}秒")
        print("-" * 60)

        if not self.layer_candidates and self.active_layer is None:
            self.find_activity()

        fps_history = []
        start_time = time.time()

        while time.time() - start_time < duration:
            refresh_period, frame_data = self.get_latency_data()

            if frame_data:
                fps = self.calculate_fps(frame_data, interval)
                fps_history.append(fps)
                current_time = time.time() - start_time
                print(
                    f"[{current_time:.1f}s] 当前FPS: {fps:.2f} | "
                    f"帧数据: {len(frame_data)} 帧 | 使用图层: {self.active_layer}"
                )

            else:
                print("未获取到帧数据")

            time.sleep(interval)

        print("-" * 60)
        if fps_history:
            avg_fps = sum(fps_history) / len(fps_history)
            max_fps = max(fps_history)
            min_fps = min(fps_history)
            print("监测完成！统计信息:")
            print(f"  平均FPS: {avg_fps:.2f}")
            print(f"  最高FPS: {max_fps:.2f}")
            print(f"  最低FPS: {min_fps:.2f}")
            print(f"  采样次数: {len(fps_history)}")
        else:
            print("未收集到FPS数据")


def main():
    # 示例：监测百度地图的FPS
    package_name = "tv.danmaku.bili"  # 可以修改为其他应用的包名

    monitor = FPSMonitor(package_name)
    # 比如监测1000秒，每1秒采样一次
    monitor.monitor_fps(duration=1000, interval=1)

if __name__ == "__main__":
    main()
