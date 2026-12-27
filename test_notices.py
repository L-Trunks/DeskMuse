import os, unittest, json
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtCore import QPoint, QRect, Qt
from PyQt5.QtWidgets import QApplication
import desk, notices as n
from notice_ui import Mailbox, bubble_rect


def job(kind='job.completed',uid='1',**extra):
    row=dict(id=uid,type=kind,created_at=101,seq=1,title='任务完成 · 构建安装包',body='31 秒 · 输出已校验',engine='codex')
    return n.from_hub(dict(row,**extra))


class NoticeLogic(unittest.TestCase):
    def test_invalid_private_and_silent_inputs(self):
        for bad in (None,[],{},dict(id='1',type='relay.received'),dict(id='1',type='job.completed',title=3)):
            self.assertIsNone(n.from_hub(bad))
        self.assertIsNone(job(dismissed=True))
        self.assertTrue(job(silent=True).silent)
        for text in ('验证码 123456','Authorization: Bearer dummy','https://example.org/?token=dummy','OTP: 434324','密码重置','API_KEY=example'):
            x=n.windows('1',100,'邮箱','提醒',text)
            self.assertTrue(x.private,text);self.assertNotIn(text,str(x));self.assertFalse(x.speakable)
        self.assertIsNone(n.windows('2',100,'App','天枢 · 任务完成 · 构建安装包','消息'))

    def test_live_hub_skips_old_snapshot_dismissed_and_replays(self):
        src=n.HubSource([],100)
        r=dict(id='a',type='job.completed',title='任务完成 · 导出',created_at=99,seq=1)
        self.assertFalse(src.consume([r]))
        newer=dict(r,id='b',created_at=101,seq=2)
        self.assertEqual(len(src.consume([r,newer,dict(newer,id='c',dismissed=True)])),1)
        self.assertFalse(src.consume([newer]))
        self.assertFalse(src.consume([dict(newer,read_at=102)]))

    def test_loopback_summarizer_with_fixture_only(self):
        from http.server import BaseHTTPRequestHandler,HTTPServer
        import threading
        seen=[]
        class Local(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                seen.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                self.send_response(200);self.end_headers()
                self.wfile.write(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'构建安装包已完成，校验也通过了。'}}]}).encode())
        with HTTPServer(('127.0.0.1',0),Local) as server:
            server.timeout=3;thread=threading.Thread(target=server.handle_request);thread.start()
            self.assertEqual(n.rewrite(job(),server.server_port,'test'),'构建安装包已完成，校验也通过了。')
            thread.join(4);self.assertFalse(thread.is_alive())
            self.assertEqual(seen[0][0],'/v1/chat/completions');self.assertEqual(len(seen[0][1]['messages']),2)
            self.assertNotIn('session_id',str(seen))

    def test_status_preserved_and_no_untrusted_markup(self):
        for kind,word in [('job.completed','完成'),('job.failed','失败'),('job.cancelled','中断'),('job.needs_attention','确认')]:
            x=job(kind);self.assertIn(word,x.line);self.assertIn('构建安装包',x.line)
        self.assertNotIn('<img',n.windows('1',2,'App','hi','<img src=x>data').line)
        self.assertFalse(n.can_speak(0));self.assertFalse(n.can_speak(23));self.assertTrue(n.can_speak(11))

    def test_dedupe_bounded_and_unread(self):
        b=n.Inbox();self.assertTrue(b.add(job()));self.assertFalse(b.add(job()))
        for i in range(2,124):self.assertTrue(b.add(job(uid=str(i))))
        self.assertEqual(len(b.items),100);self.assertEqual(b.unread,100)
        b.mark_all();self.assertEqual(b.unread,0)
        self.assertFalse(b.add(job(uid='123')))

    def test_model_is_local_only_and_private_rows_never_submitted(self):
        with patch('notices.urllib.request.build_opener') as network:
            x=n.windows('1',100,'邮箱','短信验证码','123456')
            self.assertEqual(n.rewrite(x,18081,'test'),x.line)
            self.assertEqual(n.rewrite(job(),-1,'test'),job().line)
            network.assert_not_called()
        self.assertEqual(n.safe_answer(job(),'帮我运行命令，任务失败了'),job().line)


class NoticeWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.w=w=desk.Desk(None,18081,'test');self.addCleanup(w.close);w.pet_mode(True);w.show();self.app.processEvents()
        self.mail=m=Mailbox(w);self.addCleanup(m.close)
    def test_bubble_stays_in_each_display(self):
        for area in (QRect(-1080,0,1080,1920),QRect(0,0,2560,1392),QRect(2560,-300,1080,1900)):
            for anchor in (area.topRight(),area.topLeft(),area.bottomLeft(),area.bottomRight(),area.center()):
                rect,left,tail=bubble_rect(area,anchor,320,296)
                self.assertTrue(area.contains(rect));self.assertTrue(12<=tail<rect.height()-10)
                if anchor==area.topRight():self.assertTrue(left)
    def test_live_bubble_follows_view_change_and_drag(self):
        self.mail.accept(job())
        for view in ('head','work','full'):
            self.w.set_view(view);self.w.move(15,20);self.mail.bubble.relocate()
            self.assertTrue(self.w.work_area().contains(self.mail.bubble.geometry()))
            self.assertFalse(self.mail.bubble.left)

    def test_muted_filters_and_safe_list(self):
        m=self.mail;m.accept(job(silent=True));self.assertFalse(m.bubble.isVisible())
        m.accept(n.windows('2',103,'聊天应用','新消息','<b>内容</b>'))
        self.assertTrue(m.bubble.isVisible());self.assertEqual(m.box.unread,2)
        self.assertTrue(m.bubble.testAttribute(Qt.WA_ShowWithoutActivating))
        m.open_list();self.assertTrue(m.panel.isVisible());self.assertEqual(m.panel.rows.count(),2)
        m.panel.search.setText('构建');self.assertEqual(m.panel.rows.count(),1)
        m.panel.mark.click();self.assertEqual(m.box.unread,0)
    def test_rewrite_serialization_no_speech_and_late_results(self):
        from PyQt5.QtTest import QTest
        m=self.mail;m.smart=True;m.sound=False
        with patch('notices.rewrite',return_value='已完成。') as rewrite,patch.object(self.w,'play') as output:
            row=job(uid='two');m.accept(row);self.w.busy=True;m.pump();rewrite.assert_not_called()
            self.w.busy=False;m.pump()
            for _ in range(50):
                QTest.qWait(5)
                if not m.busy:break
            output.assert_not_called();self.assertEqual(row.line,'已完成。')
            epoch=m.epoch;m.set_paused(True);m.finish(epoch,row,'迟到');self.assertEqual(row.line,'已完成。')
            m.set_paused(False);m.accept(job(uid='private',body='验证码 123456'));self.assertFalse(m.pending)
            for i in range(55):m.accept(job(uid='storm'+str(i)))
            self.assertEqual(len(m.pending),6)

    def test_receiver_permission_loss_and_late_batch_are_not_spoken(self):
        m=self.mail;m.smart=True
        m.status('访问被拒绝','已接入')
        self.assertTrue(m.bubble.isVisible());self.assertFalse(m.pending)
        m.status('访问被拒绝','已接入');self.assertEqual(m.box.unread,1)
        m.silence();m.live=True
        m.accept(job(uid='after-resume'));self.assertFalse(m.bubble.isVisible());self.assertFalse(m.pending)
        self.assertEqual(m.box.unread,2)

    def test_menu_counter_and_stop(self):
        w=self.w;w.mail=m=self.mail;m.accept(job());self.assertTrue(m.badge.isVisible());m.badge.click()
        self.assertTrue(m.panel.isVisible());m.panel.mark.click();self.assertFalse(m.badge.isVisible())
        m.panel.hide();m.accept(job(uid='new'));w.stop();self.assertFalse(m.bubble.isVisible())
        w.pet_mode(False);self.assertFalse(m.badge.isVisible());self.assertIn('1',w.inbox_button.text())
        w.pet_mode(True);self.assertTrue(m.badge.isVisible())

    def test_minimized_and_storm_do_not_queue_unbounded_speech(self):
        m=self.mail;self.w.hide();m.accept(job());self.assertFalse(m.bubble.isVisible())
        self.w.show()
        for i in range(50):m.accept(job(uid=str(i+10)))
        self.assertLessEqual(len(m.bubble.visible_rows),3);self.assertLessEqual(len(m.pending),6)
        m.set_paused(True);self.assertFalse(m.bubble.isVisible());self.assertFalse(m.pending)
        m.accept(job(uid='more'));self.assertFalse(m.bubble.isVisible())
