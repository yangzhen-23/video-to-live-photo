# 兼容性与传输说明

## 为什么需要多套文件

Apple Live Photo、Android Motion Photo、vivo/iQOO OriginOS 动态照片和 Windows 普通媒体没有统一容器。本程序让用户选择一个或多个目标设备，并且只生成所选设备需要的文件；如果需要普通 MP4 回退，请同时勾选 Windows。

## 如何选择输出设备

- 只使用 iQOO/vivo 手机：勾选“vivo / iQOO”；
- 只在 Windows 查看：勾选“Windows”；
- 同时需要手机原生动态照片和电脑通用文件：同时勾选相应手机与 Windows；
- 不确定 Android 相册支持哪种格式：可以同时选择“标准 Android”和手机厂商对应选项进行测试。

首次使用时至少勾选一种设备，之后会记忆上次选择。可以导入多个视频，也可以从同一视频添加多个片段。每段有独立目录，应用只生成所选设备需要的照片和视频。

## iPhone / iPad

使用同名 JPG 和 MOV：

1. 同时选择两个文件，不要只传其中一个。
2. 保持完全相同的主文件名。
3. 使用 iCloud 照片、PhotoSync 或支持 Live Photo 配对导入的工具。
4. 避免微信、QQ 等会压缩或拆分资源的软件。

MOV 包含 content identifier 与 still-image-time 元数据轨，JPEG MakerNote 中包含相同的资产标识。文件结构正确并不代表任意传输工具都能按配对资源导入。

## 标准 Android / Google Photos

使用以 MP.jpg 结尾的单文件：

1. 复制到手机内部存储的 DCIM/Camera。
2. 等待系统完成媒体扫描。
3. 使用 Google Photos 或明确支持 Motion Photo 的相册打开。

文件同时包含 Android Motion Photo 1.0 Camera XMP、GContainer 资源目录和旧版 MicroVideo 字段。部分厂商相册会忽略这些标准元数据，此时请播放 Windows MP4。

Android 官方格式说明：<https://developer.android.com/media/platform/motion-photo-format>

## vivo / iQOO OriginOS

使用同名 IMG_*.jpg 和 IMG_*.mp4：

1. 两个文件必须一起复制到 DCIM/Camera。
2. 不要改名，不要只复制其中一个。
3. 推荐使用 USB 文件传输。
4. 复制后重新打开 OriginOS 相册；必要时等待扫描或重启相册。
5. 打开照片并长按播放。

JPEG 和 MP4 中写入相同的 28 字符 vivo Live Photo ID。当前实现基于 iQOO Neo8 Pro 原生样本的私有尾部和 vivoMediaExtInfo UUID box；不同机型和 OriginOS 版本可能存在差异。

## Windows

- 使用“照片”打开 *_Windows封面.jpg。
- 使用“媒体播放器”或“照片”播放 *_Windows.mp4。

Windows 通常不会把 Apple 或 Android 专用格式统一显示成一项动态照片，因此普通 JPEG 和 MP4 是最可靠的回退。

## 常见问题

### 手机只显示静态图

确认使用了对应平台的文件组合，并检查是否完整复制到 DCIM/Camera。聊天软件中转后应重新使用原文件传输。

### iPhone 显示成两个项目

传输工具没有按 Live Photo 配对资源导入，或者主文件名/元数据被修改。请使用支持配对导入的工具重新导入 JPG 和 MOV。

### vivo/iQOO 显示两个项目

确认 JPG 与 MP4 主文件名完全一致，并使用 USB 一起复制。删除失败导入的旧文件后等待媒体扫描再试。

### 没有声音

预览时检查播放键左侧的扬声器，点击“已静音”恢复原声。“无音轨”表示源视频没有音轨。如果显示“声音不可用”，请检查 Windows 默认播放设备和源视频的音轨，暂停后再播放。

导出时确认源视频有音轨，且“静音导出”处于关闭状态。预览静音只影响本机试听。手机长按播放时是否输出声音由相册决定，可播放 Windows MP4 检查音轨。

### 传输后文件是否完整

可对比传输前后的文件数量和大小。开发者可以运行 `scripts/verify_bundle.py` 检查成品的配对信息、媒体格式和时长。
