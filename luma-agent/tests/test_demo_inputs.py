import io
import json
import re
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from luma_agent.demo_inputs import analyze_video, publish_video_results
from luma_agent.schema import ValidationError


class DemoInputTests(unittest.TestCase):
    def test_unselected_path_is_rejected_before_network_access(self):
        with patch('luma_agent.demo_inputs.urlopen') as open_request:
            for name in ('../../.env', 'http://example.com/video.mp4', 'unknown.mp4', None):
                with self.assertRaises(ValidationError):
                    analyze_video({'filename': name})
            open_request.assert_not_called()

    def test_original_video_and_actual_response_are_preserved(self):
        filename = '01-01-03-02-01-01-01.mp4'
        actual = {}
        def service(request, timeout):
            self.assertEqual(request.full_url, 'http://127.0.0.1:8765/api/v1/emotion/analyze')
            self.assertIn(b'name="clip"', request.data)
            self.assertIn(filename.encode(), request.data)
            self.assertIn(b'ftyp', request.data)
            rid = re.search(b'name="request_id"\r\n\r\n([^\r]+)', request.data)[1].decode()
            actual.update(request_id=rid, emotion='neutral', status='estimated', confidence=.72,
                          activity_level=None, sources=['voice'])
            return io.BytesIO(json.dumps(actual).encode())
        with patch('luma_agent.demo_inputs.urlopen', side_effect=service):
            result = analyze_video({'filename': filename})
        # A's estimate must never be replaced with the clip's dataset label.
        self.assertEqual(result['perception'], actual)
        self.assertEqual(result['perception']['emotion'], 'neutral')

    def test_publish_requires_actual_execution_and_keeps_previous_results_on_failure(self):
        base = {'brightness': 65, 'temperature': 4000, 'color': '#EDC58C'}
        target = {'brightness': 30, 'temperature': 2600, 'color': '#C99A6B'}
        states = {}
        for name in ('happy', 'sad', 'angry'):
            states[name] = dict(user_id=name, session_id=name, analysis={'status': 'ready'},
                                perception={'emotion': name}, actual_light=target, rated_commands=[], memory_jobs={},
                                command={'status': 'applied', 'target': target}, scene_references={'render_context': {}},
                                agent_result={'engine': 'vision_llm', 'decision': 'propose', 'target': target,
                                              'audit': {'image_count': 9, 'model_input': {'context': {'perception': {'emotion': name}}}}})
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); directory = root / 'results/video-demo'; directory.mkdir(parents=True)
            (directory / 'cases.json').write_text(json.dumps([{'id': n, 'user_id': n} for n in states]))
            output = directory / 'results.json'; output.write_text('previous verified results')
            sim = SimpleNamespace(state=lambda sid: deepcopy(states[sid]))
            payload = {'sessions': {name: name for name in states}}
            states['sad']['command']['status'] = 'pending'
            with patch('luma_agent.demo_inputs.ROOT', root):
                with self.assertRaises(ValidationError): publish_video_results(payload, sim)
                self.assertEqual(output.read_text(), 'previous verified results')
                states['sad']['command']['status'] = 'applied'
                saved = publish_video_results(payload, sim)
            self.assertEqual(saved['case_count'], 3)
            data = json.loads(output.read_text())
            self.assertEqual(data['reference'], base)
            self.assertEqual([r['actual_light'] for r in data['cases']], [target] * 3)


if __name__ == '__main__':
    unittest.main()
