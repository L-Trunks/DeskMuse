import os,sys,unittest,uuid
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtWidgets import QApplication,QSystemTrayIcon
import desk,persona


def setUpModule():
    global app
    app=QApplication.instance() or QApplication([])


class TrayName(unittest.TestCase):
    def test_current_nickname_follows_costume_and_reverts_for_another_character(self):
        w=desk.Desk(None,18081,'demo');self.addCleanup(w.exit_app);w.activity.available=False
        w.book.save('绯月',persona.Identity(alias='小栖'),{})
        with patch.object(QSystemTrayIcon,'show'):w.install_tray()
        self.assertEqual(w.tray.toolTip(),'DeskMuse · 小栖')
        w.choose(7);self.assertEqual(w.tray.toolTip(),'DeskMuse · 小栖')
        w.choose(1);self.assertEqual(w.tray.toolTip(),'DeskMuse · 闻溪')


@unittest.skipUnless(sys.platform=='win32','Windows startup folder')
class Login(unittest.TestCase):
    def setUp(self):
        import login_start
        self.login=login_start
        self.folder=Path(os.getenv('MUSE_TEST_DATA') or Path.home()/'.deskmuse/tests').resolve()/uuid.uuid4().hex
        self.folder.mkdir(parents=True)
        self.link=self.folder/'DeskMuse.lnk'

    def test_opt_in_is_idempotent_and_keeps_disabled_shortcut(self):
        self.assertFalse(self.login.enabled(self.link))
        self.login.set_enabled(True,self.link);self.assertTrue(self.login.enabled(self.link))
        first=self.link.read_bytes();self.login.set_enabled(True,self.link);self.assertEqual(first,self.link.read_bytes())
        self.login.set_enabled(False,self.link);self.assertFalse(self.link.exists())
        self.assertEqual(first,next(self.folder.glob('*.disabled')).read_bytes())
        self.login.set_enabled(True,self.link);self.assertTrue(self.login.enabled(self.link))
        self.login.set_enabled(False,self.link);self.assertEqual(len(list(self.folder.glob('*.disabled'))),2)

    def test_foreign_shortcut_is_not_updated_or_removed(self):
        self.link.write_bytes(b'not managed')
        for state in (False,True):
            with self.assertRaises(OSError):self.login.set_enabled(state,self.link)
            self.assertEqual(self.link.read_bytes(),b'not managed')

    def test_portable_launch_uses_real_executable_and_no_chat_arguments(self):
        with patch.object(sys,'frozen',True,create=True),patch.object(sys,'executable',str(self.folder/'DeskMuse.exe')):
            exe,args,work=self.login.command()
            self.assertEqual(exe,self.folder/'DeskMuse.exe');self.assertEqual(work,self.folder)
            self.assertEqual(args,'--pet --view work')

    def test_settings_roundtrip_in_test_folder_only(self):
        w=desk.Desk(None,18081,'test');w.activity.available=False;self.addCleanup(w.exit_app)
        with patch.object(self.login,'shortcut',return_value=self.link),patch.object(Path,'home',return_value=self.folder):
            panel=desk.control_center.Center(w,desk.speech,desk.PET_SIZES,desk.EXPRESSIONS,4);self.addCleanup(panel.close)
            self.assertFalse(panel.login.isChecked());panel.login.click();self.assertTrue(self.login.enabled(self.link))
            panel.login.click();self.assertFalse(self.login.enabled(self.link))
