# RflySim 气球检测与视觉伺服撞击（YOLOv5 + PX4 SITL）

在 RflySim 仿真平台中，用机载相机实时检测场景里的红色气球，并根据“像素误差 → 机体速度指令”的视觉伺服律控制四旋翼对准、逼近、撞毁气球。检测器使用自训练的 YOLOv5s 权重 `best.pt`（单类 `balloon`）。

> 本项目是实验的完整可运行版本：包含相机取图、YOLOv5 推理封装、视觉伺服控制器、丢失目标后的螺旋搜索与命中计数。

---

## 1. 运行能看到什么

启动脚本后会同时出现四个窗口：**CopterSim**（飞控 SITL 进程）、**RflySim3D UE4**（三维场景）、**QGroundControl**（可选，监视状态）、以及 Python 程序弹出的 **OpenCV 窗口 `detect`**。

一个完整过程大致如下：

1. **初始化（约 5–8 s）**
   - 控制台先打印 YOLOv5 的模型结构摘要，例如 `Model Summary: 157 layers, 7012822 parameters, 0 gradients, 15.8 GFLOPs`，说明 `best.pt` 加载成功。
   - RflySim3D 的草地场景中，无人机正前方 3 m、离地 2 m 处出现一个**红色气球**（由 `ue.sendUE4Pos(110, 501, ...)` 生成）。
   - 程序自动切 Offboard 并解锁，无人机升到约 1 m 悬停。

2. **稳定检测（持续）**
   - OpenCV 的 `detect` 窗口显示 640×480 的机载画面，气球周围出现绿色框，左上角标注 `balloon 0.9x`（置信度）。
   - 控制台**每帧**打印两行：
     ```
     cf [(0, [292, 306, 308, 341], 0.9727)]
     ex,ey:  -27.5  83.5
     ```
     `cf` 是 `[类别, [x1,y1,x2,y2], 置信度]`；`ex,ey` 是检测框中心相对画面中心的像素偏差（画面中心为 320,240）。没检测到时打印 `cf []`。

3. **视觉伺服趋近（每次约 3–9 s）**
   - 偏差较大时（`|ey|>30`）先升降对准，`|ex|>30` 再偏航对准，两者都进入 ±30 px 后开始以 **0.5 m/s 前进**，同时持续做小幅修正。
   - 画面上气球**从一个小点逐渐变大**，检测框随之变大；UE4 视角里能看到无人机一边对准一边加速靠近。
   - 当气球近到占满相机视场、检测框消失时，程序进入“遮挡保持”：继续按上一条指令前飞，最多 10 s。

4. **命中与计分**
   - 目标消失 10 s 后回看历史最大框高：超过 **70 px** 判定为一次命中，控制台打印：
     ```
     max_r: 88
     *
     ********* HIT 1 *********
     *
     ```
   - 命中后气球重新出现在前方，程序再次搜索、对准、撞击。**累计 5 次命中**时打印：
     ```
     *** Balloon destroyed ***
     ```
     UE4 场景中的气球被移除（`ue.sendUE4Destroy(110)`）。

5. **找不到目标时（搜索 → 放弃）**
   - 控制台反复打印 `not decteted` 与 `Height: 1.0x`，无人机原地每步转 0.2 rad 扫视一圈；
   - 转满一圈仍没有目标就打印 `***** Climb 1 meter *****` 升高 1 m 继续找；
   - 搜索两轮（`max_search_time=2`）仍失败则打印 `** Target do not exist **`、`******* Landing.. *******`，切换 AUTO.LAND 降落并退出。

> 备注：`detect` 窗口可能被 UE4 全屏窗口挡住，用 Alt+Tab 切到 “detect” 即可；控制台里的 `cf []` / `not decteted` 属于正常现象（搜索阶段）。

---

## 2. 环境要求

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows 10/11（共享内存取图仅 Windows 支持） |
| 仿真平台 | RflySim（默认安装在 `C:\PX4PSP`），含 CopterSim、RflySim3D、QGC |
| Python | **3.8**（RflySim 自带 `C:\PX4PSP\Python38`，内含 opencv、numpy、pymavlink、torch 等） |
| 依赖库 | `PX4MavCtrlV4`、`VisionCaptureApi`、`UE4CtrlAPI` 由 RflySim 提供，**不在本仓库内** |
| 显卡 | 可选。CPU 推理约 66 ms/帧（15 FPS），能满足 30 Hz 控制周期 |

没有安装 RflySim 时程序无法运行（缺 SDK 与仿真环境），但代码可作为视觉伺服流程的参考实现。

---

## 3. 快速开始

1. **启动仿真环境**：右键 `ShootBall3SITL.bat` → 以管理员身份运行（脚本会自动提权）。
   等待 CopterSim 窗口出现、RflySim3D 加载完 Grasslands 地图。
2. **打开 Python 环境**：双击 `Python38Run.bat`，会打开一个已把 `C:\PX4PSP\Python38` 加入 PATH 的命令行。
3. **运行主程序**：在刚才的命令行里进入本目录并执行
   ```bat
   python ShootBall3.py
   ```
4. 观察 OpenCV `detect` 窗口与控制台输出；撞毁 5 次后程序自动降落退出。按 `Ctrl+C` 可随时中断。

---

## 4. 目录结构

运行必需：

```
ShootBallBaseOnYolo/
├── ShootBall3.py            主程序：取图、检测、视觉伺服、搜索、命中计数
├── detect_ball.py           YOLOv5 推理封装（letterbox / NMS / 坐标还原）
├── best.pt                  自训练气球权重（v7 格式，单类 balloon）
├── Config.json              相机配置：640×480、FOV 90°、共享内存、30 Hz
├── ShootBall3SITL.bat       一键启动 SITL 仿真（管理员）
├── Python38Run.bat          打开带 RflySim Python 的命令行
├── models/
│   ├── __init__.py
│   ├── common.py            网络基础模块
│   ├── experimental.py      attempt_load：加载 .pt 权重
│   └── yolo.py              网络定义；含 DetectionModel = Model 兼容别名
└── utils/
    ├── datasets.py  general.py  plots.py  torch_utils.py
    ├── augmentations.py  autoanchor.py  metrics.py  downloads.py
    └── __init__.py
```

---

## 5. 关键参数

| 参数 | 取值 | 说明 |
|---|---|---|
| 相机 | 640×480，FOV 90°，30 Hz | 见 `Config.json`；共享内存零拷贝取图 |
| 控制周期 | 1/30 s | 主循环固定节拍 |
| `conf_thres` | **0.85** | 置信度门限。新权重在验证集上 0.85 时正样本 24/24 全检出、48 张负样本 0 误检 |
| `hit_px` | **70 px** | 判定“撞上”的框最小边阈值（`height//4 - 50`）。旧权重时代是 170 px |
| `K_z` | 0.003 × 640/480 = **0.004** | 垂直偏差 → 升降速度 |
| `K_yawrate` | 0.005 × 480/640 = **0.00375** | 水平偏差 → 偏航角速度 |
| `max_prop` | 0.3 | 框面积超过视野 30% 即认为足够近，全力前进 |
| 命中计数 | 5 次 | 满 5 次销毁气球 |
| 搜索策略 | 每步 0.2 rad，转满 2π 升高 1 m，最多 2 轮 | 见主循环 `search_time` / `mul` / `angle_m` |

控制器分三段（`ShootBall3.py` 中 `Controller()`）：

1. `|ey| > 30`：只调升降，先把气球拉到画面水平中线；
2. `|ex| > 30`：只调偏航，把气球拉到画面垂直中线；
3. 两者都 ≤ 30 px：`vx = 0.5 m/s` 前进，同时用 `K_z`、`K_yawrate` 做小量修正。

“先分阶段对准、再同时逼近”是为了避免高度与偏航耦合导致来回振荡；目标过近被遮挡时保持上一条速度指令而不是急停，否则会停在撞击前的最后一段。

---

## 6. 更换 / 重新训练权重

`best.pt` 是用 YOLOv5s 在自动生成的气球数据集上训练得到的（v7 checkpoint，单类 `balloon`）。若要换成自己的权重：

- **格式**：Ultralytics YOLOv5 **v7** 训练产物可直接使用。v7 的类名是 `DetectionModel`，旧版例程的 `attempt_load` 只认 `Model`，因此 `models/yolo.py` 里加了一行兼容别名：
  ```python
  DetectionModel = Model
  ```
  若不希望改代码，也可在训练时用旧版 YOLOv5 仓库导出。
- **阈值需要重标**：不同权重的框大小、置信度分布不同。新权重框更贴合目标，同样的物理距离下框更小，若沿用旧阈值会出现“已经撞上却不计数”或“远处误触发”。建议在验证集上统计框高/真值比与置信度分布后，再调整 `conf_thres` 与 `hit_px`。
- **替换步骤**：把新权重覆盖本目录 `best.pt` → 先跑一次静态图测试（见下）→ 再进仿真。

静态图自测（不启动仿真，只验证权重能加载并检出）：

```python
import cv2, detect_ball
det = detect_ball.detectapi(weights=r"E:\path\to\best.pt")
img = cv2.imread(r"E:\path\to\balloon_007.jpg")
ret, name, cnt, wh = det.detect([img])
print(ret[0][1], cnt, wh)
```

---

## 7. 常见问题

| 现象 | 排查 |
|---|---|
| 启动后 `detect` 窗口全黑 / 没有画面 | RflySim3D 未启动或地图未加载完；确认 `ShootBall3SITL.bat` 以管理员运行，且 `ue.waitForMapLoaded("Grasslands")` 能过 |
| 一直 `cf []`、`not decteted` | 气球没生成（场景 ID/PrimitiveID 110 被占用），或相机朝向不对；先单独跑 `detect_ball` 看能否在静态图上检出 |
| 报 `Can't get attribute 'DetectionModel'` | 权重与 `models/yolo.py` 不匹配，确认 `DetectionModel = Model` 别名存在 |
| 报共享内存/端口错误 | 上一次仿真未完全退出，结束所有 CopterSim / RflySim3D / python 进程后重试 |
| 无人机原地小幅打转、不前进 | 偏差一直在 ±30 px 附近抖动，可适当提高 `K_yawrate` 或检查检测框是否稳定 |
| 已经贴脸却没有 `HIT` | `hit_px` 偏大（新权重框更小），适当下调；或遮挡前检测已失效导致 `max_r` 没来得及更新 |
| 帧率明显低于 15 FPS | 关闭 QGC 与 UE4 高画质设置；`r.setres 720x405w` 已降低显示分辨率 |

---

## 8. 许可与致谢

- `models/`、`utils/`、`detect.py`、`hubconf.py` 来自 [Ultralytics YOLOv5](https://github.com/ultralytics/yolov5)（GPL-3.0），请遵循其许可。
- 仿真接口与例程结构来自 RflySim（北京航空航天大学 RflySim 团队）官方示例，仅供学习与课程设计使用。
- 数据集由仿真环境全知特性自动标注生成，训练与评估脚本见配套的 `YOLO标注数据与训练脚本` 目录。
