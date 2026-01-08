import uiautomator2 as u2
import time
from datetime import datetime

def log(msg):
    """自定义打印函数，带上时间戳"""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ {msg}")

# 1. 连接设备
d = u2.connect()
print(f"已连接设备: {d.info.get('productName')}")

# 获取屏幕大小
width, height = d.window_size()
log(f"屏幕分辨率获取成功: {width} x {height}")

print("\n=== 开始演示滑动操作 ===\n")

# --- 场景 1: 简单的方向滑动 ---

print("1. 准备向上滑动...")
d.swipe_ext("up", scale=0.8, duration=0.15)
log("完成操作: 向上滑动 (刷视频)")  # <--- 手动添加
time.sleep(2)

print("2. 准备向下滑动...")
d.swipe_ext("down", scale=0.8, duration=0.15)
log("完成操作: 向下滑动 (刷新)")    # <--- 手动添加
time.sleep(2)

print("3. 准备向右滑动...")
d.swipe_ext("right", scale=0.5)
log("完成操作: 向右滑动 (返回)")    # <--- 手动添加
time.sleep(2)

print("4. 准备向左滑动...")
d.swipe_ext("left", scale=0.5)
log("完成操作: 向左滑动 (查看更多)") # <--- 手动添加
time.sleep(2)


# --- 场景 2: 精确坐标滑动 ---

print("5. 准备精确坐标滑动...")
center_x = width // 2
center_y = height // 2
d.swipe(center_x, center_y, center_x, center_y + 300, 0.5)
log(f"完成操作: 坐标滑动 ({center_x},{center_y}) -> ({center_x},{center_y+300})") # <--- 手动添加

print("\n=== 演示结束 ===")
