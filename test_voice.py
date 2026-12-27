import io, os, sys, unittest, wave
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
try:
    import voice
except ModuleNotFoundError as exc:
    if exc.name!='voice':raise
    voice=None

class VoiceTests(unittest.TestCase):
    def setUp(self):self.assertIsNotNone(voice,'voice adapter missing')

    def test_malformed_recording_stays_out_of_recognizer(self):
        for data in (b'',b'not audio',b'RIFF'+bytes(100)):
            with self.assertRaises(ValueError):voice.check_recording(data)
        for rate,n in [(8000,8000),(16000,20),(16000,16000*21)]:
            with io.BytesIO() as buf:
                with wave.open(buf,'wb') as w:
                    w.setparams((1,2,rate,0,'NONE',''));w.writeframes(b'\0\0'*n)
                with self.assertRaises(ValueError):voice.check_recording(buf.getvalue())

    def test_lip_envelope_distinguishes_voice_from_pause(self):
        self.assertEqual(voice.mouth(b'\x00\x00'*640),0)
        self.assertGreater(voice.mouth(b'\x00\x20'*640),0.5)

    def test_valid_audio_can_drive_lips_without_speech_engine(self):
        with io.BytesIO() as buf:
            with wave.open(buf,'wb') as w:
                w.setparams((1,2,16000,0,'NONE',''));w.writeframes(b'\x00\x20'*16000)
            voice.check_recording(buf.getvalue())
            with wave.open(io.BytesIO(buf.getvalue())) as wav:
                self.assertGreater(voice.mouth(wav.readframes(640)),.5)

    def test_unconfigured_mic_starts_no_model(self):
        from unittest.mock import patch
        with io.BytesIO() as buf:
            with wave.open(buf,'wb') as w:
                w.setparams((1,2,16000,0,'NONE',''));w.writeframes(bytes(16000))
            with patch.dict(os.environ,{'MUSE_ASR_MODEL':''}),patch.object(voice.subprocess,'run') as run:
                with self.assertRaises(ValueError):voice.listen(buf.getvalue())
                run.assert_not_called()

if __name__=='__main__':unittest.main()
