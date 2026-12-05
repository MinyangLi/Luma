"""English revision with repeated instantaneous lighting comparisons and two feedbacks."""
import argparse
import json
import math
import re
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from make_complete_demo import font, rounded_paste, run

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/complete-demo-en'
ASSETS = OUT / 'assets'
OLD = ROOT / 'results/complete-demo'
W, H, FPS, DURATION = 1920, 1080, 30, 118
BG, INK, MUTED, GREEN = '#F5F5EE', '#223B36', '#718078', '#2B4D3F'
DATA = json.loads((ROOT/'results/candid-demo/results.json').read_text())
FEEDBACK = json.loads((OLD/'feedback-run.json').read_text())
DANCE = json.loads((OUT/'dance-feedback-run.json').read_text())
DISPLAY_TEXT = []
SPECS = [
    dict(id='happy', title='Happy', subtitle='Enjoy the good news', music='Eine kleine Nachtmusik',
         quote="I just got some good news. Something I've been worried about is finally moving forward! I'm so happy. I want to put work aside and enjoy this moment."),
    dict(id='sad', title='Sad', subtitle='A little time to yourself', music='Gymnopedie No. 1',
         quote="I'm feeling a bit down today, and I have no energy for anything. I don't really know what I want. I'd just like to be on my own for a while."),
    dict(id='angry', title='Angry', subtitle='Step away from the screen', music='Gymnopedie No. 1',
         quote="I've spent ages on this problem and it still isn't fixed. I'm getting more and more frustrated. I'm out of patience. I just want to step away from the computer for a bit."),
]
for spec in SPECS:
    spec['record'] = next(c for c in DATA['cases'] if c['case']['id'] == spec['id'])
    spec['video'] = ROOT/spec['record']['case']['video'].lstrip('/')


def checked(text):
    assert not re.search(r'[\u3400-\u9fff]', text), text
    assert not re.search(r'\b(preview|footage|sources?|credits?|materials?)\b', text, re.I), text
    DISPLAY_TEXT.append(text)
    return text


def txt(d, xy, text, size=25, color=INK):
    d.text(xy, checked(text), font=font(size), fill=color, anchor='lt')


def center(d, box, text, size=25, color=INK):
    x, y, w, h = box
    d.text((x+w/2, y+h/2), checked(text), font=font(size), fill=color, anchor='mm')


def paragraph(d, xy, text, width, size=24, leading=36, color=INK):
    checked(text)
    line, y = '', xy[1]
    for word in text.split():
        candidate = (line+' '+word).strip()
        if line and d.textlength(candidate, font=font(size)) > width:
            txt(d, (xy[0], y), line, size, color)
            line, y = word, y+leading
        else:
            line = candidate
    if line:
        txt(d, (xy[0], y), line, size, color)
    return y+leading


def shell(index, chapter):
    page = Image.new('RGB', (W,H), BG)
    d = ImageDraw.Draw(page)
    txt(d, (48,39), 'LUMA', 51)
    txt(d, (52,105), 'YOUR PERSONAL SPACE', 18, MUTED)
    txt(d, (592,42), 'A space that responds to you.', 36)
    txt(d, (592,101), 'Face + words   /   Light + music   /   Your feedback', 22, MUTED)
    txt(d, (1672,54), 'PRODUCT DEMO', 20, MUTED)
    d.line((48,135,1872,135), fill='#DCE1D6', width=2)
    txt(d, (48,160), chapter, 22, MUTED)
    for i, spec in enumerate(SPECS):
        x = 592+i*206
        d.rounded_rectangle((x,150,x+184,191),21,fill=GREEN if i==index else '#E7EBE1')
        center(d,(x,150,184,41),spec['title'],22,'#FFFFFF' if i==index else MUTED)
    return page


def layout(spec, view='overview', phase='before', stage='compare', step=0):
    index = SPECS.index(spec)
    dance = stage in ('dance-feedback','dance-result')
    correction = stage in ('angry-feedback','manual')
    repeat = stage in ('repeat','repeat-input')
    feedback = dance or correction
    chapter = 'FEEDBACK 01 / I want to dance' if dance else 'FEEDBACK 02 / A different response' if correction or repeat else f'0{index+1} / {spec["subtitle"]}'
    page = shell(index,chapter)
    d = ImageDraw.Draw(page)
    d.rounded_rectangle((48,214,552,920),20,fill='#FFFEF8',outline='#DCE1D6',width=2)
    txt(d,(72,239),'Feedback 01' if dance else 'Feedback 02' if correction else spec['title'],31)
    txt(d,(390,250),'YOUR WORDS' if feedback else 'VIDEO INPUT',16,MUTED)
    rounded_paste(page,Image.open(ASSETS/(spec['id']+'-face.jpg')),(66,294),(468,264),10)
    d=ImageDraw.Draw(page)
    txt(d,(72,578),'YOUR FEEDBACK' if feedback else 'HOW YOU FEEL',18,MUTED)
    quote = "I'm so happy I want to dance! Can you play a waltz?" if dance else 'This feels too dim and warm. I want brighter, cooler light, and heavy music to let this frustration out.' if correction else spec['quote']
    bottom=paragraph(d,(72,620),'“'+quote+'”',448,size=23,leading=35)
    assert bottom < 845, (stage,spec['id'],bottom)
    note = 'Music changed. Lighting kept.' if stage=='dance-result' else 'Tell Luma what feels right.' if feedback and stage!='manual' else 'Setting saved  /  5 out of 5' if stage=='manual' else 'Your feedback is being used.' if repeat else 'First response. No prior feedback.'
    txt(d,(72,861),note,19,MUTED)

    after = phase=='after'
    if dance:
        image_id,light='happy',SPECS[0]['record']['actual_light']
    elif stage=='angry-feedback':
        image_id,light='angry',spec['record']['actual_light']
    elif stage=='manual':
        image_id,light='feedback-manual',FEEDBACK['manually_retained_light']
    elif repeat and after:
        image_id,light='feedback-result',FEEDBACK['decision']['target']
    elif after:
        image_id,light=spec['id'],spec['record']['actual_light']
    else:
        image_id,light='reference',DATA['reference']
    rounded_paste(page,Image.open(ASSETS/f'{view}-{image_id}.png'),(592,214),(1280,720),20)
    d=ImageDraw.Draw(page)
    label = 'MUSIC UPDATED' if stage=='dance-result' else 'YOUR NEXT CHOICE' if stage=='dance-feedback' else 'YOUR FEEDBACK' if stage=='angry-feedback' else 'SETTING SAVED' if stage=='manual' else 'AFTER / Personalised' if repeat and after else 'AFTER / Luma' if after else 'BEFORE / Reference'
    d.rounded_rectangle((616,238,1060,291),27,fill=GREEN if after or feedback else '#425B54')
    center(d,(616,238,444,53),label,25,'#F5F5EE')
    d.rounded_rectangle((1584,238,1848,291),27,fill='#223635')
    center(d,(1584,238,264,53),'Far view' if view=='overview' else 'Close-up',23,'#E4EADC')
    d.rounded_rectangle((616,854,1848,910),13,fill='#132522')
    txt(d,(641,870),f'Light  {light["brightness"]}%',22,'#F2F4E8')
    txt(d,(872,870),f'{light["temperature"]} K',22,'#F2F4E8')
    d.ellipse((1108,873,1128,893),fill=light['color'])
    txt(d,(1148,870),light['color'],22,'#F2F4E8')
    music = 'The Second Waltz' if stage=='dance-result' else 'Twilight of the Thunder God' if stage=='manual' or repeat and after else spec['music']
    txt(d,(1380,873),'Music: '+music,16,'#E0E8D5')
    primary = 'Waltz selected' if stage=='dance-result' else 'Respond to feedback' if stage=='dance-feedback' else 'Change the setting' if stage=='angry-feedback' else 'Keep this setting' if stage=='manual' else 'Video + your words' if stage in ('input','repeat-input') else 'Show Before' if after else 'Show After'
    secondary='Keep this lighting' if dance else 'Keep this choice' if stage=='manual' else 'Your controls' if correction else 'Close-up' if view=='immersive' else 'Far view'
    d.rounded_rectangle((592,956,974,1022),12,fill=GREEN)
    center(d,(592,956,382,66),primary,25,'#FFFFFF')
    d.rounded_rectangle((998,956,1338,1022),12,outline='#BBC9B5',width=2)
    center(d,(998,956,340,66),secondary,23,MUTED)
    if stage in ('compare','repeat'):
        for j,name in enumerate(['BEFORE','AFTER','BEFORE','AFTER']):
            x=1380+j*118
            if j==step:d.rounded_rectangle((x-7,966,x+99,1009),12,fill='#DEE6D7')
            center(d,(x,970,92,35),name,16,GREEN if j==step else '#94A18E')
    else:
        txt(d,(1385,978),'The Second Waltz' if stage=='dance-result' else 'Your choice matters.',23,MUTED)
    txt(d,(48,980),'Feel. Adjust. Remember.',23,MUTED)
    txt(d,(592,1045),'Same camera. Instant lighting changes.',19,MUTED)
    name=f'{spec["id"]}-{view}-{stage}-{phase}-{step}'
    dest=ASSETS/(name+'.png');page.save(dest)
    return dest


def title_pages():
    page=Image.new('RGB',(W,H),'#10231F');d=ImageDraw.Draw(page)
    txt(d,(80,79),'LUMA',63,'#F3F4E7')
    txt(d,(80,279),'Feel the moment.',57,'#F3F4E7')
    txt(d,(80,381),'Shape your space.',57,'#F3F4E7')
    txt(d,(85,570),'Lighting. Music. Feedback.',29,'#CBD6BF')
    rounded_paste(page,Image.open(ASSETS/'overview-reference.png'),(738,203),(1120,630),24)
    d=ImageDraw.Draw(page);txt(d,(85,972),'Three emotions. One personal space.',26,'#B5C7AE')
    page.save(ASSETS/'intro.png')

    page=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(page)
    txt(d,(70,65),'LUMA',45);txt(d,(70,181),'Remember this choice.',60)
    txt(d,(73,284),'PERSONAL FEEDBACK MEMORY',24,MUTED)
    cards=[('01','Adjust',['Brighter, cooler lighting','Heavy music for release']),
           ('02','Remember',['80%  /  5500 K  /  Cool blue','Saved with a 5-star rating']),
           ('03','Apply next time',['Same video and same words','A response guided by you'])]
    for i,(n,title,lines) in enumerate(cards):
        x=70+i*610;d.rounded_rectangle((x,393,x+566,804),23,fill='#FFFEF8',outline='#DCE1D6',width=2)
        txt(d,(x+32,433),n,24,MUTED);txt(d,(x+32,495),title,36)
        for j,line in enumerate(lines):txt(d,(x+32,609+j*58),line,24,MUTED)
    txt(d,(73,932),'Your feedback guides the next response.',31)
    page.save(ASSETS/'memory.png')

    page=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(page)
    txt(d,(64,74),'Your feelings. Your choices. Your space.',51)
    captions=['Warm light. A waltz to dance to.','Soft light. Space to be alone.','Cooler light. Music to let it out.']
    for i,spec in enumerate(SPECS):
        x=64+i*608;key='feedback-result' if i==2 else spec['id']
        rounded_paste(page,Image.open(ASSETS/f'overview-{key}.png'),(x,247),(576,324),18)
        d=ImageDraw.Draw(page);txt(d,(x,632),spec['title'],34);txt(d,(x,707),captions[i],24,MUTED)
    center(d,(0,868,W,60),'Keep adjusting. Luma remembers what works for you.',32)
    page.save(ASSETS/'recap.png')

    page=Image.new('RGB',(W,H),'#10231F');d=ImageDraw.Draw(page)
    center(d,(0,320,W,120),'LUMA',90,'#F2F3E7')
    center(d,(0,507,W,70),'Your space, shaped by you.',38,'#CAD6BE')
    page.save(ASSETS/'outro.png')


def prepare():
    ASSETS.mkdir(parents=True,exist_ok=True)
    for file in (OLD/'assets').glob('*.png'):
        if file.name.startswith(('overview-','immersive-')) or file.name=='cursor.png':shutil.copyfile(file,ASSETS/file.name)
    for spec in SPECS:
        run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss','4.97','-i',str(spec['video']),'-frames:v','1',
             '-vf','scale=468:264:force_original_aspect_ratio=decrease,pad=468:264:(ow-iw)/2:(oh-ih)/2',str(ASSETS/(spec['id']+'-face.jpg'))])
    title_pages()
    timeline=[]
    def add(name,duration,image,**extra):
        timeline.append(dict(name=name,start=sum(s['duration'] for s in timeline),duration=duration,image=str(image),**extra))
    def compare(spec,repeat=False):
        stage='repeat' if repeat else 'compare';key='repeat' if repeat else spec['id']
        for view,times in [('overview',[2,3,1 if repeat else 1.5,2 if repeat else 2.5]),('immersive',[1.5,2.5,1,3])]:
            for step,(phase,duration) in enumerate(zip(['before','after','before','after'],times)):
                add(f'{key}-{view}-{step}-{phase}',duration,layout(spec,view,phase,stage,step),cursor=step<3,
                    compare_group=key+'-'+view,phase=phase,step=step)
    add('intro',3,ASSETS/'intro.png')
    for spec in SPECS:
        add(spec['id']+'-input',5,layout(spec,stage='input'),video=str(spec['video']))
        compare(spec)
        if spec['id']=='happy':
            add('happy-feedback',4,layout(spec,phase='after',stage='dance-feedback'),cursor=True)
            add('happy-waltz',6,layout(spec,view='immersive',phase='after',stage='dance-result'))
    angry=SPECS[-1]
    add('angry-feedback',5,layout(angry,phase='after',stage='angry-feedback'))
    add('manual-choice',5,layout(angry,phase='after',stage='manual'))
    add('memory',4,ASSETS/'memory.png')
    add('repeat-input',3,layout(angry,stage='repeat-input'),video=str(angry['video']),video_start=2)
    compare(angry,repeat=True)
    add('recap',4,ASSETS/'recap.png');add('outro',2,ASSETS/'outro.png')
    assert sum(s['duration'] for s in timeline)==DURATION, sum(s['duration'] for s in timeline)
    (OUT/'timeline.json').write_text(json.dumps(timeline,indent=2)+'\n')
    (OUT/'display-text.json').write_text(json.dumps(sorted(set(DISPLAY_TEXT)),ensure_ascii=False,indent=2)+'\n')
    return timeline


def render(segment):
    duration=segment['duration']
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-filter_complex_threads','2','-loop','1','-framerate','30','-i',segment['image']]
    filters=None
    if segment.get('video'):
        cmd+=['-ss',str(segment.get('video_start',0)),'-i',segment['video']]
        filters='[1:v]scale=468:264:force_original_aspect_ratio=decrease,pad=468:264:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[face];[0:v][face]overlay=66:294:shortest=1,format=yuv420p[out]'
    elif segment.get('cursor'):
        cmd+=['-loop','1','-framerate','30','-i',str(ASSETS/'cursor.png')]
        start=max(0,duration-.8);progress=f'min(1,max(0,(t-{start})/.7))'
        filters=f"[0:v][1:v]overlay=x='1200-410*{progress}':y='1040-80*{progress}':enable='gte(t,{start})',format=yuv420p[out]"
    if filters:cmd+=['-filter_complex',filters,'-map','[out]']
    else:cmd+=['-map','0:v']
    dest=OUT/'segments'/(segment['name']+'.mp4');dest.parent.mkdir(exist_ok=True)
    cmd+=['-an','-t',str(duration),'-r','30','-c:v','libx264','-preset','fast','-crf','19','-pix_fmt','yuv420p','-threads','4','-movflags','+faststart',str(dest)]
    run(cmd)


def soundtrack(timeline):
    catalogue={t['id']:t for t in json.loads((ROOT/'data/music-library/catalog.json').read_text())['tracks']}
    songs=['happy-mozart-k525-allegro','happy-second-waltz-preview','calm-gymnopedie-1','angry-thunder-god-preview']
    placements=[(0,0,19,10),(1,0,6,29),(2,0,15,42),(2,0,20,64),(3,0,5,84),(3,5,18,98)]
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-y']
    for song in songs:cmd+=['-i',str(ROOT/'data/music-library'/catalogue[song]['file'])]
    filters=['[2:a]asplit=2[s0][s1]','[3:a]asplit=2[m0][m1]'];sources=['0:a','1:a','s0','s1','m0','m1']
    for i,((song,offset,duration,start),src) in enumerate(zip(placements,sources)):
        filters.append(f'[{src}]atrim=start={offset}:duration={duration},asetpts=PTS-STARTPTS,aresample=48000,afade=t=in:d=0.06,afade=t=out:st={duration-.12}:d=0.12,adelay={start*1000}:all=1[a{i}]')
    rate=48000;clicks=np.zeros(DURATION*rate,dtype=np.float32)
    for s in timeline:
        if 'compare_group' in s and s['step']>0:
            t=np.arange(int(.035*rate))/rate;tone=.045*np.sin(2*math.pi*1450*t)*np.exp(-t*130)
            at=int(s['start']*rate);clicks[at:at+len(t)]+=tone
    with wave.open(str(ASSETS/'clicks.wav'),'wb') as file:
        file.setparams((1,2,rate,0,'NONE','not compressed'));file.writeframes((clicks*32767).astype('<i2').tobytes())
    cmd+=['-i',str(ASSETS/'clicks.wav')]
    filters.append('[a0][a1][a2][a3][a4][a5][4:a]amix=inputs=7:duration=longest:normalize=0,apad,atrim=duration=118[out]')
    cmd+=['-filter_complex',';'.join(filters),'-map','[out]','-c:a','aac','-b:a','192k','-ar','48000','-ac','2',str(OUT/'soundtrack.m4a')]
    run(cmd)
    return [dict(track=songs[song],offset=offset,duration=duration,start=start) for song,offset,duration,start in placements]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--assets-only',action='store_true');parser.add_argument('--assemble-only',action='store_true');args=parser.parse_args()
    timeline=json.loads((OUT/'timeline.json').read_text()) if args.assemble_only else prepare()
    print('Prepared all-English 118-second timeline.',flush=True)
    if args.assets_only:return
    if not args.assemble_only:
        for i,s in enumerate(timeline):render(s);print(f'{i+1}/{len(timeline)} {s["name"]}',flush=True)
    audio=soundtrack(timeline)
    segments=OUT/'segments.txt';segments.write_text(''.join("file 'segments/"+s['name']+".mp4'\n" for s in timeline))
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(segments),'-i',str(OUT/'soundtrack.m4a'),
         '-map','0:v','-map','1:a','-c','copy','-t',str(DURATION),'-movflags','+faststart',str(OUT/'Luma-demo-English.mp4')])
    manifest={'duration_seconds':DURATION,'resolution':[W,H],'fps':FPS,'language':'English','hard_cuts_only':True,
              'comparison_pattern':['before','after','before','after'],'comparison_views':['overview','immersive'],
              'happy_feedback_decision':'dance-feedback-run.json','angry_feedback_decision':'../complete-demo/feedback-run.json',
              'feedback_is_demo_scenario':True,'formal_memory_modified':False,'audio':audio,'timeline':timeline}
    (OUT/'film-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Finished: '+str(OUT/'Luma-demo-English.mp4'),flush=True)


if __name__=='__main__':main()
