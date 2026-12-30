# 视频转 Live 图

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows)
![License](https://img.shields.io/badge/License-Apache--2.0-green)

在 Windows 上将视频转换为动态照片。导入一个或多个视频，逐帧选好封面，选择一个或多个目标设备，即可生成 iPhone Live Photo、标准 Android Motion Photo、vivo/iQOO OriginOS 动态照片或 Windows 通用封面和视频。

![视频转 Live 图预览剪辑界面](docs/assets/application.png)

[查看深色模式下的批量列表](docs/assets/batch-dark.png)

## 核心特性

- **按设备选择输出**：可同时选择多个设备，成品中不会混入未选择平台的文件。
- **可视化剪辑**　当前片段默认带原声循环播放，可单独切换预览静音。拖动缩略图时间轴选择封面，或按输出帧率逐帧微调。
- **批量制作**　支持多视频导入和单视频多片段，最多同时处理两个片段，每段单独保存。
- **输出设置**　保留原分辨率或限制到 1080p、720p。可选 CPU、自动硬件加速、NVIDIA NVENC、Intel QSV 或 AMD AMF。
- **六十进制时间**：开始、时长和封面显示为 `00:03.00`，长视频自动显示小时。
- **中文图形界面**：拖入视频，选择片段、设备和保存位置即可。
- **完全本地处理**：不上传视频，不依赖云服务。
- **保留声音**：默认输出 H.264/AAC，也可选择静音。
- **安全输出**：新建带时间戳的成品目录，不覆盖原文件。
- **自动校验**　保存前检查所选设备的动态照片结构和配对标识。

## 平台兼容性

| 平台 | 输出文件 | 预期使用方式 |
|---|---|---|
| iPhone / iPad | 同名 JPG + MOV | 使用支持配对资源的照片导入工具导入为 Live Photo |
| 标准 Android | 以 MP.jpg 结尾的单文件 | 复制到 DCIM/Camera，用 Google Photos 或兼容相册打开 |
| vivo / iQOO | 同名 IMG_*.jpg + IMG_*.mp4 | 两个文件一起复制到 DCIM/Camera，使用 OriginOS 相册 |
| Windows | 普通 JPG + H.264/AAC MP4 | “照片”查看封面，“媒体播放器”播放视频 |

不同平台没有统一的动态照片容器，所以程序会按你的设备选择生成相应文件，而不是伪装成单个万能文件。详细传输方法与限制见 [兼容性说明](docs/COMPATIBILITY.md)。

## 下载与使用

普通用户建议从 [GitHub Releases](../../releases/latest) 下载最新 Windows ZIP：

1. 解压完整 ZIP，不能只复制其中的 EXE。
2. 双击“视频转Live图.exe”。
3. 将视频拖入预览区，或点击“打开视频”。可以多选，重新打开会替换当前列表。
4. 在片段列表选中要编辑的片段，拖动“片段起点”或使用 `00:03.00` 格式输入时间。片段时长范围为 1～5 秒。
5. 点击画面或播放键循环预览，暂停时选中当前帧。拖动缩略图时间轴或点击播放键两侧的逐帧按钮微调封面。在预览区、片段列表和滑块上也可以按空格键播放或暂停。
6. 如需从当前视频再截一段，点击“添加片段”。勾选至少一种设备，确认保存目录后点击底部生成按钮。

**预览和导出声音可以分别控制。** 有音轨的视频默认播放原声，点击画面下方的扬声器可在“原声”和“已静音”之间切换。应用会记住上次预览的静音选择。要去掉成品声音，打开导出设置里的“静音导出”。

顶部可切换“预览剪辑”和“批量列表”，右上角可选择跟随系统、浅色或深色主题。应用会在本机记住设备、目录、画质、分辨率、编码器、并行任务、主题和布局。

默认使用 CPU 和原分辨率。处理 4K 视频时可选择“最高 1080p”节省时间和成品空间，横竖视频都会保持比例，小视频不会放大。自动硬件加速依次尝试 NVENC、QSV、AMF，硬件不可用时回退 CPU。不同编码器的画质和文件大小会有差异。

自动并行在至少 8 个逻辑处理器且所有素材均不超过 2560 × 1440 的像素数时使用双任务，其余情况使用单任务。取消或失败后，已保存的片段会保留，可通过“详情”查看对应目录。

每个片段都有独立的成品目录，里面只有所选设备需要的照片和视频。

## 成品文件说明

以下示例对应单片段“假期.mp4”。多片段导出会在普通文件名中加入片段序号，vivo/iQOO 的配对文件使用批次内唯一的相机时间名。

| 文件 | 用途 |
|---|---|
| 假期.jpg + 假期.mov | Apple Live Photo 配对 |
| 假期MP.jpg | Android Motion Photo 1.0 单文件 |
| IMG_日期_时间.jpg + 同名 MP4 | vivo/iQOO OriginOS 配对 |
| 假期_Windows封面.jpg | Windows 静态封面 |
| 假期_Windows.mp4 | Windows/安卓通用动态内容 |

配对文件不能只传其中一个，也不能修改为不同的主文件名。微信、QQ 等聊天软件可能压缩图片或丢失元数据，不适合传输原始动态照片。

## 从源码运行

要求 Windows 和 Python 3.10 或更高版本。

最简单的方法：

1. 双击“安装依赖.bat”。
2. 安装完成后双击“启动程序.bat”。

PowerShell 用户可以执行：

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m livephoto
~~~

命令行转换：

~~~powershell
.\.venv\Scripts\python.exe -m livephoto convert "输入.mp4" --output "成品目录"
~~~

只生成 vivo/iQOO 与 Windows 文件：

~~~powershell
.\.venv\Scripts\python.exe -m livephoto convert "输入.mp4" --output "成品目录" --target vivo --target windows
~~~

`--json` 在终端返回成品目录、媒体文件路径列表和实际编码器。

`--target` 可重复使用，可选值为 `iphone`、`android`、`vivo`、`windows`；省略时为了兼容旧版命令行用法，仍生成全部目标。

可以通过 `--resolution original|1080p|720p` 和 `--encoder cpu|auto|nvenc|qsv|amf` 指定输出参数。例如运行以下命令生成最高 1080p 的 Android 动态照片。

~~~powershell
.\.venv\Scripts\python.exe -m livephoto convert "输入.mp4" --output "成品目录" --target android --resolution 1080p --encoder auto
~~~

## 测试与构建

~~~powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q
.\build_windows.ps1
~~~

程序目录为 `dist/视频转Live图`，构建脚本同时生成 `dist/video-to-live-photo-Windows-v0.4.2.zip`。完整开发、验证和发布流程见 [开发指南](docs/DEVELOPMENT.md)。

## 项目架构

~~~text
livephoto/
├── core/       跨平台封装、FFmpeg 转码、探测与输出流水线
├── ui/         PySide6 图形界面与后台任务
├── cli.py      命令行入口
└── app.py      桌面程序入口

scripts/        校验、截图与测试视频工具
tests/          单元、流水线和 UI 测试
docs/           架构、兼容性与开发文档
~~~

架构和数据流详见 [架构说明](docs/ARCHITECTURE.md)。

## 学习资料

如果你只掌握少量 Python 基础，可以阅读 [项目源码详解与 Git/GitHub 初学者教程](docs/PROJECT_CODE_AND_GIT_GUIDE.md)。该报告按一次转换的调用链逐个解释源码、测试、打包和 CI，并系统介绍 Git 日常命令、分支、撤销、发布与本项目练习。

## 已知限制

- Android 厂商相册对 Motion Photo 的支持并不一致。
- vivo/iQOO 格式属于厂商私有实现，目前基于 iQOO Neo8 Pro 原生样本适配。
- Apple Live Photo 是否被识别，也取决于导入工具是否保留配对关系和元数据。
- Windows 没有统一识别 Apple/Android 动态照片的机制，因此提供普通 JPG 和 MP4。
- 程序不负责把文件直接写入手机相册。

## 作者与许可

作者：**杨振**

本项目采用 [Apache License 2.0](LICENSE)。允许使用、修改和商用，但再分发时必须遵守许可证并保留适用的版权、许可和 [NOTICE](NOTICE) 署名信息。

第三方组件及其许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。欢迎阅读 [贡献指南](CONTRIBUTING.md) 后提交改进。
