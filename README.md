# RflySim 无人机视觉目标检测与视觉伺服撞击

基于 **RflySim（PX4 SITL + UE4）** 的无人机视觉闭环实验：机载相机实时检测场景中的红色气球，用 **YOLOv5s** 输出像素误差，再由视觉伺服律生成机体速度指令，控制四旋翼对准、逼近并撞毁气球。项目同时包含**数据采集与自动标注 → YOLOv5 训练 → 权重部署 → 闭环验证**的完整链路。

![趋近过程](docs/demo_approach.jpg)

> 一次完整趋近：远距离检测 → 对准 → 逼近 → 撞上（第 4 帧为相机被气球遮挡前的画面）。

---

## 1. 仓库结构

```
rflysim-yolo-vision-servo/
├── ShootBallBaseOnYolo/          运行工程（仿真 + 视觉伺服）
│   ├── ShootBall3.py             主程序：取图、检测、控制、搜索、命中计数
│   ├── detect_ball.py            YOLOv5 推理封装（letterbox / NMS / 坐标还原）
│   ├── models/ utils/            精简后的 YOLOv5 网络与工具模块
│   ├── best.pt                   自训练气球权重（v7 checkpoint，单类 balloon）
│   ├── Config.json               相机配置：640×480、FOV 90°、共享内存、30 Hz
│   ├── ShootBall3SITL.bat        一键启动 SITL 仿真（管理员）
│   └── README.md                 ← 运行说明、参数、运行现象、常见问题
│
├── GenVisionDataSet/             数据与训练工程
│   ├── get_dataset.py            仿真中自动采集 + HSV 自动标注
│   ├── maketxt.py                生成 train/val 列表（9:1，固定种子）
│   ├── TrainBalloon.ps1/.bat     一键训练：装环境 → 训练 → 验证
│   ├── balloon_test_01/          独立测试集（24 正 / 48 负）
│   ├── rfly_balloon_v5s/         训练结果（权重、曲线、results.csv）
│   └── README.md                 ← 数据采集、训练、评估、换权重说明
│
└── docs/                         本 README 使用的图片
```

## 2. 两个子项目入口

| 子项目 | 内容 | 入口文档 |
|---|---|---|
| **ShootBallBaseOnYolo** | 在 RflySim 中跑通“YOLO 检测 + 视觉伺服撞气球”：相机取图、检测封装、分段对准/遮挡保持控制、丢失目标后的螺旋搜索、5 次命中销毁气球 | [ShootBallBaseOnYolo/README.md](ShootBallBaseOnYolo/README.md) |
| **GenVisionDataSet** | 用仿真环境“全知”特性自动生成气球数据集（1605 张），训练 YOLOv5s 并评估；提供一键训练脚本 | [GenVisionDataSet/README.md](GenVisionDataSet/README.md) |

## 3. 快速开始

**A. 只想看运行效果**（需要已安装 RflySim）

1. 右键 `ShootBallBaseOnYolo/ShootBall3SITL.bat` → 以管理员身份运行，等待 CopterSim 与 RflySim3D 加载完成；
2. 双击 `ShootBallBaseOnYolo/Python38Run.bat` 打开 RflySim 的 Python 3.8 命令行；
3. 在该命令行中执行 `python ShootBall3.py`，观察 OpenCV `detect` 窗口中的检测框与控制台输出。

**B. 想重新训练权重**（需要 RflySim + Python 3.11）

```powershell
cd GenVisionDataSet
python get_dataset.py          # 启动仿真后采集，输出 balloon_dataset/
.\TrainBalloon.bat            # 自动装环境、训练、在 balloon_test_01 上验证
```

训练完成后把 `GenVisionDataSet\rfly_balloon_v5s\weights\best.pt` 覆盖到 `ShootBallBaseOnYolo\best.pt`；由于新权重框的尺度与旧权重不同，请按子目录 README 重新标定 `conf_thres` 与 `hit_px`。

## 4. 系统组成与数据流

![系统结构](docs/system_arch.png)

- **仿真层**：CopterSim 运行 PX4 SITL，RflySim3D 渲染场景并维护每个物体的真值位姿；
- **感知层**：`VisionCaptureApi` 以共享内存零拷贝取 640×480 图像，`detect_ball.py` 完成 letterbox、前向推理、NMS 与坐标还原；
- **控制层**：以检测框中心与画面中心的像素误差 `ex, ey` 为输入，分三段控制——`|ey|>30` 先调高度、`|ex|>30` 再调偏航、进入 ±30 px 后以 0.5 m/s 前飞并做小幅修正；
- **执行层**：`SendVelFRD` 下发 FRD 速度指令，PX4 位置/速度环跟踪，形成“相机—检测—控制—机体”的闭环。

控制增益按“延迟 × 采样率”约束整定：`K_yawrate = 0.00375`、`K_z = 0.004`，在 100 ms 延迟、30 Hz 采样下稳定且无明显超调；增益再大（≥0.04）会因相位滞后发散。

## 5. 实验结果

| 指标 | 结果 |
|---|---|
| 训练数据 | 1605 张（自动标注），9:1 划分，YOLOv5s / 50 epoch / 640 |
| 验证集 | Precision 0.9997、Recall 1.000、**mAP@0.5 = 0.995**、mAP@0.5:0.95 = 0.963 |
| 独立测试集 | 24/24 正样本检出，48 张负样本 0 误检（conf ≥ 0.85） |
| 新旧权重对比 | 平均 IoU 0.904（自训练）vs 0.478（官方权重，框约为真值 1.48 倍） |
| 推理耗时 | 66.5 ms/帧（CPU，约 15 FPS）；端到端延迟约 132 ms |
| 闭环效果 | 录屏 253 s 内 6 次完整趋近，5 次命中（气球被销毁），稳态像素误差 1~5 px |

![训练曲线](docs/training_curves.jpg)

![新旧权重检测框对比](docs/weight_compare.jpg)

## 6. 环境要求

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows 10/11（共享内存取图仅 Windows） |
| 仿真平台 | RflySim（默认 `C:\PX4PSP`），含 CopterSim、RflySim3D、QGroundControl |
| 运行环境 | Python **3.8**（RflySim 自带，含 opencv / numpy / torch 等） |
| 训练环境 | Python **3.11** + PyTorch(CUDA 可选) + ultralytics；由 `TrainBalloon.ps1` 自动创建 `.venv` 并安装 |

`PX4MavCtrlV4`、`VisionCaptureApi`、`UE4CtrlAPI` 由 RflySim 提供，**不在本仓库内**；没有仿真环境时，代码可作为视觉伺服流程的参考实现。

## 7. 注意事项

1. **训练集不随仓库发布**：`balloon_dataset/`（1605 张，约 162 MB）体积较大，需用 `get_dataset.py` 重新采集，或用 `-Dataset` 指向本地已有数据集；`balloon_test_01/` 已包含在仓库中。
2. **权重类名兼容**：v7 训练的 checkpoint 类名为 `DetectionModel`，例程的 `models/yolo.py` 已加 `DetectionModel = Model` 别名，可直接加载。
3. **阈值与权重强相关**：`conf_thres`、`hit_px` 是按当前 `best.pt` 的框尺度标定的（0.85 / 70 px），更换权重后需重新评估，否则会出现“撞上不计数”或“远处误触发”。
4. **许可**：`models/`、`utils/`、训练脚本依赖的 YOLOv5 代码来自 [Ultralytics YOLOv5](https://github.com/ultralytics/yolov5)（GPL-3.0）；仿真接口与例程结构来自 RflySim 官方教程，仅供学习与课程设计使用。

## 8. 致谢

- RflySim 仿真平台与实验教程（北京航空航天大学 RflySim 团队）
- Ultralytics YOLOv5
- 实验过程中使用的草地场景与气球模型均来自 RflySim 官方例程
