"""Optional Windows login shortcut. Never modify another program's startup entry."""
from pathlib import Path
import subprocess,sys,uuid

LABEL='DeskMuse · 登录后启动'


def shortcut():
    from win32com.shell import shell,shellcon
    return Path(shell.SHGetFolderPath(0,shellcon.CSIDL_STARTUP,0,0))/'DeskMuse.lnk'


def command():
    exe=Path(sys.executable).resolve()
    if getattr(sys,'frozen',False):return exe,'--pet --view work',exe.parent
    script=Path(__file__).resolve().with_name('desk.py')
    args=subprocess.list2cmdline(['-I','-B','-X','utf8',str(script),'--pet','--view','work'])
    return exe.with_name('pythonw.exe'),args,script.parent


def _link():
    import pythoncom
    from win32com.shell import shell
    return pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)


def enabled(path=None):
    import pythoncom
    path=path or shortcut()
    if path.is_symlink():raise OSError('快捷方式路径被占用。')
    if not path.exists():return False
    try:
        link=_link();link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
        if link.GetDescription()!=LABEL:raise OSError('存在同名启动项，未改动。')
        exe,args,work=command()
        return (Path(link.GetPath(4)[0]),link.GetArguments(),Path(link.GetWorkingDirectory()))==(exe,args,work)
    except pythoncom.com_error as exc:raise OSError('无法读取现有启动项。') from exc


def set_enabled(value,path=None):
    import pythoncom
    folder=path.parent if path else Path.home()/'.deskmuse'/'startup'
    path=path or shortcut()
    current=enabled(path)
    if current==value:return
    folder.mkdir(parents=True,exist_ok=True)
    if value:
        exe,args,work=command()
        if not exe.is_file():raise OSError('找不到启动程序。')
        link=_link();link.SetPath(str(exe));link.SetArguments(args);link.SetWorkingDirectory(str(work));link.SetDescription(LABEL)
        pending=folder/('DeskMuse-'+uuid.uuid4().hex+'.pending')
        link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(pending),True)
        if not enabled(pending):raise OSError('快捷方式校验失败。')
    if path.exists():
        # Keep an inert copy outside the active .lnk name when opting out or moving the app.
        saved=folder/('DeskMuse-'+uuid.uuid4().hex+'.disabled')
        path.rename(saved)
    else:saved=None
    if value:
        try:pending.rename(path)
        except OSError:
            if saved and not path.exists():saved.rename(path)
            raise
