@echo off
setlocal
pushd "%~dp0" || exit /b 1
python -I -B -X utf8 -c "import sys; assert sys.version_info >= (3,10); from PyQt5 import QtMultimedia,QtWidgets; from PIL.Image import Transform,Resampling" 2>nul
if errorlevel 1 (
  echo DeskMuse requires Python 3.10+, PyQt5 with QtMultimedia and Pillow 9.1+.
  echo In a separate Python environment, run: python -m pip install PyQt5 "Pillow>=9.1"
  pause
  popd
  exit /b 1
)
echo DeskMuse - Windows / Python 3.10+
echo Right-click for views, outfits and gestures. Double-click to chat.
echo Choose a startup view: --view full, --view work, or --view head.
echo In desk view, typing automatically animates the hands and lights the corresponding keys.
echo Physical key positions are visible to observers. Right-click to pause, or start with --no-link.
echo Notifications: Windows and local Tianshu, session only. Use --no-notices to opt out.
echo Short alerts from 08:00 to 23:00. No automatic upload. Select a message to read its content.
echo Microsoft Edge online speech: optional. Install edge-tts and av in the same environment.
echo Missing built-in lines use the selected online voice and are cached per voice.
echo Private lines require confirmation.
echo Windows Do Not Disturb is a separate system setting and stays on after exit.
echo Use --chat to open the chat panel on startup.
echo Chat: choose a protocol, base URL and model in the chat window. Remote requests require confirmation.
echo API keys stay in Windows Credential Manager via pywin32. Each endpoint uses a separate entry.
echo Built-in gestures and short greetings never send user messages to the chat service.
echo For a local OpenAI-compatible server with no custom profile, use:
echo   .\Start.cmd --chat --port 18081 --model your-model-alias
echo Voice input: set MUSE_ASR_MODEL to a local faster-whisper model folder.
echo   MUSE_ASR_PYTHON optionally selects a Python with faster-whisper installed.
echo No offline synthesis or fallback. Without an online voice, the companion stays silent.
echo Preference cards are saved locally in your home folder under .deskmuse.
python -I -B -X utf8 desk.py --pet %*
set "desk_status=%errorlevel%"
if not "%desk_status%"=="0" pause
popd
exit /b %desk_status%
