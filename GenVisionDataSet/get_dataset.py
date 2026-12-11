# import required libraries
import random
import os
from turtle import shape
import cv2
import time
import math
import sys
import shutil
import numpy as np

import VisionCaptureApi
import UE4CtrlAPI
ue = UE4CtrlAPI.UE4CtrlAPI()

vis = VisionCaptureApi.VisionCaptureApi()

ue.sendUE4Cmd('RflyChangeMapbyName Grasslands')
ue.waitForMapLoaded('Grasslands')
time.sleep(5)

# Send command to UE4 Window 1 to change resolution
# 设置UE4窗口分辨率，注意本窗口仅限于显示，取图分辨率在json中配置，本窗口设置越小，资源需求越少。
ue.sendUE4Cmd('r.setres 720x405w', 0)
ue.sendUE4Cmd('t.MaxFPS 30', 0)  # 设置UE4最大刷新频率，同时也是取图频率

time.sleep(2)

# send position command to create a vehicle (to simulate a camera)
# Initalize it to the 1.5m above the ground surface (the ground of Grassland map is -8.086)
PosInit = [0, 0, -8.086-4]
angCopterE = [0, 0, 0]
ue.sendUE4Pos(1, 0, 0, PosInit, angCopterE)
time.sleep(2)

# VisionCaptureApi 中的配置函数
vis.jsonLoad()  # 加载Config.json中的传感器配置文件

isSuss = vis.sendReqToUE4()  # 向RflySim3D发送取图请求，并验证
if not isSuss:  # 如果请求取图失败，则退出
    sys.exit(0)
vis.startImgCap(True)  # 开启取图，并启用共享内存图像转发，转发到填写的目录

time.sleep(1)

# Model 501 is the default red ball used by the course example.
target_id = 100
ball_model = 501
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_NAME = "balloon_dataset"  # 固定目录名，供 maketxt.py / data.yaml 直接引用，不再按时间戳命名
output = os.path.join(BASE_DIR, DATASET_NAME)
images = os.path.join(output, "images")
labels = os.path.join(output, "labels")

# 固定目录名后重复运行不能再无脑新建：要么清空重建，要么在已有样本后接着编号追加。
if os.path.isdir(output) and os.listdir(output):
    answer = input("%s 已存在，是否清空后重新采集？[y/N] " % output).strip().lower()
    if answer == "y":
        shutil.rmtree(output)
os.makedirs(images, exist_ok=True)
os.makedirs(labels, exist_ok=True)

# 接着已有最大编号往后写，避免覆盖旧标签（标签以 "x" 模式创建，重名会直接报错）。
existing = [int(os.path.splitext(f)[0]) for f in os.listdir(labels)
            if os.path.splitext(f)[0].isdigit()]
count = max(existing) + 1 if existing else 0

print("Output:", output)
if count:
    print("已存在 %d 个样本，从编号 %d 继续追加" % (len(existing), count))
print("Preview: q = finish, any other key = skip this sample. Close with q.")
while True:
    position = [PosInit[0] + random.uniform(1.5, 4),
                PosInit[1] + random.uniform(-0.8, 0.8),
                PosInit[2] + random.uniform(-0.5, 0.5)]
    ue.sendUE4Pos(target_id, ball_model, 0, position, [0, 0, 0])
    time.sleep(0.5)
    if not vis.hasData[0]:
        print("No camera frame. Check RflySim3D and Config.json.")
        break
    frame = vis.Img[0].copy()
    height, width = frame.shape[:2]
    # Grasslands and the course's default red ball. Discard ambiguous frames.
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0, 100, 60), (10, 255, 255))
    mask |= cv2.inRange(hsv, (170, 100, 60), (179, 255, 255))
    components = cv2.connectedComponentsWithStats(mask, connectivity=8)[2][1:]
    candidates = [row for row in components if row[cv2.CC_STAT_AREA] >= 30]
    preview = frame.copy()
    if len(candidates) == 1:
        x, y, w, h, area = map(int, candidates[0])
        cv2.rectangle(preview, (x, y), (x+w-1, y+h-1), (0, 255, 0), 1)
    cv2.imshow("Balloon annotation", preview)
    key = cv2.waitKey(150)
    if key & 255 == ord("q"):
        break
    if key >= 0 or len(candidates) != 1:
        continue
    stem = str(count)
    image_path = os.path.join(images, stem + ".jpg")
    if not cv2.imwrite(image_path, frame):
        raise IOError("Cannot save " + image_path)
    try:
        with open(os.path.join(labels, stem + ".txt"), "x") as label:
            label.write("0 {:.8f} {:.8f} {:.8f} {:.8f}\n".format(
                (x + w / 2) / width, (y + h / 2) / height, w / width, h / height))
    except Exception:
        os.remove(image_path)
        raise
    count += 1
    print("Saved", count, "balloon samples")
cv2.destroyAllWindows()
