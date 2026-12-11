<#
.SYNOPSIS
    RflySim 气球数据集 YOLOv5 一键训练脚本（由 YOLO训练过程.md 整理）。

.DESCRIPTION
    依次完成：
      1. 环境检查：py -3.11 / .venv / PyTorch(CUDA) / ultralytics / YOLOv5 代码 / yolov5s.pt
      2. 缺什么装什么（-SkipInstall 可跳过全部 pip 安装）
      3. 数据集检查：balloon_dataset，必要时自动运行 maketxt.py 生成 train/val 列表
      4. 生成 data.yaml 并启动 train.py
      5. 训练完自动在 balloon_test_01 上跑 detect.py 验证（-NoValidate 可跳过）

.NOTES
    v2（2026-12-11）：修复 PowerShell 5.1 下“探测包是否已安装”时脚本直接退出的问题。
    PS 5.1 在 $ErrorActionPreference = 'Stop' 时，会把原生命令写入 stderr 的任何内容
    （import 失败的 traceback、pip 的告警、tqdm 进度条）当成终止性错误抛出，于是
    `python -c "import torch"` 在没装 torch 的新虚拟环境里刚执行就把整个脚本带崩。
    本版改为全局 'Continue'，外部命令统一走 Invoke-Native / Invoke-Py / Invoke-Pip，
    由退出码显式判断成败；已用 PowerShell 5.1 复测：缺 torch 时能正常进入安装流程。

.EXAMPLE
    .\TrainBalloon.bat                    # 双击或命令行直接跑，默认 50 epoch
    .\TrainBalloon.ps1 -Epochs 100 -RunName my_run
    .\TrainBalloon.ps1 -SkipInstall       # 环境已就绪，只做检查并训练
#>
[CmdletBinding()]
param(
    [int]$Epochs = 50,
    [int]$BatchSize = 8,
    [int]$Imgsz = 640,
    [string]$Device = '',                       # 留空自动判断：有 CUDA 用 0，否则用 cpu
    [string]$RunName = 'rfly_balloon_v5s',
    [switch]$SkipInstall,                       # 跳过 pip 安装
    [switch]$NoValidate,                        # 训练后不做验证
    [string]$Dataset = 'balloon_dataset'        # 数据集目录名（相对本目录）或绝对路径
)

# 关键：PowerShell 5.1 在 $ErrorActionPreference = 'Stop' 时，会把原生命令写入
# stderr 的任何内容（import 失败的 traceback、pip 告警、tqdm 进度条）当作终止性
# 错误抛出，导致“探测某个包是否已安装”时脚本直接退出。这里统一用 'Continue'，
# 所有外部命令的成败都由退出码显式判断（见 Invoke-Native / Invoke-Py / Invoke-Pip）。
$ErrorActionPreference = 'Continue'
$Root = $PSScriptRoot
Set-Location $Root

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Write-Ok([string]$Message) {
    Write-Host "    [OK] $Message" -ForegroundColor Green
}

function Fail([string]$Message) {
    Write-Host ""
    Write-Host "[错误] $Message" -ForegroundColor Red
    exit 1
}

# ---------------------------------------------------------------- 外部程序封装
# 说明：脚本全局使用 $ErrorActionPreference = 'Continue'，以下函数只负责执行并
# 记录退出码；调用方用 if ($script:LastNativeExit -ne 0) 显式判断成败。

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$Arguments = @(),
        [switch]$Quiet
    )
    if ($Quiet) {
        & $Exe @Arguments 2>&1 | Out-Null
    } else {
        & $Exe @Arguments
    }
    $script:LastNativeExit = $LASTEXITCODE
    return $script:LastNativeExit
}

# 用当前虚拟环境的 python 执行一小段代码，只取 stdout（stderr 丢弃）
function Invoke-Py {
    param([Parameter(Mandatory = $true)][string]$Code)
    $out = & $script:VenvPy -c $Code 2>$null
    $script:LastPyExit = $LASTEXITCODE
    if ($null -eq $out) { return '' }
    return (($out | Out-String).Trim())
}

function Test-Module([string]$Module) {
    if (-not (Test-Path $script:VenvPy)) { return $false }
    $null = Invoke-Py "import $Module"
    return ($script:LastPyExit -eq 0)
}

function Invoke-Pip {
    param([Parameter(Mandatory = $true)][string[]]$PipArgs)
    return (Invoke-Native -Exe $script:VenvPy -Arguments (@('-m', 'pip') + $PipArgs))
}

Write-Host "==============================================" -ForegroundColor Yellow
Write-Host " RflySim 气球数据集 YOLOv5 训练" -ForegroundColor Yellow
Write-Host " 工作目录：$Root" -ForegroundColor Yellow
Write-Host "==============================================" -ForegroundColor Yellow

# ---------------------------------------------------------------- 1. Python 3.11
Write-Step "检查 Python 3.11"

$hasPy311 = $false
$null = Invoke-Native -Exe 'cmd' -Arguments @('/c', 'py -3.11 --version') -Quiet
if ($script:LastNativeExit -eq 0) {
    $hasPy311 = $true
    Write-Ok 'Python 3.11'
}
if (-not $hasPy311 -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "    未找到 Python 3.11，尝试用 winget 安装 ..." -ForegroundColor Yellow
    $null = Invoke-Native -Exe 'winget' -Arguments @('install', '--exact', '--id', 'Python.Python.3.11',
        '--scope', 'user', '--accept-source-agreements', '--accept-package-agreements')
    $null = Invoke-Native -Exe 'cmd' -Arguments @('/c', 'py -3.11 --version') -Quiet
    if ($script:LastNativeExit -eq 0) { $hasPy311 = $true; Write-Ok 'Python 3.11' }
}
if (-not $hasPy311) {
    Fail "Python 3.11 不可用。请手动执行：winget install --exact --id Python.Python.3.11 --scope user，然后重开终端再运行本脚本。"
}

# ---------------------------------------------------------------- 2. 虚拟环境
Write-Step "检查虚拟环境 .venv"

$VenvPy = Join-Path $Root '.venv\Scripts\python.exe'
$script:VenvPy = $VenvPy
if (-not (Test-Path $VenvPy)) {
    Write-Host "    未找到 .venv，用 Python 3.11 创建 ..." -ForegroundColor Yellow
    $null = Invoke-Native -Exe 'py' -Arguments @('-3.11', '-m', 'venv', '.venv')
    if ($script:LastNativeExit -ne 0 -or -not (Test-Path $VenvPy)) {
        Fail "创建 .venv 失败（退出码 $($script:LastNativeExit)）。"
    }
}
$venvVersion = Invoke-Py "import sys; print(sys.version.split()[0])"
if ($script:LastPyExit -ne 0 -or [string]::IsNullOrWhiteSpace($venvVersion)) {
    Fail "虚拟环境里的 python 无法运行：$VenvPy（可删除 .venv 目录后重试）。"
}
Write-Ok "Python $venvVersion ($VenvPy)"

# ---------------------------------------------------------------- 3. 依赖安装
if ($SkipInstall) {
    Write-Step "跳过依赖安装（-SkipInstall）"
} else {
    Write-Step "检查依赖（PyTorch / ultralytics / YOLOv5 requirements）"

    $null = Invoke-Pip @('install', '--upgrade', 'pip', 'setuptools', 'wheel', '--quiet')
    Write-Ok "pip 已是最新"

    if (-not (Test-Module 'torch') -or -not (Test-Module 'torchvision')) {
        Write-Host "    安装 PyTorch (CUDA 13.2) ..." -ForegroundColor Yellow
        $rc = Invoke-Pip @('install', 'torch', 'torchvision', '--index-url', 'https://download.pytorch.org/whl/cu132')
        if ($rc -ne 0) {
            Write-Host "    CUDA 13.2 源安装失败，回退到默认源 ..." -ForegroundColor Yellow
            $rc = Invoke-Pip @('install', 'torch', 'torchvision')
            if ($rc -ne 0) { Fail "PyTorch 安装失败。" }
        }
    }
    $torchVer = Invoke-Py "import torch; print(torch.__version__)"
    $cudaOk = Invoke-Py "import torch; print(torch.cuda.is_available())"
    Write-Ok "torch $torchVer，CUDA 可用：$cudaOk"

    if (-not (Test-Module 'ultralytics')) {
        Write-Host "    安装 ultralytics ..." -ForegroundColor Yellow
        $rc = Invoke-Pip @('install', 'ultralytics')
        if ($rc -ne 0) { Fail "ultralytics 安装失败。" }
    }
    Write-Ok "ultralytics 就绪"

    $missing = @()
    foreach ($m in 'yaml', 'tqdm', 'matplotlib', 'seaborn', 'requests', 'psutil', 'thop', 'pandas', 'cv2') {
        if (-not (Test-Module $m)) { $missing += $m }
    }
    if ($missing.Count -gt 0) {
        Write-Host "    YOLOv5 缺少依赖：$($missing -join ', ')，安装 requirements.txt ..." -ForegroundColor Yellow
        $rc = Invoke-Pip @('install', '-r', (Join-Path $Root 'yolov5\requirements.txt'))
        if ($rc -ne 0) { Fail "YOLOv5 requirements 安装失败。" }
        Write-Ok "requirements.txt 已安装"
    }
    Write-Ok "YOLOv5 运行依赖齐全"
}

# ---------------------------------------------------------------- 4. YOLOv5 代码与权重
Write-Step "检查 YOLOv5 训练代码与预训练权重"

$YoloDir = Join-Path $Root 'yolov5'
if (-not (Test-Path (Join-Path $YoloDir 'train.py'))) {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Fail "缺少 yolov5 目录，且未安装 git（用于 git clone）。" }
    Write-Host "    克隆 YOLOv5 ..." -ForegroundColor Yellow
    $null = Invoke-Native -Exe 'git' -Arguments @('clone', '--depth', '1', 'https://github.com/ultralytics/yolov5.git', 'yolov5')
    if ($script:LastNativeExit -ne 0 -or -not (Test-Path (Join-Path $YoloDir 'train.py'))) { Fail "git clone YOLOv5 失败。" }
}
Write-Ok "YOLOv5 代码：$YoloDir"

$Weights = Join-Path $Root 'yolov5s.pt'
if (-not (Test-Path $Weights)) {
    Write-Host "    未找到 yolov5s.pt，正在下载 ..." -ForegroundColor Yellow
    $url = 'https://github.com/ultralytics/yolov5/releases/download/v7.0/yolov5s.pt'
    try {
        Invoke-WebRequest -Uri $url -OutFile $Weights -UseBasicParsing
    } catch {
        Fail "yolov5s.pt 下载失败：$($_.Exception.Message)。请手动放到 $Root。"
    }
}
Write-Ok "预训练权重：$Weights"

# ---------------------------------------------------------------- 5. 数据集与列表
Write-Step "检查数据集 $Dataset"

$Dataset = if ([System.IO.Path]::IsPathRooted($Dataset)) { $Dataset } else { Join-Path $Root $Dataset }
$LabelsDir = Join-Path $Dataset 'labels'
if (-not (Test-Path $LabelsDir)) {
    Fail "找不到 $LabelsDir。请先运行 get_dataset.py（需要 RflySim 仿真环境）采集数据。"
}
$labelCount = @(Get-ChildItem $LabelsDir -Filter *.txt -ErrorAction SilentlyContinue).Count
if ($labelCount -lt 2) { Fail "balloon_dataset/labels 中只有 $labelCount 个标注，至少需要 2 个样本。" }
Write-Ok "标注样本：$labelCount 个"

$TrainList = Join-Path $Dataset 'data\train.txt'
$ValList = Join-Path $Dataset 'data\val.txt'

# 每次都重新生成列表：maketxt 使用固定随机种子，结果稳定；同时避免沿用旧路径
# （数据集目录改名/换机器后，旧列表里的绝对路径会失效，训练会报 "No labels found"）。
Write-Host "    运行 maketxt.py 生成 train/val 列表 ..." -ForegroundColor Yellow
$null = Invoke-Native -Exe $VenvPy -Arguments @((Join-Path $Root 'maketxt.py'), $Dataset)
if ($script:LastNativeExit -ne 0) { Fail "maketxt.py 执行失败（退出码 $($script:LastNativeExit)）。" }

# 列表变了，旧的缓存文件必须清掉，否则 YOLOv5 会读到过期缓存
foreach ($cache in @((Join-Path $Dataset 'labels.cache'),
                      (Join-Path $Dataset 'data\train.cache'),
                      (Join-Path $Dataset 'data\val.cache'))) {
    if (Test-Path $cache) { Remove-Item $cache -Force -ErrorAction SilentlyContinue }
}
Write-Ok "train/val 列表：$TrainList / $ValList"

# ---------------------------------------------------------------- 6. data.yaml
Write-Step "生成 data.yaml"

$yamlLines = @(
    'path: ' + ($Dataset -replace '\\', '/')
    'train: data/train.txt'
    'val: data/val.txt'
    'names:'
    '  0: balloon'
)
$DataYaml = Join-Path $Root 'data.yaml'
[System.IO.File]::WriteAllText($DataYaml, ($yamlLines -join "`n") + "`n", (New-Object System.Text.UTF8Encoding($false)))
Write-Ok "data.yaml -> $DataYaml"

# ---------------------------------------------------------------- 7. 设备
if ([string]::IsNullOrWhiteSpace($Device)) {
    $cuda = Invoke-Py "import torch; print(1 if torch.cuda.is_available() else 0)"
    if ($cuda -eq '1') {
        $Device = '0'
        $gpu = Invoke-Py "import torch; print(torch.cuda.get_device_name(0))"
        Write-Ok "检测到 CUDA，使用 GPU：$gpu"
    } else {
        $Device = 'cpu'
        Write-Host "    未检测到 CUDA，使用 CPU（训练会慢很多）" -ForegroundColor Yellow
    }
}

# ---------------------------------------------------------------- 8. 训练
$Project = Join-Path $Root 'runs'
Write-Step "开始训练"

$trainArgs = @(
    (Join-Path $YoloDir 'train.py')
    '--weights', $Weights
    '--data', $DataYaml
    '--epochs', $Epochs
    '--imgsz', $Imgsz
    '--batch-size', $BatchSize
    '--device', $Device
    '--workers', '0'                       # Windows 上多进程 DataLoader 容易卡死，固定 0
    '--project', $Project
    '--name', $RunName
    '--exist-ok'                            # 固定输出到 runs\<RunName>，重跑不再生成 smoke_test2/3
)
Write-Host "    $VenvPy $($trainArgs -join ' ')" -ForegroundColor DarkGray
$null = Invoke-Native -Exe $VenvPy -Arguments $trainArgs
if ($script:LastNativeExit -ne 0) { Fail "训练失败，退出码 $($script:LastNativeExit)。" }

$Best = Join-Path $Project "$RunName\weights\best.pt"
if (-not (Test-Path $Best)) { Fail "训练结束但没找到 $Best。" }
Write-Ok "训练完成：$Best"

# ---------------------------------------------------------------- 9. 验证
if (-not $NoValidate) {
    $TestImages = Join-Path $Root 'balloon_test_01\images'
    if (Test-Path $TestImages) {
        Write-Step "在 balloon_test_01 上验证"
        $null = Invoke-Native -Exe $VenvPy -Arguments @(
            (Join-Path $YoloDir 'detect.py'),
            '--weights', $Best,
            '--source', $TestImages,
            '--imgsz', $Imgsz,
            '--conf-thres', '0.25',
            '--device', $Device,
            '--save-txt',
            '--save-conf',
            '--project', $Root,
            '--name', 'output_test_01',
            '--exist-ok'
        )
        if ($script:LastNativeExit -ne 0) {
            Write-Host "    验证脚本返回 $($script:LastNativeExit)（训练结果不受影响）" -ForegroundColor Yellow
        } else {
            Write-Ok "验证结果：$(Join-Path $Root 'output_test_01')"
        }
    } else {
        Write-Host "    未找到 balloon_test_01\images，跳过验证" -ForegroundColor Yellow
    }
}

# ---------------------------------------------------------------- 10. 结束
Write-Host ""
Write-Host "==============================================" -ForegroundColor Green
Write-Host " 全部完成" -ForegroundColor Green
Write-Host " 最佳权重：$Best" -ForegroundColor Green
Write-Host " 替换到例程时注意：" -ForegroundColor Green
Write-Host "   1) 新权重是 v7 格式（类名 DetectionModel），旧例程需加别名（models\yolo.py 已加）" -ForegroundColor Green
Write-Host "   2) 框尺寸与旧权重不同，撞上阈值/置信度阈值可能需要按新模型重标" -ForegroundColor Green
Write-Host "==============================================" -ForegroundColor Green
