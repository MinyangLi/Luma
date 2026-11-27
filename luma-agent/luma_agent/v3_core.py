"""Local deterministic reference implementation, not a trained AI model."""
import copy,json,math,re,time,uuid
from pathlib import Path
SCHEMAS=json.loads((Path(__file__).resolve().parent/'v3_schemas.json').read_text())['$defs']
BASE={'brightness':65,'temperature':4000,'color':'#f5c98b'}
class APIError(Exception):
 def __init__(self,status,message):self.status=status;self.message=message

def validate(value,schema,path='$'):
 if '$ref' in schema:return validate(value,SCHEMAS[schema['$ref'].split('/')[-1]],path)
 if 'anyOf' in schema:
  for s in schema['anyOf']:
   try:validate(value,s,path);return
   except APIError:pass
  raise APIError(422,path+': no matching schema')
 types=schema.get('type');types=[types] if isinstance(types,str) else types
 checks={'object':lambda:isinstance(value,dict),'array':lambda:isinstance(value,list),'string':lambda:isinstance(value,str),'number':lambda:type(value) in (int,float) and math.isfinite(value),'integer':lambda:type(value) is int,'boolean':lambda:type(value) is bool,'null':lambda:value is None}
 if types and not any(checks[t]() for t in types):raise APIError(422,path+': invalid type')
 if 'const' in schema and value!=schema['const']:raise APIError(422,path+': invalid version')
 if 'enum' in schema and value not in schema['enum']:raise APIError(422,path+': invalid enum')
 if isinstance(value,dict):
  for k in schema.get('required',[]):
   if k not in value:raise APIError(422,path+': missing '+k)
  for k,v in value.items():
   if k not in schema.get('properties',{}):
    if schema.get('additionalProperties') is False:raise APIError(422,path+': unknown field '+k)
   else:validate(v,schema['properties'][k],path+'.'+k)
 if isinstance(value,list):
  if not schema.get('minItems',0)<=len(value)<=schema.get('maxItems',1e9):raise APIError(422,path+': invalid array size')
  for i,v in enumerate(value):validate(v,schema.get('items',{}),path+f'[{i}]')
 if isinstance(value,str):
  if not schema.get('minLength',0)<=len(value)<=schema.get('maxLength',1e9):raise APIError(422,path+': invalid string size')
  if 'pattern' in schema and re.search(schema['pattern'],value) is None:raise APIError(422,path+': invalid pattern')
 if type(value) in (int,float) and not schema.get('minimum',-math.inf)<=value<=schema.get('maximum',math.inf):raise APIError(422,path+': outside range')

class Engine:
 def __init__(self,clock=None):self.clock=clock or (lambda:int(time.time()*1000));self.sessions={};self.requests={}
 def session(self,sid):
  validate(sid,SCHEMAS['Observation']['properties']['session_id'])
  if sid not in self.sessions:
   if len(self.sessions)>=100:raise APIError(409,'Session limit reached; restart local server')
   self.sessions[sid]={'session_id':sid,'revision':0,'mode':'assist','actual_light':copy.deepcopy(BASE),'proposal':None,'command':None,'engine':'rule-baseline-v1','seq':-1,'events':[],'acked':set()}
  return self.sessions[sid]
 def state(self,sid):return copy.deepcopy({k:v for k,v in self.session(sid).items() if k not in ('seq','events','acked')})
 def record(self,s,event,payload):
  s['revision']+=1;s['events'].append({'event':event,'server_time_ms':self.clock(),'revision':s['revision'],'payload':copy.deepcopy(payload)})
  s['events']=s['events'][-2000:]
 def call(self,kind,p):
  validate(p,SCHEMAS[kind]);rid=p.get('request_id',p.get('event_id'));key=(kind,p['session_id'],rid)
  canonical=json.dumps(p,sort_keys=True,allow_nan=False)
  if key in self.requests:
   if self.requests[key]!=canonical:raise APIError(409,'ID reused with a different payload')
   return self.state(p['session_id'])
  if len(self.requests)>=20000:raise APIError(409,'Request deduplication limit reached; export and restart server')
  s=self.session(p['session_id']);getattr(self,kind.lower())(s,p)
  self.requests[key]=canonical;return self.state(p['session_id'])
 def observation(self,s,p):
  now=self.clock()
  if p['seq']<=s['seq']:raise APIError(409,'Out-of-order observation sequence')
  if not -1000<=now-p['captured_at_ms']<=5000:raise APIError(422,'Stale or future observation timestamp')
  names=[x['name'] for x in p['modalities']]
  if len(names)!=len(set(names)):raise APIError(422,'Duplicate modality')
  active=[m for m in p['modalities'] if m['available'] and m['quality']>0 and max(0,now-p['captured_at_ms'])+m['age_ms']<=5000]
  for m in p['modalities']:
   if not m['available'] and m['quality']!=0:raise APIError(422,'Unavailable modality must have zero quality')
  total=sum(m['quality'] for m in active);v=sum(m['valence']*m['quality'] for m in active)/total if total else 0;a=sum(m['arousal']*m['quality'] for m in active)/total if total else 0
  spread=math.sqrt(sum(m['quality']*((m['valence']-v)**2+(m['arousal']-a)**2) for m in active)/total) if total else 1
  support=round((total/len(active))*min(1,.4+len(active)*.2)*(1-min(.85,spread)),3) if active else 0
  label=('紧张 / 高负荷' if a>.2 else '疲惫 / 低落') if v<-.2 else ('愉悦 / 活跃' if a>.2 else '平静 / 放松')
  if not active:label='信息不足'
  target={'brightness':35,'temperature':2700,'color':'#e8b87b'}
  if p['goal']=='focus':target={'brightness':85,'temperature':4500,'color':'#d5e5d9'}
  elif p['goal']=='social' or (p['goal']=='adaptive' and v>=-.2 and a>.2):target={'brightness':70,'temperature':3500,'color':'#f0c38e'}
  elif p['goal']=='adaptive' and v<-.2 and a>.2:target={'brightness':45,'temperature':3200,'color':'#b9d3b0'}
  eligible=support>=.55
  # A new observation may replace only a pending suggestion, never execute a command.
  s['proposal']={'proposal_id':str(uuid.uuid4()),'created_at_ms':now,'expires_at_ms':now+30000,'status':'proposed' if eligible else 'clarify','label':label,'support':support,'valence':v,'arousal':a,'reason':f'{len(active)} 个有效模态；分歧 {spread:.2f}。支持度为启发式分数。','reply':'可以试试这组灯光，你想现在调整吗？' if eligible else '我还不太确定。你更想休息，还是继续做事？','target':target if eligible else None,'source':p['source']}
  s['seq']=p['seq'];self.record(s,'observation',p)
 def action(self,s,p):
  if p['expected_revision']!=s['revision']:raise APIError(409,'Stale revision: fetch state and ask user again')
  a=p['action'];now=self.clock()
  if a in ('confirm','reject'):
   proposal=s['proposal']
   if not proposal or p.get('proposal_id')!=proposal['proposal_id']:raise APIError(409,'Proposal superseded or missing')
   if proposal['status'] not in ('proposed','clarify'):raise APIError(409,'Proposal already resolved')
   if now>proposal['expires_at_ms']:raise APIError(409,'Proposal expired; request fresh observation')
   if a=='confirm':
    if s['mode']!='assist':raise APIError(409,'Manual or paused mode blocks AI confirmation')
    if proposal['status']!='proposed' or proposal['target'] is None:raise APIError(409,'Insufficient evidence requires clarification')
    proposal['status']='accepted';self.command(s,proposal['target'],'confirmed',4000,proposal['proposal_id'])
   else:proposal['status']='rejected'
  elif a=='manual':
   if 'light' not in p:raise APIError(422,'manual requires light')
   s['mode']='manual';s['proposal']=None;self.command(s,p['light'],'manual',0)
  elif a=='pause':
   s['mode']='paused';s['proposal']=None
   if s['command'] and s['command']['status']=='pending':s['command']['status']='interrupted'
  elif a=='resume':s['mode']='assist';s['proposal']=None
  self.record(s,a,p)
 def command(self,s,target,origin,duration,proposal_id=None):
  if s['command'] and s['command']['status']=='pending':self.record(s,'command_superseded',{'command_id':s['command']['command_id']})
  s['command']={'command_id':str(uuid.uuid4()),'origin':origin,'target':copy.deepcopy(target),'transition_ms':duration,'status':'pending','created_at_ms':self.clock()}
  if proposal_id:s['command']['proposal_id']=proposal_id
 def ack(self,s,p):
  c=s['command']
  if not c or c['command_id']!=p['command_id']:raise APIError(409,'Stale command acknowledgement')
  if c['status']!='pending':raise APIError(409,'Command already completed or interrupted')
  if p['status']=='applied' and p['actual_light']!=c['target']:raise APIError(422,'Applied ACK must equal exact target; report failure otherwise')
  c['status']=p['status'];s['actual_light']=copy.deepcopy(p['actual_light'])
  if p['status']=='applied':s['acked'].add(c['command_id'])
  self.record(s,'ack',p)
 def feedback(self,s,p):
  if p['command_id'] not in s['acked']:raise APIError(409,'Feedback must reference an applied command')
  if any(e['event']=='feedback' and e['payload']['command_id']==p['command_id'] for e in s['events']):raise APIError(409,'Feedback already recorded for command')
  self.record(s,'feedback',p)
