# YOLO训练过程

## 0、一键脚本（推荐）

`TrainBalloon.bat`（双击即可）会调用同目录的 `TrainBalloon.ps1`，自动完成：
环境检查（Python 3.11 → `.venv` → PyTorch/ultralytics/YOLOv5 依赖 → `yolov5s.pt`）→
缺什么装什么 → 检查 `balloon_dataset` 并生成 train/val 列表 → 生成 `data.yaml` →
自动选 GPU/CPU 启动训练 → 训练完在 `balloon_test_01` 上验证。

**两点前提：**

- `get_dataset.py` 依赖 RflySim 提供的 `VisionCaptureApi` / `UE4CtrlAPI`（默认在 `C:\PX4PSP\Python38`），
  运行时必须已经打开 RflySim3D；没有仿真环境只能用示例数据或自带数据集训练。
- 本仓库**不包含** 1605 张训练集 `balloon_dataset/`（体积大）。请先运行 `get_dataset.py` 采集，
  或用 `-Dataset` 指向已有数据集，例如：
  `.\TrainBalloon.ps1 -Dataset "D:\datasets\balloon_dataset"`（绝对路径或相对本目录的路径均可）。
  `balloon_test_01/` 若不存在，训练后的验证步骤会自动跳过（不影响训练本身）。

```powershell
.\TrainBalloon.bat                          # 默认 50 epoch，输出 runs\rfly_balloon_v5s
.\TrainBalloon.ps1 -Epochs 100 -RunName my_run
.\TrainBalloon.ps1 -SkipInstall             # 环境已就绪，只做检查并训练
.\TrainBalloon.ps1 -Dataset balloon_dataset # 指定别的数据集目录
```

下面是脚本对应的手工步骤，便于排错或自定义。

## 1、环境准备

检查 `Python 3.11`

```PowerShell
py -3.11 --version
```

若没有输出，安装 `Python 3.11`

```PowerShell
winget install --exact --id Python.Python.3.11 --scope user
```

在工作目录中创建虚拟环境

```PowerShell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

安装 PyTorch

```PowerShell
.\.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu132
```

安装 ultralytics

```PowerShell
.\.venv\Scripts\python.exe -m pip install ultralytics
```

将模型 `yolov5s.pt` 放在工作目录下

获取原版 YOLOv5 训练代码

```PowerShell
git clone --depth 1 https://github.com/ultralytics/yolov5.git yolov5
.\.venv\Scripts\python.exe -m pip install -r .\yolov5\requirements.txt
```

## 2、采集数据与生成列表

用 `get_dataset.py` 采集数据，输出目录固定为当前目录下的 `balloon_dataset`
（`balloon_dataset/images` + `balloon_dataset/labels`）。重复运行时，脚本会询问是否清空重建，
选择继续则在已有样本后接着编号追加。

生成训练所需的文件列表（9:1 划分，固定随机种子，可重复）：

```PowerShell
.\.venv\Scripts\python.exe .\maketxt.py
```

会在 `balloon_dataset/ImageSets` 和 `balloon_dataset/data` 下生成 `train.txt` / `val.txt`。

## 3、创建 data.yaml 并训练

```powershell
# 用当前目录下的 balloon_dataset 生成（换机器、换盘符都不用改脚本）
$ds = ((Resolve-Path .\balloon_dataset).Path) -replace '\\','/'
@"
path: $ds
train: data/train.txt
val: data/val.txt
names:
  0: balloon
"@ | Set-Content -Encoding ascii .\data.yaml
```

```powershell
$weights = (Resolve-Path .\yolov5s.pt).Path
$data = (Resolve-Path .\data.yaml).Path
$project = Join-Path $PWD.Path 'runs'

.\.venv\Scripts\python.exe .\yolov5\train.py `
    --weights "$weights" `
    --data "$data" `
    --epochs 50 `
    --imgsz 640 `
    --batch-size 8 `
    --device 0 `
    --workers 0 `
    --project "$project" `
    --name rfly_balloon_v5s `
    --exist-ok
```

> `--workers 0` 在 Windows 上更稳；`--exist-ok` 让重跑固定写到 `runs\rfly_balloon_v5s`，
> 不会生成 `rfly_balloon_v5s2`、`rfly_balloon_v5s3`。

## 4、验证训练结果

```Powershell
.\.venv\Scripts\python.exe .\yolov5\detect.py `
    --weights .\runs\rfly_balloon_v5s\weights\best.pt `
    --source .\balloon_test_01\images `
    --imgsz 640 `
    --conf-thres 0.25 `
    --device 0 `
    --save-txt `
    --save-conf `
    --project . `
    --name output_test_01 `
    --exist-ok
```

## 5、把新权重用到 RflySim 例程时的注意事项

- 新权重由当前 YOLOv5 训练，checkpoint 里的类名是 `models.yolo.DetectionModel`；
  配套例程 `ShootBallBaseOnYolo\models\yolo.py` 已加别名 `DetectionModel = Model`，可直接加载。
- 新模型的框比旧权重小（更贴近真实气球像素），`ShootBall3.py` 里的撞上阈值 `hit_px`
  与置信度门限 `conf_thres` 已按新模型重标，换权重后如命中时机不对，优先调这两个常量。
