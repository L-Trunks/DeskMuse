# DeskMuse v1.0.0 · 第三方组件

本文件说明依赖的来源和许可，不替代项目代码或角色素材的授权。便携包中的 `licenses/components.txt` 记录打包环境的版本，`licenses/` 保留各发行包提供的许可和声明。部分仅用于构建的工具并未随应用运行。

| 组件 | 首发构建版本 | 许可与来源 |
| --- | --- | --- |
| CPython | 3.11.5 | [PSF 许可与源码](https://www.python.org/downloads/release/python-3115/) |
| PyQt5 | 5.15.11 | [Riverbank](https://www.riverbankcomputing.com/software/pyqt/intro) · 使用 GPL v3 版本；[对应版本源码](https://pypi.org/project/PyQt5/5.15.11/#files) |
| Qt 5 / PyQt5-Qt5 | 5.15.2 | [Qt 5.15.2 源码](https://download.qt.io/archive/qt/5.15/5.15.2/single/) · 运行包采用可替换的动态库，具体许可见 `licenses/PyQt5-Qt5` |
| PyQt5-sip | 12.20.2 | [源码与许可](https://pypi.org/project/PyQt5-sip/12.20.2/) |
| Pillow | 12.3.0 | [源码与许可](https://pypi.org/project/pillow/12.3.0/) |
| pywin32 | 312 | [源码和子组件许可](https://github.com/mhammond/pywin32) |
| edge-tts | 7.4.3 | [项目源码](https://github.com/rany2/edge-tts) · LGPL-3.0-only、MIT；第三方在线服务客户端，服务本身另受服务条款约束 |
| PyAV | 18.1.1 | [源码](https://github.com/PyAV-Org/PyAV) · BSD-3-Clause |
| FFmpeg | 8.1.3 | [源码](https://ffmpeg.org/releases/ffmpeg-8.1.3.tar.xz) · 本次 PyAV 运行库报告 LGPL v3 或更高版本；[上游构建项目](https://github.com/PyAV-Org/pyav-ffmpeg) |
| PyInstaller | 6.22.3 | [源码及引导程序许可例外](https://pyinstaller.org/en/stable/license.html) |

其他 Python 依赖使用各自的许可。可按 `components.txt` 中的名称与版本在 [PyPI](https://pypi.org/) 查找相应发行文件。Qt 和 FFmpeg 的 DLL 位于便携目录的 `_internal` 内，不需要重新生成桌宠程序就能替换兼容版本。请勿将便携版中的某一个 DLL 单独视为项目原创代码。

GNU 许可证参考文本：[GPL v3](https://www.gnu.org/licenses/gpl-3.0.html) · [LGPL v3](https://www.gnu.org/licenses/lgpl-3.0.html)。源码目录提供 `third_party/`，Windows 便携包在 `licenses/` 下提供相同文本。
