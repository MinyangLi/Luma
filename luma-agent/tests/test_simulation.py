import copy
import tempfile
import threading
import time
import unittest
from pathlib import Path
from uuid import uuid4

from luma_agent.agent import Agent
from luma_agent.config import Config
from luma_agent.schema import ValidationError
from luma_agent.simulation import Simulation, BASE
from luma_agent.storage import Store
from helpers import image_request, VisualStub


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        self.store = Store(self.root / 'memory.sqlite3'); c = Config(); c.llm_key = ''; c.embedding_key = ''
        c.db = self.root / 'memory.sqlite3'; c.vision_url = 'https://example.invalid'; c.vision_key = 'test'; c.vision_model = 'qwen4-max'
        self.agent = Agent(self.store, c, VisualStub(c)); self.sim = Simulation(self.agent, self.root / 'sessions.sqlite3')
        self.sid = self.sim.create({'user_id': 'test_user', 'context': {'goal': 'adaptive', 'room': 'living', 'time_period': 'evening'}})['session_id']
        self.perception = {'request_id': str(uuid4()), 'emotion': 'sad', 'status': 'user_reported', 'confidence': None, 'activity_level': 'low', 'sources': ['transcript', 'pose']}

    def tearDown(self):
        self.sim.close(); self.store.close(); self.temp.cleanup()

    def wait(self, condition):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            s = self.sim.state(self.sid)
            if condition(s): return s
            time.sleep(.01)
        self.fail('Background job did not finish')

    def input(self, perception=None):
        state = self.sim.state(self.sid)
        bundle = self.sim.scene_references({'session_id':self.sid,'expected_revision':state['revision'],**image_request(state['actual_light'])})
        return {'request_id':str(uuid4()),'session_id':self.sid,'perception':perception or self.perception,'scene_reference_id':bundle['id']}

    def perceive(self, perception=None):
        raw = self.input(perception)
        self.sim.perceive(raw)
        return self.wait(lambda s: s['analysis']['status'] != 'processing')

    def action(self, action, **extra):
        s = self.sim.state(self.sid)
        return self.sim.call('Action', {'request_id': str(uuid4()), 'session_id': self.sid, 'expected_revision': s['revision'], 'action': action, **extra})

    def ack(self, s):
        c = s['command']
        return self.sim.call('Ack', {'request_id': str(uuid4()), 'session_id': self.sid, 'command_id': c['command_id'], 'status': 'applied', 'actual_light': c['target']})

    def test_proposal_confirm_render_ack(self):
        s = self.perceive(); self.assertEqual(s['actual_light'], BASE)
        self.assertEqual(s['proposal']['target']['brightness'], 55)
        s = self.action('confirm', proposal_id=s['proposal']['proposal_id'])
        self.assertEqual(s['command']['transition_ms'], 4000)
        self.assertEqual(s['actual_light'], BASE)
        s = self.ack(s); self.assertEqual(s['actual_light']['brightness'], 55)
        self.assertEqual(self.agent.memories('test_user')['documents'], [])

    def test_free_expression_reaches_model_state_and_feedback_memory_without_forcing_goal(self):
        raw=self.input();raw['instruction']='有点烦，但说不上来想怎样。'
        self.sim.perceive(raw)
        s=self.wait(lambda s:s['analysis']['status']!='processing')
        self.assertEqual(s['context']['goal'],'adaptive')
        self.assertEqual(s['user_expression'],raw['instruction'])
        self.assertEqual(s['agent_result']['audit']['model_input']['context']['instruction'],raw['instruction'])
        s=self.ack(self.action('confirm',proposal_id=s['proposal']['proposal_id']))
        cid=s['command']['command_id']
        self.sim.call('Feedback',{'request_id':str(uuid4()),'session_id':self.sid,'command_id':cid,'rating':5})
        self.wait(lambda s:s['memory_jobs'][cid]['status']=='saved')
        episode=self.store.documents('test_user','episode')[0]
        self.assertEqual(episode['user_expression'],raw['instruction'])
        self.assertIn(raw['instruction'],episode['text'])

    def test_manual_rating_updates_final_light_memory_and_next_proposal(self):
        s = self.perceive(); s = self.ack(self.action('confirm', proposal_id=s['proposal']['proposal_id']))
        final = {**s['actual_light'], 'brightness': 65}
        s = self.ack(self.action('manual', light=final)); cid = s['command']['command_id']
        feedback = {'request_id': str(uuid4()), 'session_id': self.sid, 'command_id': cid, 'rating': 5}
        self.sim.call('Feedback', feedback); self.sim.call('Feedback', feedback)
        self.wait(lambda s: s['memory_jobs'][cid]['status'] == 'saved')
        episodes = self.store.documents('test_user', 'episode')
        self.assertEqual(len(episodes), 1); self.assertEqual(episodes[0]['final_light'], final)
        self.action('resume'); next_state = self.perceive()
        self.assertEqual(next_state['proposal']['target'], final)
        self.assertTrue(any(x.startswith('episode_') for x in next_state['agent_result']['memory_ids']))
        self.assertEqual(episodes[0]['before_light']['brightness'],65)
        self.assertEqual(episodes[0]['proposed_light']['brightness'],55)
        self.assertEqual(next_state['agent_result']['feedback_scale']['learned_ranges']['brightness']['user_correction']['median'],10)

    def test_manual_feedback_without_confirm_is_supported(self):
        self.perceive(); s = self.ack(self.action('manual', light={**BASE, 'brightness': 72}))
        cid = s['command']['command_id']
        self.sim.call('Feedback', {'request_id': str(uuid4()), 'session_id': self.sid, 'command_id': cid, 'rating': 5})
        self.wait(lambda s: s['memory_jobs'][cid]['status'] == 'saved')
        self.assertEqual(self.store.documents('test_user', 'preference')[0]['preferred_light']['brightness'], 72)

    def test_uncertain_and_neutral_keep_scene(self):
        for emotion, status, expected in [(None, 'uncertain', 'hold'), ('neutral', 'estimated', 'ask')]:
            p = {**self.perception, 'emotion': emotion, 'status': status, 'confidence': .76 if status == 'estimated' else None}
            s = self.perceive(p)
            self.assertEqual(s['agent_result']['decision'], expected)
            self.assertEqual(s['actual_light'], BASE); self.assertIsNone(s['command'])

    def test_stale_generation_discarded_after_manual_control(self):
        started, release = threading.Event(), threading.Event()
        original = self.agent.decide
        def slow(raw):
            started.set(); release.wait(2); return original(raw)
        self.agent.decide = slow
        self.sim.perceive(self.input())
        self.assertTrue(started.wait(1)); t = time.monotonic()
        s = self.action('manual', light={**BASE, 'brightness': 80})
        self.assertLess(time.monotonic() - t, .3); self.ack(s); release.set()
        self.wait(lambda s: any(e['event'] == 'result_discarded' for e in self.sim.export(self.sid)['events']))
        s = self.sim.state(self.sid); self.assertIsNone(s['proposal']); self.assertEqual(s['actual_light']['brightness'], 80)

    def test_restart_restores_scene_and_identity(self):
        s = self.perceive(); s = self.ack(self.action('confirm', proposal_id=s['proposal']['proposal_id']))
        light = s['actual_light']; self.sim.close()
        self.sim = Simulation(self.agent, self.root / 'sessions.sqlite3')
        s = self.sim.state(self.sid); self.assertEqual(s['actual_light'], light); self.assertEqual(s['user_id'], 'test_user')
        self.assertEqual(s['perception'], self.perception)

    def test_feedback_before_ack_rejected(self):
        s = self.perceive(); s = self.action('confirm', proposal_id=s['proposal']['proposal_id'])
        with self.assertRaises(ValidationError):
            self.sim.call('Feedback', {'request_id': str(uuid4()), 'session_id': self.sid, 'command_id': s['command']['command_id'], 'rating': 5})

    def test_direct_manual_rating_has_no_invented_model_correction(self):
        # An uncertain input produces hold in the test model, then the user sets a light.
        self.perceive({**self.perception,'emotion':None,'status':'uncertain'})
        s=self.ack(self.action('manual',light={**BASE,'brightness':72}));cid=s['command']['command_id']
        self.sim.call('Feedback',{'request_id':str(uuid4()),'session_id':self.sid,'command_id':cid,'rating':5})
        self.wait(lambda s:s['memory_jobs'][cid]['status']=='saved')
        episode=self.store.documents('test_user','episode')[0]
        self.assertFalse(episode['has_agent_proposal']);self.assertEqual(episode['command_origin'],'manual')
        self.action('resume');result=self.perceive()['agent_result']
        observed=result['feedback_scale']['observations'][0]
        self.assertIsNone(observed['user_correction'])
        self.assertEqual(observed['net_change']['brightness'],7)

    def test_old_reference_rejected_after_light_or_zone_change(self):
        original=self.input()
        self.ack(self.action('manual',light={**BASE,'brightness':72}));self.action('resume')
        with self.assertRaises(ValidationError):self.sim.perceive(original)

    def test_low_rating_is_not_positive_preference(self):
        s = self.perceive(); s = self.ack(self.action('confirm', proposal_id=s['proposal']['proposal_id'])); cid = s['command']['command_id']
        self.sim.call('Feedback', {'request_id': str(uuid4()), 'session_id': self.sid, 'command_id': cid, 'rating': 1})
        self.wait(lambda s: s['memory_jobs'][cid]['status'] == 'saved')
        self.assertEqual(self.store.documents('test_user', 'preference'), [])


if __name__ == '__main__': unittest.main()
