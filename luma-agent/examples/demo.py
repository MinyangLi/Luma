"""Inspect an actual v3 session; never manufacture images or feedback.
Usage: python3 -B examples/demo.py SESSION_ID [http://127.0.0.1:8787]
The session id is visible under the page's 接口状态 button.
"""
import json
import sys
import urllib.request
import urllib.parse

if len(sys.argv) < 2:
    raise SystemExit('先在主页生成建议并采图，再运行：python3 -B examples/demo.py SESSION_ID')
base = sys.argv[2] if len(sys.argv) > 2 else 'http://127.0.0.1:8787'
url = base + '/v1/export?session_id=' + urllib.parse.quote(sys.argv[1], safe='')
with urllib.request.urlopen(url, timeout=15) as response:
    exported = json.load(response)
state = exported['state']; result = state.get('agent_result') or {}
print(json.dumps({'session_id':state['session_id'],'engine':result.get('engine'),
                  'model':result.get('model'),'actual_light':state['actual_light'],
                  'target':result.get('target'),'reason':result.get('reason'),
                  'reference_images':state.get('scene_references'),
                  'feedback_scale':result.get('feedback_scale'),'memory_jobs':state['memory_jobs']},
                 ensure_ascii=False,indent=2))
