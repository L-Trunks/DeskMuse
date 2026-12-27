"""Playback metering and optional push-to-talk recognition. No speech engine on startup."""
import array
import io
import math
import os
from pathlib import Path
import subprocess
import sys
import wave


def mouth(pcm):
    samples=array.array('h',pcm)
    level=math.sqrt(sum(x*x for x in samples)/max(1,len(samples)))
    return min(1.0,max(0.0,(level-100)/4900)**0.65)


def check_recording(data):
    if not isinstance(data,bytes) or len(data)>650000:raise ValueError('录音过长')
    try:
        with wave.open(io.BytesIO(data)) as w:
            n=w.getnframes()
            if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,16000) or not 3200<=n<=320000:
                raise ValueError('需要 0.2 到 20 秒的 16k 单声道 PCM 录音')
            if len(w.readframes(n))!=n*2:raise ValueError('录音不完整')
    except (wave.Error, EOFError) as exc:raise ValueError('无法解析录音') from exc


def listen(data):
    check_recording(data)
    model=os.getenv('MUSE_ASR_MODEL')
    if not model or not (Path(model)/'model.bin').is_file():raise ValueError('未指定本地 Whisper 模型，仍可用文字聊天')
    interpreter=os.getenv('MUSE_ASR_PYTHON')
    if getattr(sys,'frozen',False) and (not interpreter or Path(interpreter).resolve()==Path(sys.executable).resolve()):
        raise ValueError('便携版语音输入需指定独立的 MUSE_ASR_PYTHON 和 MUSE_ASR_MODEL。')
    cmd=[interpreter or sys.executable,'-I','-B','-X','utf8',str(Path(__file__).resolve()),'recognize',model]
    r=subprocess.run(cmd,input=data,capture_output=True,timeout=75,env=dict(os.environ,HF_HUB_OFFLINE='1'),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if r.returncode:raise RuntimeError('本地识别失败，请核对 faster-whisper 和模型路径')
    text=r.stdout.decode('utf8').strip()
    if not text:raise ValueError('没听清，请再说一遍')
    return text


if __name__=='__main__' and sys.argv[1:2]==['recognize']:
    from faster_whisper import WhisperModel
    data=sys.stdin.buffer.read(650001);check_recording(data)
    # 与显卡上的聊天模型隔离，不加载远程资源。
    asr=WhisperModel(sys.argv[2],device='cpu',compute_type='int8',cpu_threads=4,local_files_only=True)
    segments,_=asr.transcribe(io.BytesIO(data),language='zh',initial_prompt='以下是普通话的简体中文对话。',beam_size=2,condition_on_previous_text=False)
    print(''.join(seg.text for seg in segments))
