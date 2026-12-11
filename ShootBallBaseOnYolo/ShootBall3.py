 # import required libraries
from cmath import pi
from glob import glob
from re import A
import time
from xml.dom.pulldom import PROCESSING_INSTRUCTION
import numpy as np
import cv2
import sys
import detect_ball
import copy
# import RflySim APIs
import PX4MavCtrlV4 as PX4MavCtrl
import VisionCaptureApi
import UE4CtrlAPI as UE4CtrlAPI
import UE4CtrlAPI

vis = VisionCaptureApi.VisionCaptureApi()
ue = UE4CtrlAPI.UE4CtrlAPI()

# VisionCaptureApi 中的配置函数
# vis.jsonLoad(jsonPath="ShootBallBaseOnYolo/Config.json")  # 加载Config.json中的传感器配置文件
ue.waitForMapLoaded("Grasslands")
vis.jsonLoad()
isSuss = vis.sendReqToUE4()  # 向RflySim3D发送取图请求，并验证
if not isSuss:  # 如果请求取图失败，则退出
    sys.exit(0)
vis.startImgCap()  # 开启共享内存取图

# Send command to UE4 Window 1 to change resolution
# 设置UE4窗口分辨率，注意本窗口仅限于显示，取图分辨率在json中配置，本窗口设置越小，资源需求越少。
ue.sendUE4Cmd('r.setres 720x405w', 0)
ue.sendUE4Cmd('t.MaxFPS 30', 0)  # 设置UE4最大刷新频率，同时也是取图频率
time.sleep(2)

# Create MAVLink control API instance
mav = PX4MavCtrl.PX4MavCtrler(1)
# Init MAVLink data receiving loop
mav.InitMavLoop()

# create a ball, set its position and altitude, use the default red color
GROUND_Z = -8.086  # Grasslands reference near the origin, from the course example.
HEIGHT_ABOVE_GROUND = 2.0
position = [3.0, 0.0, GROUND_Z - HEIGHT_ABOVE_GROUND]
ue.sendUE4Pos(110, 501, 0, position, [0, 0, 0])
time.sleep(0.5)
# ue.sendUE4Pos(110, 501, 0, [3, 0, -1], [0, 0, 0])
# time.sleep(0.5)
# ue.sendUE4PosScale(100, 555, 0, [2.9, 0, 0], [0, 0, 0], [1, 1, 1])
# ue.sendUE4PosScale(101, 1000, 0, [-0.5, 4, 0], [0, 0, 0], [1, 1, 1])
# ue.sendUE4PosScale(102, 750, 0, [0.5, 4, 0], [0, 0, 0], [1, 1, 1])
# ue.sendUE4PosScale(103, 500, 0, [-0.5, 4, -1], [0, 0, 0], [1, 1, 1])

# ue.sendUE4PosScale(104, 1000, 0, [5.5, -2, 0], [0, 0, 0], [1, 1, 1])
# ue.sendUE4PosScale(105, 750, 0, [5.75, -1.25, 0], [0, 0, 0], [1, 1, 1])
# ue.sendUE4PosScale(106, 500, 0, [6, -2, -1], [0, 0, 0], [1, 1, 1])

# ue.sendUE4PosScale(107, 1000, 0, [5.5, 4, 0], [0, 0, 0], [1, 1, 1])
# ue.sendUE4PosScale(108, 750, 0, [5.75, 3.25, 0], [0, 0, 0], [1, 1, 1])
# ue.sendUE4PosScale(109, 500, 0, [6, 4, -1], [0, 0, 0], [1, 1, 1])


is_aim = False
max_r = 0  # 检测到目标，随着越近，半径也就越大，这里保存最大半径
last_ctrl_cmd = [0, 0, 0, 0]

# pic_idx
# [0] 检测框中心x值，为负数时检测失败
# [1] 检测框中心y值，为负数时检测失败
# [2] 比较检测框的宽和高，输出最小的值
def Controller(pic_idx):
    global max_r
    global last_ctrl_cmd
    # 丢失目标，且丢失目标前距离足够近时
    if((pic_idx[0] < 0 or pic_idx[1] < 0) and (max_r > hit_px)):
        return last_ctrl_cmd  # 如果目标遮挡住了相机视场，则保持原来的控制继续飞行
    # return forward, rightward, downward, and rightward-yaw
    # velocity control sigals

    if(pic_idx[0] < 0 or pic_idx[1] < 0):  # 没有检测到气球
        return [0, 0, 0, 0]

    # 记录检测框宽或高的历史最高值，用于判断与目标的距离
    if(pic_idx[2] > max_r):
        max_r = pic_idx[2]

    ex = pic_idx[0] - width / 2     # 检测框中心相对画面中心的水平偏差
    ey = pic_idx[1] - height / 2    # 检测框中心相对画面中心的垂直偏差
    print("ex,ey: ", ex, ey)
    if(abs(ey) > 30):  # 如果气球在图像上偏离中心位置太远，先调整位姿对准
        vx = 0
        vy = 0
        vz = K_z * ey
        # return [vx, vy, vz, K_yawrate * ex]
        return [vx, vy, vz, 0]
    if(abs(ex) > 30):
        vx = 0
        vy = 0
        vz = 0
        return [vx, vy, vz, K_yawrate * ex]

    vx = 0.5 if pic_idx[2] < max_prop*width*height else 0
    vy = 0
    vz = K_z * ey
    yawrate = K_yawrate * ex
    last_ctrl_cmd = [vx, vy, vz, yawrate]
    # return forward, rightward, downward, and rightward-yaw
    # velocity control sigals
    return [vx, vy, vz, yawrate]

# Process image to obtain vehicle velocity control command


width = 640
height = 480
# —— 以下两个阈值按新权重重新标定（best.pt = runs/rfly_balloon_v5s/weights/best.pt）——
# 置信度门限：原 0.95。新权重在 balloon_test_01 上 conf>=0.85 时正样本 24/24 全检出、负样本 0/48 误检
conf_thres = 0.85
# 撞上判定像素：原 height/2-70 = 170px（按旧模型被放大约 1.435 倍的框标定）。
# 新模型框高约等于 GT，等价阈值 170/1.435≈118，取整为 height//4 = 120px。
hit_px = height // 4 - 50
channel = 4
min_prop = 0.000001
max_prop = 0.3
K_z = 0.003 * 640 / height
K_yawrate = 0.005 * 480 / width
is_decteted = False
num = 0
lastClock = time.time()
drone_pose = [[0, 0, 0], [0, 0, 0]]
is_init = False
mul = 0
high_st = -1
angle_m = 1
# Start a endless loop with 30Hz, timeInterval=1/30.0
ctrlLast = [0, 0, 0, 0]
ctrl = [0, 0, 0, 0]
detect = detect_ball.detectapi(weights=sys.path[0]+"\\best.pt")     # 创建检测器
is_hit = False
hit_time = 0

search_time = 0
max_search_time = 2


def DetectBalloon(img):
    ret, name, cnt, wh = detect.detect([img])                       # 用检测器处理图片，得到监测数据
    print("cf", ret[0][1])
    # 刷新画面
    cv2.imshow("detect", ret[0][0])
    cv2.waitKey(1)
    # 未识别到气球
    if(len(ret[0][1]) < 1):
        return [-1, -1], [-1, -1], False
    # 检测框尺寸过小 or 检测框无效 or 置信度低
    confidence = ret[0][1][0][2]  # 置信度
    if(cnt[0] <= 1 and cnt[1] < 1 or wh < (1, 1) or confidence < conf_thres):
        return [-1, -1], [-1, -1], False
    # 成功识别
    return [round(cnt[0]), round(cnt[1]), min(wh[0], wh[1])], [round(wh[0]), round(wh[1])], True


lastTime = time.time()
startTime = time.time()
# time interval of the timer
timeInterval = 1/30.0  # here is 0.0333s (30Hz)

# parameters
lost_time = time.time()
req = UE4CtrlAPI.reqVeCrashData
read_position = False
while True:
    # 主循环至少按33.3毫秒进行
    lastTime = lastTime + timeInterval
    sleepTime = lastTime - time.time()
    if sleepTime > 0:
        time.sleep(sleepTime)  # sleep until the desired clock
    else:
        lastTime = time.time()

    # for i in range(len(ue.inReqUpdateVect)):
    #     if ue.inReqUpdateVect[i]:
    #         if(ue.inReqVect[i].compterID == 1):
    #             # 获取飞机的位置，来判断飞机是否到达指定位置，而不是通过sleep一个时间
    #             drone_pose = np.array(
    #                 [ue.inReqVect[i].PosE, ue.inReqVect[i].AngEular])
    #         ue.inReqUpdateVect[i] = False
    for i in range(len(ue.inReqVect)):
        if(ue.inReqVect[i].compterID == 1):
            # 获取飞机的位置，来判断飞机是否到达指定位置，而不是通过sleep一个时间
            # drone_pose = [
            #     [x,    y,     z],      # 第 0 行：位置
            #     [roll, pitch, yaw],    # 第 1 行：横滚角、俯仰角、偏航角
            # ]
            drone_pose = np.array(
                [req.PosE, req.AngEular])
        ue.inReqUpdateVect[i] = False
        

    if vis.hasData[0]:                                  # 有图像可读
        img_bgr = vis.Img[0]                            # 取图
        # cv2.imshow("dilated", img_bgr)
        # cv2.waitKey(1)
        # time.sleep(0.5)
        pic_idx, wh, detected = DetectBalloon(img_bgr)  # 执行DetectBalloon()并取得返回值，pic_idx目标位置等，wh框高，detected检测结果
        vis.hasData[0] = False                          # 清除有图像可读标志
        if(not is_decteted):                            # 第一次检测成功前，is_decteted均为False，成功后均为True
            is_decteted = detected
        if(detected):
            lost_time = time.time()
        # if(detected):
        #     lost_time = time.time()                     # 记录每一次成功检测的时刻
        # if(detect):
        #     lost_time = time.time()                     # 记录每一次成功检测的时刻
        # lost_time = time.time()
        # # if(is_decteted and not detect and not is_hit):
        # if(is_decteted and not is_hit): #########
        #     if time.time() - lost_time < 4:
        #         ctrl = ctrlLast
        #         mav.SendVelFRD(ctrl[0], ctrl[1], ctrl[2], ctrl[3])
        #         continue
        #     else:
        #         is_hit = True
        # if(is_hit):
        #     # mav.SendVelFRD(0, 0, 0, 0)
        #     # mav.SendSetMode(
        #     #     PX4MavCtrl.PX4_CUSTOM_MAIN_MODE.PX4_CUSTOM_MAIN_MODE_AUTO,
        #     #     PX4MavCtrl.PX4_CUSTOM_SUB_MODE_AUTO.PX4_CUSTOM_SUB_MODE_AUTO_LAND,
        #     # )
        #     # time.sleep(1)
        #     break                                       # 检测到撞击完成，降落并退出主循环

        if((not mav.isArmed or not mav.isInOffboard) and not is_init):
            if(not is_init):
                mav.initOffboard()
                mav.SendMavArm(True)
                mav.SendPosNED(0, 0, high_st / 2, 0)
                is_init = True
            else:
                print("inOffBoard or Arm is fialed")
                # mav.initOffboard()
                # mav.SendMavArm(True)
            time.sleep(5)
    # 先检测气球是否在相机的视场内.如果没有，则飞到一定的高度，旋转搜索
        if(not is_decteted and not detected and search_time < max_search_time):  # 还没发现目标,飞行一定高度搜索
            print("not decteted")
            # 进入搜索行为时，获取一次当前坐标，在当前坐标附近搜索
            if(not read_position):
                read_position = True
                north_pre, east_pre, down_pre = mav.uavPosNED
                roll_pre, pitch_pre, yaw_pre = mav.uavAngEular
                # 若当前位置距离地面小于1米，升高至1m
                down_pre = min(down_pre, -1)
            mav.SendPosNED(north_pre, east_pre, down_pre + mul*high_st, yaw_pre + 0.2*angle_m)
            time.sleep(1)
            angle_m += 1
            north, east, down = mav.uavPosNED
            # received = mav.hasMsgDict.get("LOCAL_POSITION_NED", False)
            # print(f"收到过位置消息={received} | UE记录数={len(ue.inReqVect)} | "
            #     f"drone_pose.z={drone_pose[0][2]} | "
            #     f"PX4位置 N={north:.2f}, E={east:.2f}, D={down:.2f} m")
            print("Height:", abs(down))

            if(abs(down - down_pre - mul*high_st) < 0.05 and yaw_pre + angle_m * 0.2 > 2*pi):
                mul += 1
                angle_m = 1
                search_time += 1
                if(search_time < max_search_time):
                    print("***** Climb 1 meter *****")
                continue
        elif(not is_decteted and not detected and search_time >= max_search_time):
            print("** Target do not exist **")
            print("******* Landing.. *******")
            mav.SendVelFRD(0, 0, 0, 0)
            mav.SendSetMode(
                PX4MavCtrl.PX4_CUSTOM_MAIN_MODE.PX4_CUSTOM_MAIN_MODE_AUTO,
                PX4MavCtrl.PX4_CUSTOM_SUB_MODE_AUTO.PX4_CUSTOM_SUB_MODE_AUTO_LAND,
            )
            time.sleep(1)
            break

        else:  # 已经检测到，进入控制环节
            mul = 0
            angle_m = 1
            search_time = 0
            read_position = False

            if(is_decteted and not detected and time.time() - lost_time < 10):
                ctrl = copy.deepcopy(ctrlLast)
            elif(is_decteted and not detected and time.time() - lost_time > 10):
                mav.SendVelFRD(0, 0, 0, 0)
                time.sleep(1)
                is_decteted = False
                print("max_r:", max_r)
                if(max_r > hit_px):
                    hit_time += 1
                    print("*")
                    print("********* HIT", hit_time, "*********")
                    print("*")
                max_r = 0
                continue
            else:
                ctrl = Controller(pic_idx)
        # SendVelFRD(vx, vy, vz, yawrate)
        mav.SendVelFRD(ctrl[0], ctrl[1], ctrl[2], ctrl[3])
    else:
        # ctrl = [0, 0, 0, 0]
        ctrl = copy.deepcopy(ctrlLast)
        # pass
    # 得到气球中心在图像的中的位姿，然后调整飞机自身位姿，向气球靠拢，一边飞行，一边调整位姿
    # print("ctrl: ", ctrl)
    # mav.SendVelFRD(ctrl[0], ctrl[1], ctrl[2], ctrl[3])
    # 当飞机与气球靠的很近的时候，气球完全遮挡住了相机(由于气球是非标准球形等原因，可能半遮住，这时候还需要调整姿态)，保持当前姿态向前飞行

    if(hit_time == 5):
        hit_time = 0
        print("*")
        print("*")
        print("*** Balloon destroyed ***")
        print("*")
        print("*")
        ue.sendUE4Destroy(110)

    # 主循环结束前，复制ctrl至ctrlLast
    ctrlLast = copy.deepcopy(ctrl)
    
    # ctrlNow = ctrl
    # ctrl = sat(ctrlNow, 5)
    # # add a inertial component here to restrain the speed variation rate
    # if ctrl[0]-ctrlLast[0] > 0.5:
    #     ctrl[0] = ctrlLast[0]+0.05
    # elif ctrl[0]-ctrlLast[0] < -0.5:
    #     ctrl[0] = ctrlLast[0]-0.05
    # if ctrl[1]-ctrlLast[1] > 0.5:
    #     ctrl[1] = ctrlLast[1]+0.05
    # elif ctrl[1]-ctrlLast[1] < -0.5:
    #     ctrl[1] = ctrlLast[1]-0.05
    # ctrlLast = ctrl
    # if control signals is obtained, send to Pixhawk
