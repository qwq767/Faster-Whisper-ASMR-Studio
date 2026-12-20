# Faster-Whisper-ASMR-Studio

**在 Windows 上把日语音声和视频翻译成中文字幕。** 拖入文件或文件夹，翻译时就能看到带时间戳的中文。音频默认导出 LRC，视频生成同名外挂 SRT，不改写原视频。

**支持成人向内容（NSFW / 18+）**：可在本机将成人向日语 ASMR 音声及视频中的日语对白翻译为中文字幕。视频仅处理音轨，不分析画面。请仅处理你有权使用的合法内容。

[快速开始](#快速开始) · [图文教程](docs/guide.md) · [P75 模型仓库](https://huggingface.co/QAQ0721/whisper-large-v2-translate-zh-asmr-v1.0-ct2) · [常见问题](docs/guide.md#常见问题) · [第三方组件](THIRD_PARTY.md)

![工作台实时字幕预览：左侧为中文和起止时间，右侧为运行模式，下方为进度和预计剩余时间](docs/images/translate.png)

*截图来自实际工作台，使用虚构文件名和示例对白展示布局，不是评测样本。*

> [!IMPORTANT]
> **v0.1.0-rc.2 · Windows x64 候选版**。首次启动需要联网下载并校验 P75 模型和运行依赖，无需登录 Hugging Face。主权重约 2.88 GiB，未包含在下载包中。

## 快速开始

**直接运行（推荐）**：在 [Releases](https://github.com/qwq767/Faster-Whisper-ASMR-Studio/releases) 中选择文件名以 `Windows-x64.zip` 结尾的轻量包，完整解压到可写目录，双击 `Faster-Whisper-ASMR-Studio.exe`。无需自行编译。程序尚未签名，运行前请用同一版本的 `SHA256SUMS.txt` 核对压缩包。

**从源码构建**：使用源码包或 GitHub 的 **Code → Download ZIP**，按以下步骤操作。

1. **准备环境。** Windows 10/11 x64，Python 3.14 x64（含 `py` 启动器）、.NET Framework 4.8 和 VC++ x64 运行库。建议 CPU 预留 8 GiB、GPU 预留 16 GiB。
2. **构建工作台。** 完整解压源码。进入包含 `setup.cmd` 的目录，双击它，成功后运行 `Faster-Whisper-ASMR-Studio.exe`。这一步只编译启动器，不会自动启动翻译。
3. **自动配置 P75。** 首次运行保持联网，等待程序下载并校验模型和依赖。若网络中断，可重试「配置与修复」，或从[指定版本的文件页](https://huggingface.co/QAQ0721/whisper-large-v2-translate-zh-asmr-v1.0-ct2/blob/f77fed96760f2a237a335cbda2b0bd0d86aff1be/model.bin)下载 `model.bin` 后点击 **导入 P75**。
4. **开始翻译。** 拖入一段日语音频或视频，保持 **自动选择**，点击 **开始翻译**。完成后点 **打开输出目录**。

[查看详细步骤、模型校验方法和运行模式选择 →](docs/guide.md)

## 输入与输出

| 输入 | 输出 | 说明 |
| --- | --- | --- |
| MP3、WAV、FLAC、M4A、OGG、OPUS | 默认 LRC；可多选 SRT、VTT、ASS、TXT | 完成后可换格式重新导出，无需再推理 |
| MP4、MKV、MOV、WebM 等视频 | 同名外挂 SRT | 只处理第一条音轨，不烧录字幕，不识别画面文字 |
| 混合文件夹 | 按文件类型分别处理 | 仅读取当前层；视频不生成 LRC |

- **本机推理**：媒体文件不上传。完成首次配置后，可勾选「仅离线运行」。
- **长轨与批量**：显示实时字幕、当前音轨和预计剩余时间。暂停后复用已完成的整轨，未完成的一轨可能从头开始。
- **设备选择**：支持 NVIDIA GPU 和多线程 CPU。CPU 默认 FP32，INT8 为可选快速模式，可能改变译文。
- **显示设置**：内置动态星空，可换静态背景或本地图片。可选姓名识别用于统一称呼，不是说话人标注。

## 与原版的对比

下表是同一台 RTX 5070 Ti Laptop GPU 电脑上的历史测试。速度来自 40 条完整音轨，质量指标来自 AI 对照中文字幕的抽样评估。比较的是两套完整流程，不是仅替换权重的实验，也不是人工听审。

| 指标 | 原版海南鸡 | Studio |
| --- | ---: | ---: |
| 语义可用率 | 84.22% | **87.70%** |
| 轻声候选片段语义可用率 | 86.56% | **90.16%** |
| 错译率 | 9.33% | **8.08%** |
| 疑似新增内容或异常复读率 | 3.71% | **0.89%** |
| 每小时音频平均处理时间 | 6 分 22 秒 | **3 分 49 秒** |
| 重要内容缺失率 | 2.74% | 3.95% |
| 字幕起点误差中位数 | 125 ms | 160 ms |

**建议复核极轻耳语、重叠对白和长静音前后的字幕。** 这次测试中重要内容缺失率和起点误差都上升了。设备、精度、音源和缓存状态会影响结果。

## 模型与源码

工作台使用 [P75 合并版 CT2 权重](https://huggingface.co/QAQ0721/whisper-large-v2-translate-zh-asmr-v1.0-ct2)，由 [ChickenRice v0.2-st](https://huggingface.co/chickenrice0721/whisper-large-v2-translate-zh-v0.2-st) 经 LoRA 微调、合并并转换。无需手动合并适配器，不会在缺少 P75 时改用原版。

| 目录 | 用途 |
| --- | --- |
| [ui](ui/) | Windows 工作台与首次启动流程 |
| [app](app/) · [engine](engine/) | 推理入口、语音检测与时间轴处理 |
| [scripts](scripts/) | 设备检测、任务恢复、字幕处理与可选组件 |
| [tools](tools/) | 构建、依赖锁定与完整性检查 |

本项目为独立的非官方实现，感谢 [TransWithAI 推理引擎](https://github.com/TransWithAI/Faster-Whisper-TransWithAI-ChickenRice) 和上游模型作者。第三方代码及依赖见[组件清单](THIRD_PARTY.md)与[许可文本](licenses/)。

## 许可与商用

| 内容 | 许可与范围 |
| --- | --- |
| 本项目原创软件与文档 | [MIT](LICENSE)，允许商业使用。再分发时请保留版权和许可声明。 |
| [P75 合并模型](https://huggingface.co/QAQ0721/whisper-large-v2-translate-zh-asmr-v1.0-ct2) | [Apache-2.0](licenses/Apache-2.0.txt)，允许商业使用。权重独立托管，不随软件分发。 |
| 上游代码、依赖、可选模型 | 各自的许可证适用，详见 [第三方声明](THIRD_PARTY.md) 与 [来源及修改说明](NOTICE.md)。 |

作者本人不将本项目用于商业用途。这是个人选择，不是对其他使用者的限制。其他人可依相应许可证商用。

软件和模型的许可不涵盖训练素材、原始音视频、字幕或标注，也不授予第三方内容的使用权。训练数据不公开、不随仓库或发行包提供。

请勿提交训练素材、音频、字幕、权重、令牌或完整运行目录。反馈问题时请先移除私人路径、文件名和字幕内容。
