# 第三方组件与来源

本项目原创部分采用 [MIT](LICENSE)，第三方组件不因此改用 MIT。另见[来源与修改说明](NOTICE.md)。本清单不替代许可原文。

软件使用已修改的 TransWithAI 引擎，变更涉及设备调度、分段、时间轴、模型准备与字幕输出。界面图形为程序绘制，不附带用户插画。启动包不装入任一 wheel、DLL、音频、转录模型或主译权重。

| 组件 | 状态及获取方式 | 协议或说明 |
|---|---|---|
| [TransWithAI 推理引擎](https://github.com/TransWithAI/Faster-Whisper-TransWithAI-ChickenRice) | 随包提供改动后的部分源码，非官方 | [MIT](licenses/TransWithAI-MIT.txt) |
| [CPython 3.14.4](https://www.python.org/downloads/release/python-3144/) | 下载隔离版 | [Python 许可及历史声明](licenses/packages/Python-LICENSE.txt) |
| [上游语音翻译基座](https://huggingface.co/chickenrice0721/whisper-large-v2-translate-zh-v0.2-st) | 仅说明基础模型来源；本版在解码器 Q/V 投影上微调，运行时只接受 P75 | [Apache-2.0](licenses/Apache-2.0.txt)，P75 合并权重另按 Apache-2.0 提供 |
| [解码配置](https://huggingface.co/chickenrice0721/whisper-large-v2-translate-zh-v0.2-st-ct2)、[Whisper-base 配置](https://huggingface.co/openai/whisper-base) | 下载配置及分词文件，无原版主权重 | [Apache-2.0](licenses/Apache-2.0.txt) |
| [VAD](https://huggingface.co/TransWithAI/Whisper-Vad-EncDec-ASMR-onnx) | 下载公开语音活动检测模型 | 上游标注 MIT，见仓库 |
| [UIE-Nano](https://huggingface.co/Casually/uie-nano) | 可选，日语姓名组件需另行取得 | [Apache-2.0](licenses/Apache-2.0.txt) |
| [FFmpeg](https://ffmpeg.org/legal.html) | 随 PyAV 的上游 wheel 安装；当前 Windows DLL 含 LGPL v3+ 标识及 libx264、libx265 等，不能只按 PyAV 本身的 BSD 许可来判断 | 不把用户安装后的环境作为可再分发包；另见 [x265](https://www.x265.org/) |
| [NVIDIA CUDA 12.8](https://docs.nvidia.com/cuda/archive/12.8.1/eula/index.html)、[cuDNN](https://docs.nvidia.com/cudnn/latest/reference/eula/) | 随相关上游包安装，部分 CPU 依赖也可能附带厂商 DLL | 分别适用上游条款，不能以 PyTorch 许可代替 |

### 锁定的二进制依赖

以下为 50 个安装制品（含 CPU / GPU 不同变体），不是 50 个独立项目。all 为通用项；cpu、gpu 为各自额外项。[版本、下载 URL、大小与 SHA-256](tools/packages.lock.json) · [依赖与 DLL 对应关系](DEPENDENCIES.json) · [模型校验清单](models146.json)。文档按下载包实际包含的许可、版权和通知整理。CTranslate2 采用已核对的上游副本；FlatBuffers 和 tokenizers 另从对应版本官方仓库补录。上游依赖内含的其他组件还应遵守各自条款。不得假定首次联网安装可免除项目对随包代码、授权与提示的义务。

| 名称 | 版本 | 环境 | 元数据标注 | 原文 / 通知 |
|---|---|---|---|---|
| [annotated-doc](https://pypi.org/project/annotated-doc/0.0.4/) | 0.0.4 | all | MIT | [文件 1](licenses/packages/annotated-doc-0.0.4-1.txt) |
| [anyio](https://pypi.org/project/anyio/4.13.0/) | 4.13.0 | all | MIT | [文件 1](licenses/packages/anyio-4.13.0-1.txt) |
| [av](https://pypi.org/project/av/17.1.0/) | 17.1.0 | all | BSD-3-Clause | [文件 1](licenses/packages/av-17.1.0-1.txt) |
| [certifi](https://pypi.org/project/certifi/2026.4.22/) | 2026.4.22 | all | MPL-2.0 | [文件 1](licenses/packages/certifi-2026.4.22-1.txt) |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.4.7/) | 3.4.7 | all | MIT | [文件 1](licenses/packages/charset-normalizer-3.4.7-1.txt) |
| [click](https://pypi.org/project/click/8.4.1/) | 8.4.1 | all | BSD-3-Clause | [文件 1](licenses/packages/click-8.4.1-1.txt) |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | all | BSD License | [文件 1](licenses/packages/colorama-0.4.6-1.txt) |
| [ctranslate2](https://pypi.org/project/ctranslate2/4.8.0/) | 4.8.0 | all | MIT | [文件 1](licenses/packages/ctranslate2-4.8.0-1.txt) |
| [faster-whisper](https://pypi.org/project/faster-whisper/1.2.1/) | 1.2.1 | all | MIT | [文件 1](licenses/packages/faster-whisper-1.2.1-1.txt) |
| [filelock](https://pypi.org/project/filelock/3.29.0/) | 3.29.0 | all | MIT | [文件 1](licenses/packages/filelock-3.29.0-1.txt) |
| [flatbuffers](https://pypi.org/project/flatbuffers/25.12.19/) | 25.12.19 | all | Apache 2.0 | [文件 1](licenses/packages/flatbuffers-25.12.19-1.txt) |
| [fsspec](https://pypi.org/project/fsspec/2026.4.0/) | 2026.4.0 | all | BSD-3-Clause | [文件 1](licenses/packages/fsspec-2026.4.0-1.txt) |
| [h11](https://pypi.org/project/h11/0.16.0/) | 0.16.0 | all | MIT | [文件 1](licenses/packages/h11-0.16.0-1.txt) |
| [hf-xet](https://pypi.org/project/hf-xet/1.5.1/) | 1.5.1 | all | Apache-2.0 | [文件 1](licenses/packages/hf-xet-1.5.1-1.txt) |
| [httpcore](https://pypi.org/project/httpcore/1.0.9/) | 1.0.9 | all | BSD-3-Clause | [文件 1](licenses/packages/httpcore-1.0.9-1.txt) |
| [httpx](https://pypi.org/project/httpx/0.28.1/) | 0.28.1 | all | BSD-3-Clause | [文件 1](licenses/packages/httpx-0.28.1-1.txt) |
| [huggingface_hub](https://pypi.org/project/huggingface_hub/1.18.0/) | 1.18.0 | all | Apache-2.0 | [文件 1](licenses/packages/huggingface_hub-1.18.0-1.txt) |
| [idna](https://pypi.org/project/idna/3.13/) | 3.13 | all | BSD-3-Clause | [文件 1](licenses/packages/idna-3.13-1.txt) |
| [Jinja2](https://pypi.org/project/Jinja2/3.1.6/) | 3.1.6 | all | BSD License | [文件 1](licenses/packages/Jinja2-3.1.6-1.txt) |
| [markdown-it-py](https://pypi.org/project/markdown-it-py/4.2.0/) | 4.2.0 | all | MIT License | [文件 1](licenses/packages/markdown-it-py-4.2.0-1.txt) · [文件 2](licenses/packages/markdown-it-py-4.2.0-2.txt) |
| [MarkupSafe](https://pypi.org/project/MarkupSafe/3.0.3/) | 3.0.3 | all | BSD-3-Clause | [文件 1](licenses/packages/MarkupSafe-3.0.3-1.txt) |
| [mdurl](https://pypi.org/project/mdurl/0.1.2/) | 0.1.2 | all | MIT License | [文件 1](licenses/packages/mdurl-0.1.2-1.txt) |
| [mpmath](https://pypi.org/project/mpmath/1.3.0/) | 1.3.0 | all | BSD | [文件 1](licenses/packages/mpmath-1.3.0-1.txt) |
| [networkx](https://pypi.org/project/networkx/3.6.1/) | 3.6.1 | all | BSD-3-Clause | [文件 1](licenses/packages/networkx-3.6.1-1.txt) |
| [numpy](https://pypi.org/project/numpy/2.4.4/) | 2.4.4 | all | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | [文件 1](licenses/packages/numpy-2.4.4-1.txt) · [文件 2](licenses/packages/numpy-2.4.4-2.txt) · [文件 3](licenses/packages/numpy-2.4.4-3.txt) · [文件 4](licenses/packages/numpy-2.4.4-4.txt) · [文件 5](licenses/packages/numpy-2.4.4-5.txt) · [文件 6](licenses/packages/numpy-2.4.4-6.txt) · [文件 7](licenses/packages/numpy-2.4.4-7.txt) · [文件 8](licenses/packages/numpy-2.4.4-8.txt) · [文件 9](licenses/packages/numpy-2.4.4-9.txt) · [文件 10](licenses/packages/numpy-2.4.4-10.txt) · [文件 11](licenses/packages/numpy-2.4.4-11.txt) · [文件 12](licenses/packages/numpy-2.4.4-12.txt) · [文件 13](licenses/packages/numpy-2.4.4-13.txt) · [文件 14](licenses/packages/numpy-2.4.4-14.txt) · [文件 15](licenses/packages/numpy-2.4.4-15.txt) · [文件 16](licenses/packages/numpy-2.4.4-16.txt) · [文件 17](licenses/packages/numpy-2.4.4-17.txt) · [文件 18](licenses/packages/numpy-2.4.4-18.txt) · [文件 19](licenses/packages/numpy-2.4.4-19.txt) |
| [onnxruntime](https://pypi.org/project/onnxruntime/1.25.1/) | 1.25.1 | all | MIT License | [文件 1](licenses/packages/onnxruntime-1.25.1-1.txt) · [文件 2](licenses/packages/onnxruntime-1.25.1-2.txt) |
| [onnxruntime-gpu](https://pypi.org/project/onnxruntime-gpu/1.25.1/) | 1.25.1 | gpu | MIT License | [文件 1](licenses/packages/onnxruntime-gpu-1.25.1-1.txt) · [文件 2](licenses/packages/onnxruntime-gpu-1.25.1-2.txt) |
| [packaging](https://pypi.org/project/packaging/26.2/) | 26.2 | all | Apache-2.0 OR BSD-2-Clause | [文件 1](licenses/packages/packaging-26.2-1.txt) · [文件 2](licenses/packages/packaging-26.2-2.txt) · [文件 3](licenses/packages/packaging-26.2-3.txt) |
| [pillow](https://pypi.org/project/pillow/12.2.0/) | 12.2.0 | all | MIT-CMU | [文件 1](licenses/packages/pillow-12.2.0-1.txt) |
| [protobuf](https://pypi.org/project/protobuf/7.34.1/) | 7.34.1 | all | 3-Clause BSD License | [文件 1](licenses/packages/protobuf-7.34.1-1.txt) |
| [Pygments](https://pypi.org/project/Pygments/2.20.0/) | 2.20.0 | all | BSD-2-Clause | [文件 1](licenses/packages/Pygments-2.20.0-1.txt) |
| [pyjson5](https://pypi.org/project/pyjson5/2.0.1/) | 2.0.1 | all | MIT OR Apache-2.0 | [文件 1](licenses/packages/pyjson5-2.0.1-1.txt) · [文件 2](licenses/packages/pyjson5-2.0.1-2.txt) |
| [pypinyin](https://pypi.org/project/pypinyin/0.55.0/) | 0.55.0 | all | MIT | [文件 1](licenses/packages/pypinyin-0.55.0-1.txt) |
| [PyYAML](https://pypi.org/project/PyYAML/6.0.3/) | 6.0.3 | all | MIT | [文件 1](licenses/packages/PyYAML-6.0.3-1.txt) |
| [regex](https://pypi.org/project/regex/2026.5.9/) | 2026.5.9 | all | Apache-2.0 AND CNRI-Python | [文件 1](licenses/packages/regex-2026.5.9-1.txt) |
| [requests](https://pypi.org/project/requests/2.33.1/) | 2.33.1 | all | Apache-2.0 | [文件 1](licenses/packages/requests-2.33.1-1.txt) · [文件 2](licenses/packages/requests-2.33.1-2.txt) |
| [rich](https://pypi.org/project/rich/15.0.0/) | 15.0.0 | all | MIT | [文件 1](licenses/packages/rich-15.0.0-1.txt) |
| [safetensors](https://pypi.org/project/safetensors/0.8.0/) | 0.8.0 | all | Apache Software License | [文件 1](licenses/packages/safetensors-0.8.0-1.txt) |
| [setuptools](https://pypi.org/project/setuptools/81.0.0/) | 81.0.0 | all | MIT | [文件 1](licenses/packages/setuptools-81.0.0-1.txt) · [文件 2](licenses/packages/setuptools-81.0.0-2.txt) · [文件 3](licenses/packages/setuptools-81.0.0-3.txt) · [文件 4](licenses/packages/setuptools-81.0.0-4.txt) · [文件 5](licenses/packages/setuptools-81.0.0-5.txt) · [文件 6](licenses/packages/setuptools-81.0.0-6.txt) · [文件 7](licenses/packages/setuptools-81.0.0-7.txt) · [文件 8](licenses/packages/setuptools-81.0.0-8.txt) · [文件 9](licenses/packages/setuptools-81.0.0-9.txt) · [文件 10](licenses/packages/setuptools-81.0.0-10.txt) · [文件 11](licenses/packages/setuptools-81.0.0-11.txt) · [文件 12](licenses/packages/setuptools-81.0.0-12.txt) · [文件 13](licenses/packages/setuptools-81.0.0-13.txt) · [文件 14](licenses/packages/setuptools-81.0.0-14.txt) · [文件 15](licenses/packages/setuptools-81.0.0-15.txt) · [文件 16](licenses/packages/setuptools-81.0.0-16.txt) · [文件 17](licenses/packages/setuptools-81.0.0-17.txt) |
| [shellingham](https://pypi.org/project/shellingham/1.5.4/) | 1.5.4 | all | ISC License | [文件 1](licenses/packages/shellingham-1.5.4-1.txt) |
| [sniffio](https://pypi.org/project/sniffio/1.3.1/) | 1.3.1 | all | MIT OR Apache-2.0 | [文件 1](licenses/packages/sniffio-1.3.1-1.txt) · [文件 2](licenses/packages/sniffio-1.3.1-2.txt) · [文件 3](licenses/packages/sniffio-1.3.1-3.txt) |
| [sympy](https://pypi.org/project/sympy/1.14.0/) | 1.14.0 | all | BSD | [文件 1](licenses/packages/sympy-1.14.0-1.txt) · [文件 2](licenses/packages/sympy-1.14.0-2.txt) |
| [tokenizers](https://pypi.org/project/tokenizers/0.22.2/) | 0.22.2 | all | Apache Software License | [文件 1](licenses/packages/tokenizers-0.22.2-1.txt) |
| [torch](https://pytorch.org/) | 2.11.0+cpu | cpu | BSD-3-Clause + bundled components | [文件 1](licenses/packages/torch-2.11.0+cpu-1.txt) · [文件 2](licenses/packages/torch-2.11.0+cpu-2.txt) |
| [torch](https://pytorch.org/) | 2.11.0+cu128 | gpu | BSD-3-Clause + bundled components | [文件 1](licenses/packages/torch-2.11.0+cu128-1.txt) · [文件 2](licenses/packages/torch-2.11.0+cu128-2.txt) |
| [tqdm](https://pypi.org/project/tqdm/4.67.3/) | 4.67.3 | all | MPL-2.0 AND MIT | [文件 1](licenses/packages/tqdm-4.67.3-1.txt) |
| [transformers](https://pypi.org/project/transformers/5.11.0/) | 5.11.0 | all | Apache 2.0 License | [文件 1](licenses/packages/transformers-5.11.0-1.txt) |
| [typer](https://pypi.org/project/typer/0.25.1/) | 0.25.1 | all | MIT | [文件 1](licenses/packages/typer-0.25.1-1.txt) |
| [typing_extensions](https://pypi.org/project/typing_extensions/4.15.0/) | 4.15.0 | all | PSF-2.0 | [文件 1](licenses/packages/typing_extensions-4.15.0-1.txt) |
| [urllib3](https://pypi.org/project/urllib3/2.6.3/) | 2.6.3 | all | MIT | [文件 1](licenses/packages/urllib3-2.6.3-1.txt) |
