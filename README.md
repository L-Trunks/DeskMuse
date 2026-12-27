# DeskMuse

[下载 Windows x64 便携版](https://github.com/L-Trunks/DeskMuse/releases/download/v1.1.0/DeskMuse-Windows-x64.zip) · [v1.1.0 发布说明与校验值](https://github.com/L-Trunks/DeskMuse/releases/tag/v1.1.0) · [代码许可](LICENSE) · [角色美术授权](ASSETS.md)

Windows 透明桌宠。六位角色、十套造型，可以在全身、桌前和头像之间切换。鼠标停在角色身上会得到回应，打字时角色会移手敲键。可选接入聊天模型、微软在线语音、Windows 通知和天枢任务提醒。

**不填 API Key 也能玩。** 普通互动、内置短句和换装不依赖聊天模型。不需要 Blender、独立显卡或本地语音合成服务。角色主要使用正面插画、有限角度的正交网格和分层动画，并非完整的 360° 模型。

<p align="center">
  <img src="media/typing.gif" alt="绯月跟着光标转头、移动鼠标，连续打字时双手敲键，对应键帽亮起">
  <img src="media/touch.gif" alt="摸摸千绫的头，再戳一下脸颊，看看她的笑眼和脸红反应">
</p>

移动鼠标，绯月会跟着转头。连续打字时，她会放下鼠标，双手敲键，按到的键帽也会亮起来。切到头像模式，还可以像图里这样摸摸千绫的头、戳戳脸颊。

**更多动图**　[点击跟随](#点击跟随) · [日常动作](#日常动作) · [连续换装](#连续换装) · [通知气泡](#通知气泡) · [语音播报](#语音播报)

## 第一次运行

推荐 Windows 11 x64。下载时看清文件类型：

- **便携版**：下载 `DeskMuse-Windows-x64.zip`，请把整个压缩包解压到独立文件夹，再双击 `DeskMuse.exe`。不要只复制 exe，旁边的 `_internal` 包含运行库、贴图和动画。无需安装 Python 或编译。升级时先右键退出旧版，再解压到新目录。
- **源码版**：GitHub 的 `Source code (zip)` 不含 Python 运行环境。按下文安装依赖后双击 `Start.cmd`，或使用命令行启动。

默认会启用键鼠联动，并尝试读取已授权的系统通知。**桌前键帽会公开显示实时按键位置**，共享屏幕或输入敏感信息时请暂停联动。要从第一次运行就禁用联动和通知，可在解压目录打开 PowerShell：

```powershell
.\DeskMuse.exe --no-link --no-notices
```

如果提供了 `.sha256` 校验文件，可用 `Get-FileHash .\DeskMuse-Windows-x64.zip -Algorithm SHA256` 核对。只使用可信来源的包，不要为运行本程序关闭 Windows 安全防护。

## 桌面操作

| 操作 | 效果 |
| --- | --- |
| 单击、摸头、停留 | 表情先回应。单击要等系统双击判定结束才说话；停稳约 0.6 秒回应一次。持续停在原处不循环播放。 |
| 拖动、放下 | 移动桌宠，长拖和轻放有不同反应。 |
| 双击角色 | 打开对话。对话窗口的 ×、Esc 或 Alt+F4 返回桌宠。 |
| 右键 → 设置 → 外观与互动 → 换装试穿 | 点击十套造型中的任意一套实时预览，不关窗口就能继续换。点「换回原造型」恢复进入设置时的造型。 |
| 外观与互动 → 动作与联动 | 开启「自动切换」和「自主活动」后，手动选桌前工作，空闲约 45 秒就会离桌。继续闲置会散步、看电视、打盹，最后躺下睡觉。连续打字会回到桌前。关闭「自动切换」可以固定当前形态。 |
| 右键 → 消息列表 | 搜索、筛选、查看详情、朗读和打开来源。右键「退出桌宠」才是退出程序。 |

悬停、点按共享约 2.4 秒的说话间隔。短时间重复点击不堆积台词，上一句播放中只保留一次近期的后续点按。系统双击间隔、首次语音网络耗时和正在播放的音频可能影响实际延迟。

### 点击跟随

切换到全身模式，在「外观与互动 → 动作与联动」勾选「点击后走到落点旁」。点击桌面，青萝就会走到你点的位置旁边。

![光标在桌面两端依次点击，青萝转身走到每次点击的位置旁边](media/follow.gif)

### 日常动作

在「动作与联动」里可以指定动作，也可以开启自主活动。下面把三位角色的动作放在一起展示。

![闻溪挥手、思考、坐下，夜蔷读书、伸懒腰、打盹，霓可喝茶、捧脸、转身](media/actions.gif)

### 连续换装

打开「外观与互动 → 换装试穿」，依次点击造型，窗口旁的桌宠会同步换装。[查看静态截图](preview.png)

![在同一个设置窗口里连续试穿六位角色的十套造型](media/wardrobe.gif)

## 配置对话和语音

右键桌宠或点击聊天窗口顶部的 **设置**。更改 API、语音、人设后点「保存此页」。

1. **对话 API**：选择协议，填服务器地址、模型 ID 和自己的 API Key。支持 OpenAI Chat Completions、Responses、Ollama Chat。可以使用兼容的第三方服务。未配置时默认尝试 `http://127.0.0.1:18081/v1`，不会替你启动模型。Ollama 常用地址为 `http://127.0.0.1:11434`。远程地址要求 HTTPS，不要把密钥拼在 URL 里。常用问候走内置回应，测试模型请问一个完整问题。
2. **语音与音色**：公开版使用 `edge-tts` 接入微软 Edge 在线语音，可选普通话音色或仅文字。首次合成内置互动句时，会将该固定句子发到在线语音服务，之后按音色缓存。选择「仅文字」可停用语音。语音请求最多等待 90 秒，超时后保留文字。在线服务受网络及上游可用性影响；`edge-tts` 是第三方客户端，并非微软官方 SDK。
3. **人设与台词**：填写希望被怎样称呼、用户资料、桌宠昵称和性格。用户资料全员共用；人设按角色区分，换装不改变同一角色的人设。支持 19 种场景，可手写、用「本地灵感」组合或用配置的模型生成草稿。变量 `{称呼}` 指用户，`{我}` 指桌宠。专属台词可单独配音，或在语音页审阅清单后批量补齐；未配音的专属句子只显示文字。
4. **记忆卡**：仅保存主动填写的偏好。默认回环聊天可以使用记忆卡；自行配置的对话接口不直接附带记忆卡。在线对话发送前会显示目的地、将发送的人设和上下文范围，请核对后确认，服务商可能计费。

**同步人设**　在「人设与台词」点「同步到其他角色」，默认只补空白。勾选「同时替换已设定的角色」可统一人设和语气。昵称、专属台词各自保留，有未保存人设的角色会跳过。同步后仍能单独修改。

**让桌宠读出称呼**　保存时可单独确认给称呼配音。旧配置也可以点击提示缺少配音的互动气泡，确认后补读当前句。内置台词会复用当前音色和语气对应的称呼片段，未确认时只显示文字。自写台词需要在句中插入 `{称呼}` 并给整句配音。

## 通知和隐私

- **Windows**：保留「设置 → 系统 → 通知」总开关。消息页显示「已接入」后，若想减少系统横幅，可自行开启 Windows「请勿打扰」。这是系统级设置，退出桌宠不会自动恢复。优先通知和应用自绘弹窗仍可能出现。通知访问被拒绝时检查 Windows 通知访问权限；部分系统、策略或未打包应用可能无法访问。
- **天枢**：可选。桌宠只读当前用户目录下 `.tianshu/notifications.json` 或 `.agent-remote-hub/notifications.json` 中的新事件，不启动服务。点击时优先匹配本机 Tailscale Serve 对 `127.0.0.1:8795` 的私有 HTTPS 路由，否则使用回环地址。由天枢按通知 ID 打开会话或任务，可能需要登录。
- **点击跳转**：系统通知尽量打开系统已注册的来源应用或对应设置页；Windows 不提供所有第三方原始点击参数，不保证直达具体邮件、联系人或网页。不能跳转时保留详情，不执行正文中的命令或路径。
- **数据边界**：桌前联动使用 Windows Raw Input 的物理键位作实时显示，不记录输入历史。消息列表只在内存保留本次运行最近 100 条。聊天、朗读和模型写词会按确认内容访问对应服务；不自动上传系统通知正文。用户选择的配置保存在当前 Windows 用户的应用设置中；密钥通过 Windows 凭据管理器单独保存。人设、记忆卡和缓存语音在 `%USERPROFILE%\.deskmuse`，不是加密资料库，不要填写口令等敏感信息。
- **语音输入**：可选，按「说话」才启动外部 Python 进程做本机离线识别。需要在独立环境安装 `faster-whisper`，把 `MUSE_ASR_PYTHON` 指向其 `python.exe`，`MUSE_ASR_MODEL` 指向含 `model.bin` 的完整本地模型目录。便携版不附带识别模型。无需语音输入可直接打字。

### 通知气泡

新消息从下方出现，气泡最多保留三条。点击气泡可以打开来源，点击未读数字可以查看消息列表。演示使用虚构的日历、邮件和天枢任务。

![霓可身旁的消息逐条上滚，未读数从 1 增至 4，气泡里可打开任务、应用或会话](media/notifications.gif)

### 语音播报

选好在线音色后，在「消息列表」打开一条消息，点「朗读本条」。核对文字和音色，点「确认朗读」后才会把这段文字发给微软在线语音服务。

![从日历提醒打开朗读确认框，闻溪的口型随模拟音量变化](media/voice.gif)

GIF 无声，图中用模拟音量演示口型。想听实际音色，可以在「设置 → 语音与音色」点「保存并试听」。

## 从源码运行

推荐 64 位 CPython 3.11。以下 PowerShell 命令从项目根目录运行，无需管理员权限或更改脚本执行策略：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -I -B -X utf8 desk.py --pet --view work
```

`Start.cmd` 使用当前 PATH 中的 `python`；若你只在虚拟环境安装了依赖，直接用上面的虚拟环境命令，或先激活环境再运行 `Start.cmd`。

参数：`--pet` 启动桌宠，`--view full|work|head` 指定形态，`--chat` 启动对话，`--port` 和 `--model` 指定默认本机模型端口和别名，`--no-link` 暂停键鼠联动，`--no-notices` 不启动通知接收器。重复启动会复用同一个实例；应用新参数前请先退出旧实例。

## 测试与制作便携包

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -v
.\.venv\Scripts\python.exe -m pip install "pyinstaller>=6.13,<7"
.\.venv\Scripts\python.exe -I -B -X utf8 build_release.py .\release-01
```

输出目录必须是新目录。产物为 `DeskMuse-Windows-x64.zip` 和同名 `.sha256`。只从干净的公开版源码打包，不把本地用户数据、语音缓存或私人配置放进 `art`。

`art` 包含运行所需的成品素材，不含原画制作工程。源码附有 x64 版 `spatial.dll` 和 `notice_win.dll`，普通用户不必编译。需要复核原生代码时，在装有 MSVC、Windows SDK（含 C++/WinRT）和 Rust MSVC 工具链的 x64 Native Tools 命令行中执行：

```bat
mkdir native-out
rustc --edition 2021 --crate-type cdylib -C opt-level=3 -C panic=abort -C target-feature=+crt-static --out-dir native-out spatial.rs
cl /nologo /std:c++17 /utf-8 /EHsc /O2 /MT /LD notice_win.cpp /Fo:native-out\notice_win.obj /link /OUT:native-out\notice_win.dll windowsapp.lib shell32.lib ole32.lib uuid.lib
```

退出程序后用重新构建的同名 DLL 替换项目根目录中的对应文件。依赖版本、许可和上游源码入口见 [第三方组件说明](THIRD_PARTY.md)。

## v1.1.0 下载与校验

普通用户选 [Windows x64 便携版](https://github.com/L-Trunks/DeskMuse/releases/download/v1.1.0/DeskMuse-Windows-x64.zip)，开发者选 [v1.1.0 源码包](https://github.com/L-Trunks/DeskMuse/releases/download/v1.1.0/DeskMuse-source-v1.1.0.zip)。两个文件的 SHA-256 收录在 [SHA256SUMS.txt](https://github.com/L-Trunks/DeskMuse/releases/download/v1.1.0/SHA256SUMS.txt)。GitHub 自动生成的源码压缩包封装方式不同，请不要用手工发布的源码包校验值核对它。

```powershell
Get-FileHash .\DeskMuse-Windows-x64.zip -Algorithm SHA256
Get-FileHash .\DeskMuse-source-v1.1.0.zip -Algorithm SHA256
```

**安全提示**：本版便携包没有代码签名。校验失败、来源可疑或系统提示风险时请停止运行，改为检查源码和构建过程。不要将个人 API Key、用户资料、通知截图或带有登录信息的链接提交到仓库或问题反馈中。

## 许可

- **程序代码**：以 [GNU GPL v3（GPL-3.0-only）](LICENSE) 发布，包含本项目的 Python、Rust、C++ 和构建脚本。允许依照该许可证使用、修改和再分发；分发二进制版本时请同时履行提供对应源码等义务。本项目按现状提供，不附带任何担保。
- **角色美术**：独立授权，允许随项目及其修改版使用和分发，不额外授予独立商业使用权。详见 [角色美术使用说明](ASSETS.md)。
- **第三方依赖**：沿用各自许可，见 [第三方组件说明](THIRD_PARTY.md)。
