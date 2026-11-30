import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error

spec = importlib.util.spec_from_file_location('naviq', Path(__file__).parents[1] / 'mpu/naviq.py')
n = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        n.STOP.clear()
        self.args = SimpleNamespace(sink='', camera='/dev/video0', model='test', timeout=8, max_age=12)

    def test_no_bluetooth_means_no_photo_or_upload(self):
        with patch.object(n, 'bluetooth_sink', return_value=None), patch.object(n, 'capture') as capture:
            self.assertFalse(n.cycle(self.args, 'test'))
            capture.assert_not_called()

    def test_speaker_and_ambiguous_devices_are_rejected(self):
        for rows in [b'0 alsa_output.speaker\n', b'0 bluez_output.one\n1 bluez_output.two\n']:
            with patch.object(n, 'run', return_value=SimpleNamespace(stdout=rows)):
                self.assertIsNone(n.bluetooth_sink())
        with patch.object(n, 'run', return_value=SimpleNamespace(stdout=b'0 bluez_output.one\n')):
            self.assertEqual(n.bluetooth_sink(), 'bluez_output.one')
            self.assertIsNone(n.bluetooth_sink('alsa_output.speaker'))

    def test_stale_description_is_not_spoken(self):
        with patch.object(n, 'bluetooth_sink', return_value='bluez_output.one'), \
             patch.object(n, 'capture', return_value=b'photo'), \
             patch.object(n, 'recognize', return_value='A person.'), \
             patch.object(n.time, 'monotonic', side_effect=[1, 15]), \
             patch.object(n, 'speak') as speak:
            self.assertFalse(n.cycle(self.args, 'test'))
            speak.assert_not_called()

    def test_network_failure_never_reaches_speech(self):
        with patch.object(n, 'bluetooth_sink', return_value='bluez_output.one'), \
             patch.object(n, 'capture', return_value=b'photo'), \
             patch.object(n, 'recognize', side_effect=n.CloudError()), \
             patch.object(n, 'speak') as speak:
            with self.assertRaises(n.CloudError):
                n.cycle(self.args, 'test')
            speak.assert_not_called()

    def test_transport_error_is_redacted(self):
        with patch.object(n.urllib.request, 'urlopen', side_effect=urllib.error.URLError('private details')):
            with self.assertRaises(n.CloudError) as caught:
                n.recognize(b'photo', 'test', 'test', 8)
            self.assertNotIn('private', str(caught.exception))

    def test_disconnect_after_synthesis_does_not_play(self):
        with patch.object(n, 'run') as run, patch.object(n, 'bluetooth_sink', return_value=None):
            self.assertFalse(n.speak('A person.', 'bluez_output.one'))
            self.assertEqual(run.call_count, 1)


if __name__ == '__main__':
    unittest.main()
