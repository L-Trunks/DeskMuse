import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import desk
import voice


class Distribution(unittest.TestCase):
    def test_portable_startup_is_visible_pet_unless_chat_requested(self):
        with patch.object(sys, 'frozen', True, create=True):
            self.assertTrue(desk.options([]).pet)
            self.assertFalse(desk.options(['--chat']).pet)
            self.assertFalse(desk.options(['--no-link']).linked)
            self.assertTrue(desk.options(['--no-notices']).no_notices)

    def test_external_recognition_cannot_recursively_launch_executable(self):
        with patch.object(sys, 'frozen', True, create=True), patch.object(voice, 'check_recording'), \
                patch.object(Path, 'is_file', return_value=True), patch.object(voice.subprocess, 'run') as run:
            for interpreter in ('', sys.executable):
                with patch.dict(os.environ, MUSE_ASR_MODEL='fixture', MUSE_ASR_PYTHON=interpreter):
                    with self.assertRaises(ValueError):
                        voice.listen(b'fixture')
            run.assert_not_called()

    def test_public_source_is_ready_to_launch(self):
        self.assertEqual(desk.speech.__name__, 'edge_voice')
        root = Path(__file__).resolve().parent
        for name in ['README.md', 'Start.cmd', 'requirements.txt', 'build_release.py', 'spatial.rs',
                     'notice_win.cpp', 'spatial.dll', 'notice_win.dll', 'art/cast.json', 'art/desk/anchors.json']:
            self.assertTrue((root/name).is_file(), name)
        self.assertEqual(len(list((root/'art/spatial').glob('*.dmesh'))), 30)
        self.assertFalse(list((root/'art').rglob('*.wav')))
        self.assertFalse((root/'personas.json').exists())
