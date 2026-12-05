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
from luma_agent.simulation import Simulation
from luma_agent.storage import Store
from helpers import VisualStub, image_request


class MusicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = Path(self.tmp.name)
        c = Config(); c.db = root / 'memory.sqlite3'; c.llm_key = ''; c.embedding_key = ''
        c.vision_key = 'test'; c.vision_url = 'https://example.invalid'; c.vision_model = 'test'
        self.store = Store(c.db); self.provider = VisualStub(c)
        self.agent = Agent(self.store, c, self.provider); self.sim = Simulation(self.agent, root / 'sessions.sqlite3')
        self.scope = {'goal':'adaptive','room':'living','time_period':'evening'}
        self.sid = self.sim.create({'user_id':'music_test','context':self.scope})['session_id']
        self.provider.answer = {'decision':'hold','target':None,'reason':'保持灯光，仅调整音乐',
            'evidence_ids':[],'visual_reference_ids':['current','baseline'],'scale_basis':'无灯光修改',
            'music':{'action':'play','track_id':'calm-reverie','reason':'播放梦幻曲','memory_ids':[]}}

    def tearDown(self):
        self.sim.close(); self.store.close(); self.tmp.cleanup()

    def input(self):
        s = self.sim.state(self.sid)
        bundle = self.sim.scene_references({'session_id':self.sid,'expected_revision':s['revision'],**image_request(s['actual_light'])})
        return {'request_id':str(uuid4()),'session_id':self.sid,'scene_reference_id':bundle['id'],
                'instruction':'有点累，想听柔和的钢琴',
                'perception':{'request_id':str(uuid4()),'emotion':'sad','status':'estimated','confidence':.8,'activity_level':'low','sources':['face']}}

    def decide(self):
        self.sim.perceive(self.input()); return self.wait()

    def wait(self):
        for _ in range(200):
            s = self.sim.state(self.sid)
            if s['analysis']['status'] != 'processing':
                self.assertEqual(s['analysis']['status'],'ready'); return s
            time.sleep(.01)
        self.fail('decision timed out')

    def call(self, kind, **extra):
        s = self.sim.state(self.sid)
        return self.sim.music_call(kind, {'request_id':str(uuid4()),'session_id':self.sid,
            'expected_revision':s['music']['revision'],'command_id':s['music']['command_id'],**extra})

    def test_music_can_play_when_lighting_holds_and_ack_is_not_preference(self):
        s = self.decide(); self.assertIsNone(s['proposal'])
        self.assertEqual(s['music']['action'],'play'); self.assertEqual(s['music']['status'],'pending')
        self.call('ack',status='playing')
        self.assertEqual(self.store.documents('music_test'),[])
        self.call('ack',status='ended')
        self.assertEqual(self.store.documents('music_test'),[])

    def test_negative_music_feedback_reaches_next_model_and_is_user_isolated(self):
        self.decide(); self.call('ack',status='playing'); self.call('feedback',action='dislike')
        s = self.decide()
        context=s['agent_result']['audit']['model_input']['music_context']
        self.assertEqual(context['memories'][0]['action'],'dislike')
        self.assertEqual(context['memories'][0]['track_id'],'calm-reverie')
        self.assertEqual(self.store.documents('music_test','episode'),[])
        self.assertEqual(self.store.documents('music_test','preference'),[])
        request={'user_id':'someone_else','scope':self.scope,'perception':{'emotion':'sad'},'instruction':'钢琴'}
        self.assertEqual(self.agent.music.context(request)['memories'],[])

    def test_blocked_playback_cannot_be_rated(self):
        self.decide(); self.call('ack',status='blocked')
        with self.assertRaises(ValidationError):self.call('feedback',action='like')
        self.assertEqual(self.store.documents('music_test'),[])

    def test_explicit_auto_off_persists_and_overrides_model(self):
        self.call('action',action='disable_auto')
        new=self.sim.create({'user_id':'music_test','context':self.scope})
        self.assertFalse(new['music_auto_enabled'])
        s=self.decide();self.assertEqual(s['music']['action'],'stop')
        self.call('action',action='enable_auto')
        self.assertTrue(self.agent.music.auto_enabled('music_test'))

    def test_volume_controls_are_absent_and_api_requests_are_rejected(self):
        self.decide(); self.call('ack',status='playing')
        for payload in ({'action':'volume','volume':12}, {'action':'volume'},
                        {'action':'select','track_id':'calm-reverie','volume':12}):
            with self.assertRaises(ValidationError):self.call('action',**payload)
        self.assertEqual(self.store.documents('music_test','music_episode'),[])
        self.provider.answer['music']['volume']=99
        state=self.decide()
        self.assertNotIn('volume',state['music'])
        self.assertNotIn('volume',state['music']['proposed_music'])
        self.assertNotIn('volume',state['agent_result']['music'])
        model_input=state['agent_result']['audit']['model_input']
        self.assertNotIn('volume',model_input['context']['current_music'])
        self.assertNotIn('volume_contract',model_input['music_context'])
        self.assertNotIn('volume',model_input['music_context']['current'])

    def test_music_output_without_volume_is_valid(self):
        state=self.decide()
        self.assertEqual(state['music']['track_id'],'calm-reverie')
        self.assertNotIn('volume',state['agent_result']['music'])

    def test_historical_volume_events_are_not_retrieved(self):
        self.decide()
        snapshot=self.sim.state(self.sid)['music']
        self.agent.music.remember('music_test',snapshot,'volume')
        self.call('ack',status='playing'); self.call('feedback',action='like')
        state=self.decide();context=state['agent_result']['audit']['model_input']['music_context']
        self.assertEqual([m['action'] for m in context['memories']],['like'])
        self.assertNotIn('volume',context['memories'][0])
        self.assertNotIn('volume',context['memories'][0]['proposed_music'])

    def test_old_ack_cannot_change_next_song_and_unknown_track_rejected(self):
        s=self.decide(); old=s['music']['command_id']
        self.call('action',action='next')
        s=self.call('ack',command_id=old,status='ended')
        self.assertEqual(s['music']['status'],'pending')
        with self.assertRaises(ValidationError):self.call('action',action='select',track_id='../../private')

    def test_invalid_music_does_not_discard_lighting(self):
        self.provider.answer.update(decision='propose',target={'brightness':40,'temperature':3000,'color':'#EDC58C'})
        self.provider.answer['music']['track_id']='invented-song'
        s=self.decide(); self.assertEqual(s['proposal']['target']['brightness'],40)
        self.assertIsNone(s['music']['command_id'])

    def test_manual_music_during_network_call_is_responsive_and_wins(self):
        entered=threading.Event(); release=threading.Event(); original=self.provider.chat
        def slow(*args,**kwargs):
            entered.set(); release.wait(3); return original(*args,**kwargs)
        self.provider.chat=slow
        try:
            self.sim.perceive(self.input()); self.assertTrue(entered.wait(1))
            started=time.monotonic(); self.call('action',action='select',track_id='happy-the-entertainer')
            self.assertLess(time.monotonic()-started,1)
        finally:release.set()
        s=self.wait(); self.assertEqual(s['music']['track_id'],'happy-the-entertainer')

    def test_catalogue_uses_repaired_reverie_and_rating_replaces_previous_choice(self):
        track=next(t for t in self.agent.music.catalogue() if t['id']=='calm-reverie')
        self.assertNotIn('file',track)
        self.assertTrue(self.agent.music.tracks['calm-reverie']['file'].endswith('.m4a'))
        self.decide(); self.call('ack',status='playing'); self.call('feedback',action='like')
        self.call('action',action='pause'); self.call('feedback',action='dislike')
        ratings=[d for d in self.store.documents('music_test','music_episode') if d['action'] in ('like','dislike')]
        self.assertEqual(len(ratings),1); self.assertEqual(ratings[0]['action'],'dislike')

    def test_restart_strips_retired_playback_fields(self):
        self.decide()
        self.sim.meta[self.sid]['music'].update(volume=17,action='volume')
        self.sim.meta[self.sid]['music']['proposed_music']['volume']=17
        self.sim._save(self.sid); self.sim.close()
        self.sim=Simulation(self.agent,Path(self.tmp.name)/'sessions.sqlite3')
        music=self.sim.state(self.sid)['music']
        self.assertNotIn('volume',music)
        self.assertNotIn('volume',music['proposed_music'])
        self.assertEqual(music['action'],'keep')
