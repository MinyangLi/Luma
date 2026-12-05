import copy
import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

from luma_agent.agent import Agent, DECISION_PROMPT
from luma_agent.config import Config
from luma_agent.provider import Provider, ProviderError
from luma_agent.schema import ValidationError
from luma_agent.storage import Store
from helpers import request, image_request, VisualStub, RENDER


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'test.sqlite3'
        self.store = Store(self.path)
        self.config = Config(); self.config.db = self.path
        self.config.llm_key = ''; self.config.embedding_key = ''
        self.config.vision_url, self.config.vision_key, self.config.vision_model = 'https://example.invalid/v1', 'test', 'qwen4-max'
        self.provider = VisualStub(self.config)
        self.agent = Agent(self.store, self.config, self.provider)

    def tearDown(self):
        self.store.close(); self.temp.cleanup()

    def prepare(self, raw=None):
        raw = raw or request()
        bundle = self.agent.scenes.save(raw['user_id'], 'test', raw['context']['current_light'], raw['context']['room'],
                                       image_request(raw['context']['current_light'], raw['context']['room']))
        return {**raw, 'scene_reference_id':bundle['id']}

    def decide(self, raw=None): return self.agent.decide(self.prepare(raw))

    def feedback(self, trial, action, **values):
        return self.agent.feedback(dict(user_id='alice', decision_id=trial['decision_id'],event_id=str(uuid4()),action=action,**values))

    def retain(self, brightness=65, temperature=3700, rating=5):
        trial=self.decide(); self.feedback(trial,'accepted')
        return trial,self.feedback(trial,'retained',final_light={'brightness':brightness,'temperature':temperature,'color':'#E8B58A'},rating=rating)

    def test_real_image_blocks_and_contract_reach_model(self):
        result=self.decide(request(goal='adaptive'))
        sent=self.provider.calls[0]
        self.assertEqual(len(sent['images']),9)
        self.assertTrue(all(i['data_url'].startswith('data:image/png;base64,') for i in sent['images']))
        self.assertEqual(sent['data']['parameter_contract']['brightness']['range'],[10,100])
        self.assertNotIn('candidates',sent['data'])
        self.assertEqual(sent['data']['context']['scope']['goal'],'adaptive')
        self.assertEqual(result['engine'],'vision_llm')

    def test_model_can_generate_values_outside_old_candidates(self):
        self.provider.answer={'decision':'propose','target':{'brightness':94,'temperature':6400,'color':'#3366CC'},'reason':'明亮的试用','scale_basis':'暂无反馈，初次试用','evidence_ids':[],'visual_reference_ids':['current','temperature-6500']}
        result=self.decide()
        self.assertEqual(result['target'],self.provider.answer['target'])

    def test_builtin_knowledge_is_not_personal_memory(self):
        knowledge_id='knowledge-calibration'
        self.provider.answer={'decision':'propose','target':{'brightness':55,'temperature':3700,'color':'#E8B58A'},
                              'reason':'首次试用','scale_basis':'暂无个人反馈','evidence_ids':[knowledge_id],
                              'visual_reference_ids':['current','brightness-55']}
        result=self.decide()
        self.assertEqual(result['evidence_ids'],[knowledge_id])
        self.assertEqual(result['knowledge_ids'],[knowledge_id])
        self.assertEqual(result['memory_ids'],[])
        self.assertEqual(result['personal_memory_count'],0)
        self.assertEqual(result['feedback_scale']['sample_count'],0)

    def test_feedback_changes_next_input_scale_not_weights(self):
        trial, saved=self.retain()
        result=self.decide()
        scale=self.provider.calls[-1]['data']['feedback_scale']
        self.assertEqual(scale['sample_count'],1)
        self.assertEqual(scale['learned_ranges']['brightness']['user_correction']['median'],10)
        self.assertEqual(scale['learned_ranges']['brightness']['net_change']['median'],0)
        self.assertEqual(result['target']['brightness'],65)
        self.assertIn(saved['episode_id'],result['memory_ids'])

    def test_user_and_context_isolation(self):
        self.retain()
        bob=self.decide(request('bob'))
        self.assertEqual(bob['feedback_scale']['sample_count'],0)
        self.assertFalse(any(x.get('user_id')=='alice' for x in bob['retrieved']))
        self.agent.close_external_decision(bob['decision_id'],'bob')
        focused=self.decide(request(goal='focus'))
        self.assertEqual(focused['feedback_scale']['sample_count'],0)

    def test_preview_alone_is_not_preference(self):
        trial=self.decide();self.feedback(trial,'accepted')
        self.assertEqual(self.store.documents('alice'),[])
        self.feedback(trial,'abandoned')
        self.assertEqual(self.store.documents('alice','preference'),[])

    def test_negative_and_neutral_feedback_not_positive(self):
        for rating in (1,3):
            self.retain(rating=rating)
        result=self.decide()
        self.assertEqual(result['feedback_scale']['sample_count'],2)
        self.assertEqual(result['feedback_scale']['comparable_positive_count'],0)
        self.assertEqual(self.store.documents('alice','preference'),[])

    def test_rejection_available_to_model_without_invented_parameter_dislike(self):
        trial=self.decide();self.feedback(trial,'rejected')
        result=self.decide();scale=result['feedback_scale']
        self.assertEqual(scale['observations'][0]['outcome'],'rejected')
        self.assertIsNone(scale['observations'][0]['user_correction'])
        self.assertEqual(self.store.documents('alice','preference'),[])

    def test_uncertain_reaches_model_and_keeps_scene(self):
        raw=request();raw['perception'].update(status='uncertain',emotion=None)
        self.assertEqual(self.decide(raw)['decision'],'hold')
        self.assertEqual(len(self.provider.calls),1)

    def test_idempotence_and_ownership(self):
        raw=self.prepare();trial=self.agent.decide(raw)
        self.assertEqual(self.agent.decide(raw),trial)
        self.assertEqual(len(self.provider.calls),1)
        with self.assertRaises(ValidationError): self.agent.decide({**raw,'goal':'focus'})
        with self.assertRaises(ValidationError): self.agent.decide({**raw,'user_id':'bob','request_id':str(uuid4())})

    def test_stale_images_rejected(self):
        raw=self.prepare();raw['context']['current_light']['brightness']=80
        with self.assertRaises(ValidationError): self.agent.decide(raw)

    def test_invalid_output_holds_without_secret_rule_fallback(self):
        self.provider.answer={'decision':'propose','target':{'brightness':999,'temperature':4000,'color':'#AAAAAA'},'reason':'bad','scale_basis':'bad','evidence_ids':[],'visual_reference_ids':['current','baseline']}
        result=self.decide()
        self.assertEqual(result['engine'],'model_error');self.assertIsNone(result['target'])
        self.assertEqual(len(self.provider.calls),2)
        self.assertEqual(self.store.documents('alice'),[])

    def test_unknown_memory_and_missing_visual_evidence_fail(self):
        self.provider.answer={'decision':'propose','target':{'brightness':65,'temperature':4000,'color':'#AAAAAA'},'reason':'bad','scale_basis':'bad','evidence_ids':['invented'],'visual_reference_ids':['current']}
        self.assertEqual(self.decide()['engine'],'model_error')

    def test_missing_key_or_images_never_uses_text_only_model(self):
        self.config.vision_key=''
        result=self.decide()
        self.assertEqual(result['engine'],'configuration_required')
        self.assertEqual(self.provider.calls,[])
        self.config.vision_key='test'
        self.assertEqual(self.agent.decide(request())['engine'],'configuration_required')
        self.assertEqual(self.provider.calls,[])

    def test_explicit_limits_validated(self):
        self.agent.explicit_preference({'user_id':'alice','scope':{'goal':'relax','room':'living','time_period':'evening'},'constraints':{'brightness':{'min':70,'max':80}}})
        result=self.decide()
        self.assertEqual(result['target']['brightness'],70)
        self.assertEqual(self.provider.calls[-1]['data']['mandatory_constraints']['brightness'],{'min':70,'max':80})

    def test_repeated_feedback_versions_and_restart(self):
        for b in (63,65,66): _,saved=self.retain(brightness=b)
        self.assertEqual(saved['preference']['evidence_level'],'repeated')
        self.assertEqual(saved['preference']['adjustment_scale']['comparable_positive_count'],3)
        self.store.close();self.store=Store(self.path);self.agent=Agent(self.store,self.config,self.provider)
        self.assertEqual(self.decide()['feedback_scale']['sample_count'],3)

    def test_undo_retracts_positive(self):
        trial,_=self.retain();self.feedback(trial,'undone')
        self.assertFalse(any(p['status']=='active' for p in self.store.documents('alice','preference')))
        self.assertEqual(self.decide()['feedback_scale']['comparable_positive_count'],0)

    def test_visual_provider_request_contract_and_no_flash(self):
        self.config.vision_model='qwen4-max'
        def post(base,key,route,payload):
            self.assertEqual(base,self.config.vision_url)
            content=payload['messages'][1]['content']
            self.assertEqual(content[2]['type'],'image_url')
            self.assertTrue(content[2]['image_url']['url'].startswith('data:image/'))
            return {'choices':[{'message':{'content':'{"ok":true}'}}]}
        p=Provider(self.config)
        with patch.object(p,'post',side_effect=post):
            self.assertEqual(p.chat('JSON',{},images=[{'metadata':{'id':'current'},'data_url':image_request()['frames'][0]['data_url']}]),{'ok':True})
        self.config.vision_model='deepseek-flash'
        with self.assertRaises(ProviderError):p.chat('JSON',{},images=[{}])

    def test_reflection_uses_pro_config_and_keeps_measured_scale(self):
        self.config.llm_url='https://example.invalid';self.config.llm_key='test';self.config.llm_model='deepseek-v4-pro'
        _,saved=self.retain()
        self.assertEqual(saved['preference']['reflection_engine'],'llm_annotation')
        self.assertEqual(saved['preference']['adjustment_scale']['learned_ranges']['brightness']['user_correction']['median'],10)

    def test_reference_validation_rejects_wrong_labels_and_missing_images(self):
        frames=image_request();frames['frames'][2]['light']={**frames['frames'][2]['light'],'brightness':20}
        with self.assertRaises(ValidationError):self.agent.scenes.save('alice','test',request()['context']['current_light'],'living',frames)
        frames=image_request();frames['frames'].pop()
        with self.assertRaises(ValidationError):self.agent.scenes.save('alice','test',request()['context']['current_light'],'living',frames)

    def test_different_zone_feedback_kept_as_evidence_not_merged_into_scale(self):
        self.retain()
        raw=request();images=image_request();images['render_context']['zones']={**RENDER['zones'],'ambient':.5}
        bundle=self.agent.scenes.save('alice','test',raw['context']['current_light'],'living',images)
        result=self.agent.decide({**raw,'scene_reference_id':bundle['id']})
        self.assertEqual(result['feedback_scale']['sample_count'],1)
        self.assertEqual(result['feedback_scale']['comparable_positive_count'],0)

    def test_rag_embedding_failure_visible_and_isolated(self):
        self.config.embedding_url='https://example.invalid';self.config.embedding_key='test';self.config.embedding_model='test'
        self.provider.embeddings=lambda texts: (_ for _ in ()).throw(ProviderError('test failure'))
        result=self.decide()
        self.assertEqual(result['retrieval_mode'],'bm25_fallback');self.assertTrue(result['warnings'])

if __name__=='__main__':unittest.main()
