import os,unittest,time,json
from unittest.mock import patch,MagicMock
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtCore import Qt,QPoint
from PyQt5.QtTest import QTest
import desk,notices as n,notice_links as links


def task(uid='abc123',kind='task'):
    return n.from_hub(dict(id=uid,seq=1,created_at=time.time(),type='job.completed',title='任务完成 · 本地示例',body='已完成',action={'kind':kind,'session_id':'not-in-url','job_id':'not-in-url','url':'https://invalid.example'}))

class LinkRules(unittest.TestCase):
    def test_invalid_hub_urls_and_identifiers(self):
        for bad in ['https://user@foo.ts.net','https://evil.example','http://example.org','http://localhost:8795/?key=a','http://127.0.0.1:8795/#secret','https://a.ts.net/../../','file:///tmp/a','http://127.0.0.1.evil:8795']:
            with self.assertRaises(ValueError):links.origin(bad)
        for uid in ['../x','X?login=1','a&b','https://example.com','a'*129]:
            self.assertIsNone(links.action(task(uid)))
    def test_private_https_and_local_fallback_only(self):
        doc={'Web':{'host.local-test.ts.net:443':{'Handlers':{'/':{'Proxy':'http://127.0.0.1:8795'}}}}}
        self.assertEqual(links.serve_origin(doc),'https://host.local-test.ts.net')
        doc['Web']['host.local-test.ts.net:443']['Handlers']['/']['Proxy']='http://127.0.0.1:9090'
        self.assertFalse(links.serve_origin(doc))
        for kind in ['session','task','other']:
            item=task('N-123_ABC',kind);op=links.action(item);self.assertIsNotNone(op)
            with patch.object(links,'hub_origin',return_value='http://127.0.0.1:8795'),patch.object(links,'open_uri',return_value=True) as launch:
                self.assertTrue(links.open_source(item));launch.assert_called_once_with('http://127.0.0.1:8795/?notification=N-123_ABC')
    def test_only_native_id_drives_app_activation(self):
        for target in ('','https://fake','C:/evil.exe','../evil','bad" /run','x\ncmd'):
            self.assertIsNone(links.action(n.windows('1',12,'设置','打开蓝牙','ms-settings:bluetooth',target)))
        good='Example.App_abcd!App';item=n.windows('2',100,'邮件','标题','https://fake',good)
        with patch.object(links,'open_app',return_value=True) as launch,patch.object(links,'open_uri') as url:
            self.assertTrue(links.open_source(item));launch.assert_called_once_with(good);url.assert_not_called()
    def test_classic_identity_is_an_opaque_lookup_key_not_a_command(self):
        app=r'{AABBCCDD-1234-1234-5678-ABCDEFABCDEF}\Example App\client.exe'
        item=n.windows('classic',100,'聊天','标题','正文',app)
        with patch.object(links,'open_app',return_value=True) as activate,patch.object(links,'open_uri') as uri:
            self.assertTrue(links.open_source(item));activate.assert_called_once_with(app);uri.assert_not_called()
        for invalid in (r'\\server\share\app.exe',r'C:\tmp\..\x.exe',r'C:\tmp\x.exe --param',r'C:\tmp\uninstall.exe',r'C:\tmp\item.bat'):
            self.assertFalse(links.registered_id(invalid))

    def test_settings_targets_are_static_and_system_only(self):
        with patch.object(links,'open_uri',return_value=True) as launch:
            x=n.windows('3',100,'Windows','安全更新可用','重启','Windows.SystemToast.WindowsUpdate.Notification')
            self.assertTrue(links.open_source(x));launch.assert_called_with('ms-settings:windowsupdate')
            x=n.windows('4',100,'系统设置','蓝牙设备','连接','windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel')
            self.assertTrue(links.open_source(x));launch.assert_called_with('ms-settings:bluetooth')
        with patch.object(links,'open_uri') as url,patch.object(links,'open_app',return_value=False) as app:
            item=n.windows('5',100,'Windows','蓝牙设备','ms-settings:bluetooth','SomeChatApp')
            self.assertFalse(links.open_source(item));url.assert_not_called();app.assert_called_once()
    def test_sensitive_text_never_becomes_link_or_announcement(self):
        item=n.windows('6',100,'邮件','验证码','123456','Example.Mail!Mail');self.assertTrue(item.private)
        self.assertNotIn('123456',repr(item));self.assertFalse(item.speakable)
        self.assertNotIn('Example.Mail',repr(item));self.assertEqual(links.action(item).value,'Example.Mail!Mail')

class LinkUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=desk.QApplication.instance() or desk.QApplication([])
    def setUp(self):
        w=self.w=desk.Desk(None,18081,'test');w.activity.available=False;w.pet_mode(True);w.show();self.addCleanup(w.exit_app);self.app.processEvents();w.timer.stop()
        self.m=w.mail=desk.Mailbox(w);self.m.sound=False
    def wait_open(self):
        for _ in range(60):
            if self.m.opening is None:break
            QTest.qWait(10)
        self.assertIsNone(self.m.opening)
    def test_click_selects_correct_stacked_row_and_only_marks_it(self):
        m=self.m;rows=[task(str(i)) for i in range(3)]
        with patch.object(links,'open_source',return_value=True) as launch:
            for x in rows:m.accept(x)
            launch.assert_not_called();QTest.qWait(310)
            QTest.mouseClick(m.bubble,Qt.LeftButton,pos=QPoint(150,112));self.wait_open();launch.assert_called_once_with(rows[1])
            self.assertEqual([x.read for x in rows],[False,True,False]);self.assertEqual(m.box.unread,2)
            self.assertFalse(m.panel.isVisible())
    def test_detail_and_open_controls_are_independent(self):
        m=self.m;x=task();m.accept(x);m.open_list();m.panel.open_item(m.panel.rows.item(0))
        with patch.object(links,'open_source',return_value=True) as launch:
            self.assertTrue(m.panel.go.isVisible());launch.assert_not_called();m.panel.go.click();self.wait_open();launch.assert_called_once_with(x)
    def test_failure_or_missing_target_opens_correct_detail(self):
        m=self.m;x=task();m.accept(x);QTest.qWait(320)
        with patch.object(links,'open_source',return_value=False):QTest.mouseClick(m.bubble,Qt.LeftButton,pos=QPoint(140,44));self.wait_open()
        self.assertTrue(m.panel.isVisible());self.assertIs(m.panel.current,x);self.assertIn('未能',m.panel.feedback.text())
    def test_duplicate_click_during_shell_start_is_ignored(self):
        import threading
        m=self.m;item=task();m.accept(item);gate=threading.Event();self.addCleanup(gate.set)
        def delayed(row):gate.wait(.5);return True
        with patch.object(links,'open_source',side_effect=delayed) as launch:
            m.activate(item);self.assertFalse(item.read);m.activate(item);gate.set()
            for _ in range(50):
                QTest.qWait(10)
                if item.read:break
            self.assertTrue(item.read);self.assertEqual(launch.call_count,1)

    def test_new_row_arriving_during_press_cannot_open_wrong_app(self):
        m=self.m;m.accept(task());QTest.qWait(310)
        with patch.object(links,'open_source') as launch:
            QTest.mousePress(m.bubble,Qt.LeftButton,pos=QPoint(143,45));m.accept(task('next'));QTest.mouseRelease(m.bubble,Qt.LeftButton,pos=QPoint(143,45));launch.assert_not_called()
