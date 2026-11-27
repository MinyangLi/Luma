import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from uuid import uuid4

from luma_agent.recordings import analyze_recording, MAX_UPLOAD_BYTES
from luma_agent.schema import ValidationError


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.rid = str(uuid4())
        self.content_type = 'multipart/form-data; boundary=LumaBoundary'
        self.clip = b'\x1aE\xdf\xa3\x00\xffcamera-bytes'
        self.body = (f'--LumaBoundary\r\nContent-Disposition: form-data; name="request_id"\r\n\r\n{self.rid}\r\n'
                     '--LumaBoundary\r\nContent-Disposition: form-data; name="clip"; filename="recording.webm"\r\n'
                     'Content-Type: video/webm\r\n\r\n').encode() + self.clip + b'\r\n--LumaBoundary--\r\n'
        self.answer = dict(request_id=self.rid, emotion=None, status='uncertain', confidence=None,
                           activity_level=None, sources=[])

    def test_original_recording_is_forwarded_and_uncertain_is_not_fabricated(self):
        def upstream(request, timeout):
            self.assertEqual(request.data, self.body)
            self.assertEqual(request.full_url, 'http://127.0.0.1:8765/api/v1/emotion/analyze')
            return io.BytesIO(json.dumps(self.answer).encode())
        with patch('luma_agent.recordings.urlopen', side_effect=upstream):
            self.assertEqual(analyze_recording(self.body, self.content_type), {'perception': self.answer})

    def test_rejects_missing_fields_oversize_and_nonmultipart_before_contacting_a(self):
        with patch('luma_agent.recordings.urlopen') as upstream:
            for body,ctype in [(b'{}','application/json'), (self.body.replace(b'name="clip"',b'name="wrong"'),self.content_type),
                               (b'x'*(MAX_UPLOAD_BYTES+1),self.content_type)]:
                with self.assertRaises(ValidationError): analyze_recording(body,ctype)
            upstream.assert_not_called()

    def test_a_error_reaches_frontend_and_unavailable_service_is_actionable(self):
        problem=HTTPError('local',400,'Bad clip',{},io.BytesIO(json.dumps({'error':{'message':'视频须为 2–10 秒'}}).encode()))
        with patch('luma_agent.recordings.urlopen',side_effect=problem):
            with self.assertRaisesRegex(ValidationError,'2–10'): analyze_recording(self.body,self.content_type)
        with patch('luma_agent.recordings.urlopen',side_effect=URLError('unavailable')):
            with self.assertRaisesRegex(ValidationError,'8765'): analyze_recording(self.body,self.content_type)

    def test_response_must_match_this_recording(self):
        self.answer['request_id']=str(uuid4())
        with patch('luma_agent.recordings.urlopen',return_value=io.BytesIO(json.dumps(self.answer).encode())):
            with self.assertRaisesRegex(ValidationError,'编号不匹配'): analyze_recording(self.body,self.content_type)
