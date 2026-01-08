import time
import subprocess
from threading import Thread

nanoseconds_per_second = 1e9


class SurfaceFlingerFPS():

    def __init__(self, view):
        self.view = view
        self.refresh_period, self.base_timestamp, self.timestamps = self.__init_frame_data__(self.view)
        self.recent_timestamps = self.timestamps[-2]
        self.fps = 0

    def __init_frame_data__(self, view):
        # 直接通过 adb 连接设备，不需要指定 IP
        out = subprocess.check_output(['adb', 'shell', 'dumpsys', 'SurfaceFlinger', '--latency-clear', view])
        out = out.decode('utf-8')
        if out.strip() != '':
            print("清除成功")
            time.sleep(0.1)
        (refresh_period, timestamps) = self.__frame_data__(view)
        base_timestamp = 0
        base_index = 0
        for timestamp in timestamps:
            if timestamp != 0:
                base_timestamp = timestamp
                break
            base_index += 1
        if base_timestamp == 0:
            raise RuntimeError("Initial frame collect failed")
        return (refresh_period, base_timestamp, timestamps[base_index:])

    def __frame_data__(self, view):
        # 直接通过 adb 连接设备，不需要指定 IP
        out = subprocess.check_output(['adb', 'shell', 'dumpsys', 'SurfaceFlinger', '--latency', view])
        out = out.decode('utf-8')
        results = out.splitlines()

        # 过滤掉以 '---- TIME:' 开头的行
        results = [line for line in results if not line.startswith("---- TIME:")]

        # 提取第一行作为刷新周期
        refresh_period = int(results[0]) / nanoseconds_per_second

        timestamps = []
        for line in results[1:]:  # 从第二行开始处理时间戳
            fields = line.split()
            if len(fields) != 3:
                continue
            (start, submitting, submitted) = map(int, fields)
            if submitting == 0:
                continue

            # 只处理有效的时间戳
            timestamp = submitting / nanoseconds_per_second
            timestamps.append(timestamp)

        return (refresh_period, timestamps)

    def collect_frame_data(self, view):
        if view is None:
            raise RuntimeError("Fail to get current SurfaceFlinger view")

        self.refresh_period, self.timestamps = self.__frame_data__(view)
        time.sleep(1)
        self.refresh_period, tss = self.__frame_data__(view)
        self.last_index = 0
        if self.timestamps:
            self.recent_timestamp = self.timestamps[-2]
            self.last_index = tss.index(self.recent_timestamp)
        self.timestamps = self.timestamps[:-2] + tss[self.last_index:]

        ajusted_timestamps = []
        for seconds in self.timestamps[:]:
            seconds -= self.base_timestamp
            if seconds > 1e6:  # too large, just ignore
                continue
            ajusted_timestamps.append(seconds)

        from_time = ajusted_timestamps[-1] - 1.0
        fps_count = 0
        for seconds in ajusted_timestamps:
            if seconds > from_time:
                fps_count += 1
        self.fps = fps_count

    def start(self):
        th = Thread(target=self.collect_frame_data, args=(self.view,))
        th.start()

    def getFPS(self):
        self.collect_frame_data(self.view)
        return self.fps


# 这是主函数部分
if __name__ == "__main__":
    # 在这里你可以指定要监控的视图名称（例如 SurfaceView 的名称）
    view_name = "tv.danmaku.bili/tv.danmaku.bili.MainActivityV2#1245"
    # 替换成你实际要监控的视图名称

    # 创建 SurfaceFlingerFPS 对象
    fps_monitor = SurfaceFlingerFPS(view=view_name)

    # 启动 FPS 监控线程
    fps_monitor.start()

    # 等待一段时间，确保数据收集
    time.sleep(1)

    # 获取并打印 FPS
    print(f"FPS: {fps_monitor.getFPS()}")
