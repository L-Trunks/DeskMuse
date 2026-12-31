"""Package a Windows x64 folder with PyInstaller. Run in a dedicated virtual environment."""
import hashlib
import importlib.metadata as meta
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent


def main():
    if sys.platform != 'win32' or sys.maxsize <= 2**32:
        raise SystemExit('Use Windows and x64 Python.')
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python build_release.py NEW_OUTPUT_DIRECTORY')
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=False)
    bundle = out / 'dist' / 'DeskMuse'
    assets = ROOT / 'art'
    for item in assets.rglob('*'):
        if item.is_symlink() or (item.is_file() and item.suffix.lower() not in ('.png','.dmesh','.json')):
            raise SystemExit('Unexpected file in the public artwork directory.')
    if not (ROOT/'edge_voice.py').exists() or 'import edge_voice as speech' not in (ROOT/'desk.py').read_text('utf8'):
        raise SystemExit('Build only from the public source tree.')
    args = [sys.executable, '-I', '-B', '-m', 'PyInstaller', '--onedir', '--windowed',
            '--name', 'DeskMuse', '--noupx', '--log-level', 'WARN',
            '--distpath', str(out/'dist'), '--workpath', str(out/'work'), '--specpath', str(out),
            '--paths', str(ROOT), '--exclude-module', 'faster_whisper', '--exclude-module', 'numpy',
            # IShellLink.GetPath imports this at runtime when returning WIN32_FIND_DATA.
            '--hidden-import', 'win32timezone',
            '--hidden-import', 'win32cred', '--collect-submodules', 'av', '--collect-data', 'edge_tts']
    for asset in ('art','voice.py','spatial.dll','notice_win.dll'):
        args += ['--add-data', str(ROOT/asset)+';'+('art' if asset=='art' else '.')]
    subprocess.run(args+[str(ROOT/'desk.py')],cwd=ROOT,check=True)
    if not (bundle/'DeskMuse.exe').is_file():raise RuntimeError('missing executable')
    for item in ('spatial.dll','notice_win.dll','voice.py','art/cast.json'):
        if (bundle/'_internal'/item).read_bytes() != (ROOT/item).read_bytes():
            raise RuntimeError('missing or changed asset: '+item)
    licenses = bundle/'licenses';licenses.mkdir()
    versions=[]
    for dist in meta.distributions():
        if dist.name.lower() in ('pip','setuptools','pyinstaller-hooks-contrib','altgraph','pefile'):continue
        versions.append(f'{dist.name} {dist.version}')
        for rel in dist.files or ():
            if not rel.name.lower().startswith(('license','copying','gpl-','lgpl-','notice.')):continue
            if rel.suffix.lower() not in ('','.md','.txt','.rst','.bsd','.apache'):continue
            # Wheel metadata may contain multiple different License.txt files, e.g. pywin32.
            if '..' in rel.parts or rel.is_absolute():continue
            if rel.parts[0].endswith('.dist-info'):
                dest=licenses/dist.name/Path(*rel.parts[1:])
            elif rel.name.lower().startswith('notice'):
                dest=licenses/dist.name/rel
            else:continue
            src=Path(dist.locate_file(rel))
            if src.is_file():
                dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest)
    for filename in ('GPL-3.0.txt','LGPL-3.0.txt'):
        shutil.copyfile(ROOT/'third_party'/filename,licenses/filename)
    for name in ('LICENSE.txt','LICENSE_PYTHON.txt'):
        license_file=Path(sys.base_prefix)/name
        if license_file.exists():shutil.copyfile(license_file,licenses/'Python.txt');break
    (licenses/'components.txt').write_text('\n'.join(sorted(versions))+'\n',encoding='utf8')
    for file in ('README.md','preview.png','THIRD_PARTY.md','LICENSE','ASSETS.md'):
        if (ROOT/file).is_file():shutil.copyfile(ROOT/file,bundle/file)
    (bundle/'media').mkdir()
    for name in ('typing','touch','follow','actions','wardrobe','notifications','voice','routine'):
        demo=Path('media')/(name+'.gif')
        shutil.copyfile(ROOT/demo,bundle/demo)
    archive=out/'DeskMuse-Windows-x64.zip'
    with ZipFile(archive,'x',ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(bundle.rglob('*')):
            if f.is_file():z.write(f,f.relative_to(bundle.parent))
    with ZipFile(archive) as z:
        if z.testzip() is not None:raise RuntimeError('zip CRC failed')
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.sha256').write_text(f'{digest}  {archive.name}\n',encoding='ascii')
    print(archive,archive.stat().st_size,digest)


if __name__=='__main__':main()
