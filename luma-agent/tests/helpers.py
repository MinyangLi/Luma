"""Protocol-only fixtures. These tiny images are not visual validation results."""
import copy
from uuid import uuid4
from luma_agent.scenes import BASE, REFERENCE_LIGHTS

PNG = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aF9sAAAAASUVORK5CYII='
RENDER = {'room':'living','renderer':'luma-v3-1','zones':{'ambient':1,'task':1,'accent':1}}


def image_request(actual=BASE, room='living'):
    return {'render_context': {**RENDER, 'room': room},
            'frames': [{'id': key, 'light': light, 'data_url': PNG}
                       for key, light in {'current':actual, **REFERENCE_LIGHTS}.items()]}


def request(user='alice', **overrides):
    value = {'request_id':str(uuid4()),'user_id':user,'goal':'relax',
             'perception':{'request_id':str(uuid4()),'emotion':'sad','status':'user_reported','confidence':None,'activity_level':'low','sources':['transcript','pose']},
             'context':{'room':'living','time_period':'evening','current_light':dict(BASE)}}
    value.update(overrides)
    return value


class VisualStub:
    def __init__(self, config):
        self.config = config
        self.calls = []
        self.answer = None

    def chat(self, system, data, images=None):
        self.calls.append(copy.deepcopy({'system':system,'data':data,'images':images}))
        if images is None:
            return {'summary':'根据本次最终选择记录反馈。','evidence_ids':[data['evidence'][0]['id']]}
        if self.answer is not None:
            return copy.deepcopy(self.answer)
        emotion = data['context']['perception']['emotion']
        decision = 'hold' if emotion is None else 'ask' if emotion == 'neutral' else 'propose'
        good = [o for o in data['feedback_scale']['observations'] if o['positive']]
        target = copy.deepcopy(good[0]['final']) if good else {'brightness':55,'temperature':3700,'color':'#E8B58A'}
        limits = data['mandatory_constraints']
        for key in ('brightness','temperature'):
            target[key] = max(limits[key]['min'], min(limits[key]['max'], target[key]))
        if 'color' in limits: target['color'] = limits['color']
        return {'decision':decision,'target':target if decision=='propose' else None,'reason':'测试替身的输出，不是真实模型建议。',
                'evidence_ids':[good[0]['id']] if good else [],'visual_reference_ids':['current','brightness-55'],
                'scale_basis':'依据测试反馈' if good else '初次试用，暂无个人反馈'}
