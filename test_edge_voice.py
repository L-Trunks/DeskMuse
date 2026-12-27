import asyncio
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtTest import QTest
import desk
import edge_voice as speech


class EdgeVoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=desk.QApplication.instance() or desk.QApplication([])

    def test_slow_response_can_finish_within_90_seconds(self):
        # Advance the asyncio clock without sleeping or contacting a speech service.
        async def responses():
            loop=asyncio.get_running_loop()
            clock=loop.time
            with patch.object(loop,'time',side_effect=lambda:clock()+72):
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                yield {'type':'audio','data':b'voice'}
        with patch('edge_tts.Communicate') as client,patch.object(speech,'decode',side_effect=bytes):
            client.return_value.stream=responses
            data=speech.synthesize('你好',next(iter(speech.VOICES)))
            self.assertEqual(data,b'voice')
            self.assertEqual(client.call_count,1)
            self.assertGreaterEqual(client.call_args.kwargs['receive_timeout'],90)

    def test_stream_decodes_before_end_of_response(self):
        import av,io
        from array import array
        self.assertTrue(hasattr(speech,'stream_pcm'))
        buf=io.BytesIO()
        with av.open(buf,'w',format='mp3',options={'write_xing':'0','id3v2_version':'0'}) as enc:
            stream=enc.add_stream('mp3',rate=24000);stream.layout='mono'
            frame=av.AudioFrame(format='s16',layout='mono',samples=24000);frame.sample_rate=24000
            frame.planes[0].update(array('h',([1000]*40+[-1000]*40)*300).tobytes())
            for packet in stream.encode(frame):enc.mux(packet)
            for packet in stream.encode(None):enc.mux(packet)
        raw=buf.getvalue();pcm=[];early=[]
        async def chunks():
            for i in range(0,len(raw),251):
                yield {'type':'audio','data':raw[i:i+251]}
                if pcm and i<len(raw)//2:early.append(i)
        with patch('edge_tts.Communicate') as client:
            client.return_value.stream=chunks
            speech.stream_pcm('你好',next(iter(speech.VOICES)),pcm.append)
            self.assertEqual(client.call_count,1)
        self.assertTrue(early);self.assertGreater(len(b''.join(pcm)),30000)

    def test_speech_timeout_reaches_interaction_without_raw_error(self):
        w=desk.Desk(None,18081,'test');self.addCleanup(w.exit_app);w.activity.available=False
        with patch.object(speech,'selected',return_value=next(iter(speech.VOICES))),patch('edge_tts.Communicate',side_effect=asyncio.TimeoutError('private fixture')) as client:
            w.bank.prepare(['你好'])
            for _ in range(100):
                QTest.qWait(10)
                if not w.bank.running:break
            self.assertFalse(w.bank.running)
            self.assertIn('超时',w.bank.error)
            self.assertNotIn('private fixture',w.bank.error)
            self.assertEqual(client.call_count,1)

    def test_bubble_waits_for_audio_and_expires_if_worker_is_lost(self):
        w=desk.Desk(None,18081,'test');self.addCleanup(w.exit_app);w.activity.available=False
        w.pet_mode(True);w.show();w.timer.stop();w.mail=desk.Mailbox(w)
        b=w.mail.bubble;b.reply('绯月','你好');b.voice_status('正在配音',True)
        with patch.object(desk.time,'monotonic',return_value=b.start+80) as clock:
            b.step();self.assertTrue(b.waiting and b.isVisible())
            clock.return_value=b.start+125;b.step();self.assertFalse(b.waiting)
            self.assertIn('超时',b.status)
