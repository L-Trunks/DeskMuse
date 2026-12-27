"""User-initiated routing. Only OS identity and the hub's scoped notification ID select a target."""
import ctypes as c
from dataclasses import dataclass
import json, os, re, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit
from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices

LOCAL='http://127.0.0.1:8795'
SETTINGS='windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel'
PAGES={
    'windowsupdate':'Windows 更新','bluetooth':'蓝牙设置','network-wifi':'无线网络设置',
    'network-status':'网络设置','powersleep':'电源设置','storagesense':'存储设置',
    'windowsdefender':'Windows 安全中心','notifications':'通知设置','sound':'声音设置',
    'display':'显示设置','privacy-notifications':'通知访问权限','':'系统设置',
}
SYSTEM=[
    ('windowsupdate',('windowsupdate','windows.update','updateclient','musnotification')),
    ('bluetooth',('bluetooth','bthprops')),
    ('network-wifi',('wifi','wlan')),
    ('network-status',('network','connectivity')),
    ('powersleep',('battery','power')),
    ('storagesense',('storage','lowdisk')),
    ('windowsdefender',('securityandmaintenance','windowsdefender','securitycenter')),
]
TOPICS=[('windowsupdate',('windows 更新','windows update','系统更新','更新可用')),
        ('bluetooth',('蓝牙','bluetooth')),('network-wifi',('wi-fi','wlan','无线网络')),
        ('storagesense',('存储','磁盘空间','storage')),('sound',('声音','音频','sound')),
        ('powersleep',('电源','电池','battery')),('display',('显示设置','分辨率','display')),
        ('notifications',('通知','notification'))]


@dataclass(frozen=True)
class Action:
    kind:str
    value:str
    label:str


def origin(value):
    if not isinstance(value,str) or re.search(r'[\s@?#\\%]',value):raise ValueError('invalid hub address')
    u=urlsplit(value)
    if u.path not in ('','/'):raise ValueError('invalid hub path')
    if u.scheme=='http' and u.netloc in ('127.0.0.1:8795','localhost:8795'):return 'http://'+u.netloc
    if u.scheme=='https' and re.fullmatch(r'[a-zA-Z0-9-]+\.[a-zA-Z0-9-]+\.ts\.net(?::443)?',u.netloc):return 'https://'+u.hostname
    raise ValueError('unsupported hub destination')


def serve_origin(doc):
    for host,site in doc.get('Web',{}).items():
        proxy=site.get('Handlers',{}).get('/',{}).get('Proxy','')
        if proxy.rstrip('/')==LOCAL:
            try:return origin('https://'+host)
            except ValueError:continue
    return ''


def hub_origin():
    # Resolve only this machine's local Serve route. No credentials or personal host names in the release.
    if sys.platform=='win32':
        exe=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Tailscale'/'tailscale.exe'
        if exe.is_file():
            try:
                result=subprocess.run([str(exe),'serve','status','--json'],stdin=subprocess.DEVNULL,
                      stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=1.5,creationflags=subprocess.CREATE_NO_WINDOW)
                if not result.returncode:return serve_origin(json.loads(result.stdout)) or LOCAL
            except (OSError,subprocess.TimeoutExpired,ValueError,TypeError,AttributeError):pass
    return LOCAL


def registered_id(s):
    if not isinstance(s,str) or not 1<=len(s)<=512 or '..' in s:return False
    if re.search(r'[\x00-\x1f/"<>|?*;&`]',s) or re.search('uninstall|unins[0-9]|卸载',s,re.I):return False
    if '\\' in s:
        # Classic app IDs sometimes look like paths. They are matched, never executed as paths.
        return bool(re.fullmatch(r'(?:[A-Za-z]:|\{[a-fA-F0-9-]{36}\})\\[^:]+\.exe',s,re.I))
    return re.fullmatch(r'[a-zA-Z0-9_{-][a-zA-Z0-9_.!{} -]{0,127}',s) is not None


def action(item):
    if item is None or item.kind=='gesture':return None
    if item.uid=='status:访问被拒绝' or item.uid=='status:待授权':
        return Action('settings','privacy-notifications','通知访问权限')
    if item.uid=='status:不可用':return Action('settings','notifications','通知设置')
    if item.hub:
        if not item.uid.startswith('hub:'):return None
        key=item.uid[4:]
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,128}',key):return None
        label={'session':'打开会话','task':'打开任务'}.get(item.destination,'在天枢查看')
        return Action('hub',key,label)
    app=item.destination
    if not registered_id(app):return None
    identity=app.lower();page=None
    if identity.startswith('windows.systemtoast.'):
        suffix=identity.removeprefix('windows.systemtoast.')
        page=next((p for p,ids in SYSTEM if suffix.startswith(ids)),None)
    if identity in (SETTINGS,'windows.systemtoast.settings','windows.systemtoast.systemsettings'):
        page=next((p for p,terms in TOPICS if any(term in item.title.lower() for term in terms)),'')
    if identity.startswith('microsoft.windows.sechealthui_') or identity.startswith('microsoft.sechealthui_'):
        page='windowsdefender'
    if page is not None:return Action('settings',page,'查看更新' if page=='windowsupdate' else PAGES[page])
    return Action('app',app,'打开应用')


def open_uri(url):return QDesktopServices.openUrl(QUrl(url,QUrl.StrictMode))


def open_app(app):
    if sys.platform!='win32' or not registered_id(app):return False
    fn=c.CDLL(str(Path(__file__).with_name('notice_win.dll'))).open_registered_app
    fn.argtypes=[c.c_wchar_p,c.c_int];fn.restype=c.c_int
    return fn(app,1)==1


def open_source(item):
    op=action(item)
    if not op:return False
    try:
        if op.kind=='hub':return open_uri(origin(hub_origin())+'/?notification='+op.value)
        if op.kind=='settings' and op.value in PAGES:return open_uri('ms-settings:'+op.value)
        if op.kind=='app':return open_app(op.value)
    except (ValueError,OSError,AttributeError,RuntimeError):pass
    return False
