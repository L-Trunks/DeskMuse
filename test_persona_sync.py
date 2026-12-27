import io, os, unittest, uuid, wave
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog, QCheckBox, QPushButton
from PyQt5.QtCore import QTimer, Qt
import desk, persona, replies


def path():
    return Path(os.environ.get('MUSE_TEST_DATA') or Path.home()/'.deskmuse/tests')/uuid.uuid4().hex/'personas.json'


def clip(value):
    out=io.BytesIO()
    with wave.open(out,'wb') as f:
        f.setparams((1,2,16000,0,'NONE',''))
        f.writeframes(value*4000)
    return out.getvalue()


class PersonaSync(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        w=self.w=desk.Desk(path().with_name('notes.json'),18081,'demo')
        self.addCleanup(w.exit_app);w.activity.available=False;w.pet_mode(True);w.show();w.timer.stop()
        w.mail=desk.Mailbox(w);w.hover_enabled=False
        for mock in (patch.object(desk.speech,'selected',return_value='test-voice'),
                     patch.object(w.mail,'allow_interaction_audio',return_value=True)):
            mock.start();self.addCleanup(mock.stop)
        synth=patch.object(desk.speech,'synthesize',return_value=clip(b'AB'))
        consent=patch.object(desk.speech,'confirm',return_value=False)
        self.synth=synth.start();self.confirm=consent.start()
        self.addCleanup(synth.stop);self.addCleanup(consent.stop)

    def center(self):
        d=desk.control_center.Center(self.w,desk.speech,desk.PET_SIZES,desk.EXPRESSIONS,2)
        self.addCleanup(d.close);d.show();self.app.processEvents();return d

    def sync(self,d,replace=False,cancel=False):
        self.assertTrue(hasattr(d.role,'sync_btn'))
        def choose():
            dialog=self.app.activeModalWidget()
            if not isinstance(dialog,QDialog):return
            if cancel:dialog.reject();return
            if replace:dialog.findChild(QCheckBox,'replaceProfiles').setChecked(True)
            ok=dialog.findChild(QPushButton,'applyProfiles')
            if ok.isEnabled():ok.click()
            else:dialog.reject()
        QTimer.singleShot(20,choose);d.role.sync_btn.click()

    def test_fill_empty_preserves_existing_identity_lines_and_unsaved_draft(self):
        w=self.w;book=w.book
        book.save('闻溪',persona.Identity(alias='溪溪',pet='原人设',tone='简洁'),{'hello':['早呀']})
        book.save('夜蔷',persona.Identity(alias='晚晚'),{'arm':['碰到啦']})
        d=self.center();d.try_on(3);d.role.pet.setPlainText('未保存');d.try_on(8);d.try_on(0)
        d.role.pet.setPlainText('星舰领航员');d.role.tone.setCurrentText('温柔');d.role.alias.setText('小月')
        d.role.script.setPlainText('你好呀');self.sync(d)
        stored=persona.Book(book.path)
        self.assertEqual(set(stored.people),{'夜蔷','闻溪','绯月','千绫','青萝'})
        self.assertEqual(stored.get('闻溪'),persona.Identity(alias='溪溪',pet='原人设',tone='简洁'))
        self.assertEqual(stored.lines('闻溪'),{'hello':['早呀']})
        self.assertEqual(stored.lines('夜蔷'),{'arm':['碰到啦']});self.assertEqual(stored.get('夜蔷').alias,'晚晚')
        self.assertEqual(stored.lines('绯月'),{'hello':['你好呀']});self.assertFalse(stored.lines('千绫'))
        d.try_on(3);self.assertEqual(d.role.pet.toPlainText(),'未保存')
        d.try_on(8);self.assertEqual(d.role.pet.toPlainText(),'星舰领航员');self.assertEqual(d.role.tone.currentText(),'温柔')
        d.role.pet.setPlainText('青萝独有');d.role.save_btn.click();self.assertEqual(w.identity().pet,'青萝独有')
        self.assertEqual(book.get('绯月').pet,'星舰领航员');self.synth.assert_not_called()

    def test_replace_requires_explicit_opt_in_and_keeps_nicknames(self):
        w=self.w;w.book.save('闻溪',persona.Identity(alias='小溪',pet='保留'),{'hello':['在呢']})
        d=self.center();d.role.pet.setPlainText('共同人设');before=w.book.path.read_bytes()
        self.sync(d,cancel=True);self.assertEqual(w.book.path.read_bytes(),before)
        self.sync(d,replace=True);book=persona.Book(w.book.path)
        self.assertEqual(len(book.people),6);self.assertEqual({r.pet for r in book.people.values()},{'共同人设'})
        self.assertEqual(book.get('闻溪').alias,'小溪');self.assertEqual(book.lines('闻溪'),{'hello':['在呢']})

    def test_stale_editor_cannot_erase_roles_added_on_disk(self):
        book=self.w.book;other=persona.Book(book.path);other.save('青萝',persona.Identity(pet='新设置'),{})
        with self.assertRaises(ValueError):book.save('绯月',persona.Identity(pet='其他'),{})
        self.assertEqual(persona.Book(book.path).get('青萝').pet,'新设置')

    def test_saving_call_requests_only_prefix_once_then_prepends_audio(self):
        w=self.w;d=self.center();self.confirm.return_value=True;d.role.call.setText('队长');d.role.save_btn.click()
        for _ in range(100):
            if not w.bank.running:break
            QTest.qWait(10)
        self.synth.assert_called_once_with('队长，','test-voice');d.role.save_btn.click();self.assertEqual(self.confirm.call_count,1)
        phrase=replies.LINES['hello'][0];w.book.store_audio(desk.speech.LABEL,'test-voice',phrase,clip(b'CD'))
        w.mail.live=True
        with patch.object(w.deck,'draw',return_value=('hello-00',phrase)),patch.object(w,'play') as play:
            for chat in (False,True):
                if chat:w.pet_mode(False)
                w.fixed_line('hello',chat=chat)
                with wave.open(io.BytesIO(play.call_args.args[0])) as f:
                    self.assertEqual(f.readframes(8000),b'AB'*4000+b'CD'*4000)
            self.assertEqual(play.call_count,2)
        self.assertEqual(self.synth.call_count,1)

    def test_declined_prefix_never_sends_name_or_silently_plays_partial_line(self):
        w=self.w;d=self.center();d.role.call.setText('队长');d.role.save_btn.click();w.mail.live=True
        phrase=replies.LINES['arm'][0];w.book.store_audio(desk.speech.LABEL,'test-voice',phrase,clip(b'XY'))
        with patch.object(w.deck,'draw',return_value=('arm-00',phrase)),patch.object(w,'play') as play:
            w.fixed_line('arm');play.assert_not_called();self.synth.assert_not_called()
            self.assertEqual(w.mail.bubble.visible_rows[-1].line,'队长，'+phrase)
            self.assertIn('称呼',w.mail.bubble.status)
        self.assertEqual(self.confirm.call_count,1)

    def test_existing_profile_can_authorize_from_bubble_and_replay_same_line(self):
        w=self.w;w.book.save('绯月',persona.Identity('队长'),{});w.mail.live=True
        phrase=replies.LINES['arm'][0];w.book.store_audio(desk.speech.LABEL,'test-voice',phrase,clip(b'XY'))
        with patch.object(w.deck,'draw',return_value=('arm-00',phrase)) as draw,patch.object(w,'play') as play:
            w.fixed_line('arm');self.confirm.assert_not_called();self.synth.assert_not_called()
            self.confirm.return_value=True;QTest.mouseClick(w.mail.bubble,Qt.LeftButton)
            for _ in range(60):
                QTest.qWait(10)
                if play.called:break
            self.synth.assert_called_once_with('队长，','test-voice');self.assertEqual(draw.call_count,1)
            with wave.open(io.BytesIO(play.call_args.args[0])) as f:
                self.assertEqual(f.readframes(8000),b'AB'*4000+b'XY'*4000)
