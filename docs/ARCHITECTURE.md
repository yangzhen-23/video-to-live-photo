# 项目架构

## 设计目标

项目把“视频处理”和“动态照片格式封装”分开：FFmpeg 使用同一组解码帧生成通用 JPEG 和 H.264/AAC MP4，Python 负责写入 Apple、Android 与 vivo/iQOO 所需的配对元数据。

UI 和 CLI 共用同一套核心流水线，避免出现“界面版与命令行版行为不一致”。

## 数据流

~~~mermaid
flowchart LR
    UI["PySide6 界面"] --> Targets["所选设备 + 一个或多个视频片段"]
    Targets --> Batch["BatchConversionWorker"]
    Batch --> Pipeline["每个片段调用一次 Converter"]
    CLI["命令行单片段"] --> Pipeline
    Pipeline --> FFmpeg["FFmpeg 同步输出视频和封面"]
    FFmpeg --> Apple["Apple Live Photo"]
    FFmpeg --> Android["Android Motion Photo"]
    FFmpeg --> Vivo["vivo/iQOO pair"]
    FFmpeg --> Windows["Windows JPEG + MP4"]
    Apple & Android & Vivo & Windows --> Publish["校验并发布所选媒体文件"]
~~~

## 目录职责

### livephoto/core

- models.py：转换目标、片段、视频信息和按角色组织的输出 bundle。
- tools.py：发现 FFmpeg/FFprobe，并适配源码和打包环境。
- probe.py 读取视频流信息，以路径、大小和修改时间为依据，在一次导入和导出期间缓存结果。
- transcode.py：生成 FFmpeg 命令并报告进度。
- pipeline.py：一次生成共用视频和封面，再按所选设备封装、校验并原子发布。
- apple.py：Apple JPEG MakerNote、MOV content identifier 和 still-image-time。
- android.py：Android Motion Photo 1.0 XMP 和尾部 MP4。
- vivo.py：vivo JPEG 私有尾部、MP4 vivoMediaExtInfo UUID box 和配对校验。
- jpeg.py、iso_bmff.py：底层 JPEG 分段与 ISO-BMFF atom 工具。

### livephoto/ui

- main_window.py：窗口布局、设备复选框、多片段列表、输入校验和用户交互。
- time_spinbox.py：在 `MM:SS.cc` 与内部浮点秒之间格式化和解析。
- worker.py：探测与 `BatchConversionWorker` 多片段后台任务，避免阻塞界面。
- editor.py 负责当前片段的时间、循环播放和逐帧选封面。
- preview.py 使用 QProcess 调用 FFmpeg，一次解码得到预览帧和 48 kHz 双声道 PCM。主预览缓存最多 6 段，图像和声音合计上限 24 MiB。列表缩略图只解码画面。
- audio.py 通过 Windows 的 waveOut 接口循环播放内存中的音频。原声预览跟随声卡进度，静音预览使用计时器，切换时从屏幕上的当前帧继续。
- theme.py、icons.py 和 controls.py 分别负责字体与配色、应用图标与操作图标、布局切换与设备选择等控件。

### scripts

- verify_bundle.py：独立读取成品，不依赖写入结果判断成功。
- make_sample_video.py：生成无隐私的 H.264/AAC 测试视频。
- capture_ui.py：生成 README 使用的初始界面截图。
- check_markdown_links.py：检查公开文档的相对链接。
- check_repository.py：检查大文件和私有样本是否误入公开树。

## 输出发布

Converter 为每个片段在保存目录建立唯一临时目录。共用 H.264/AAC MP4 和 JPEG 只生成一次，所选平台复用它们完成封装；未选择平台的封装函数不会运行。所有封装和校验完成后才使用原子目录替换发布最终成品；任一步失败都会清理当前临时目录，不留下半组配对文件。批处理最多并行两个任务，失败时停止分配新任务，已发布的结果会保留。用户取消时会通知所有运行中的转码进程。

成品目录只包含所选设备的媒体文件。`OutputBundle` 在内存中返回成品路径、文件角色和实际编码器。独立校验工具根据文件名和配对关系识别平台，仍支持校验带清单的旧版成品。

## 依赖边界

- PySide6 仅用于桌面 UI。
- Pillow 用于读取和写入 JPEG/EXIF。
- imageio-ffmpeg 提供构建时的 FFmpeg 文件，发布包保留一份独立二进制程序。
- 核心封装器不依赖 UI，可直接被 CLI 和测试调用。

## 安全与隐私

转换不联网、不上传媒体。公开测试不包含真实手机照片或视频；厂商兼容结构使用运行时生成的微型脱敏夹具验证。个人样本只允许保存在被 Git 忽略的 private_samples 目录。
