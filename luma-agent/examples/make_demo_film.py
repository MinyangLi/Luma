"""Edit the 63-second Luma film from actual renderer captures and source clips."""
import argparse
import json
import math
import os
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/video-demo/film'
ASSETS = OUT / 'assets'
FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')
FFPROBE = os.environ.get('FFPROBE', 'ffprobe')
FONT = ROOT / 'web/v3/assets/NotoSansSC.ttf'
W, H, FPS = 1920, 1080, 30
BG, INK, MUTED, GREEN = '#F5F5EE', '#223B36', '#718078', '#2B4D3F'
DATA = json.loads((OUT.parent / 'results.json').read_text())
SPECS = [
    dict(id='happy', title='开心', goal='想庆祝，延续愉快', result='明亮暖橙 · 一起庆祝', color='#DF9F73'),
    dict(id='sad', title='悲伤', goal='想提振精神，继续阅读', result='明亮冷白 · 重新专注', color='#93B6DA'),
    dict(id='angry', title='愤怒', goal='想平静下来，安静休息', result='低亮暖光 · 慢慢放松', color='#C99A6B'),
]


def run(args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


@lru_cache(maxsize=32)
def font(size):
    value = ImageFont.truetype(str(FONT), size)
    value.set_variation_by_axes([450])
    return value


def txt(d, xy, content, size=28, fill=INK):
    d.text(xy, content, font=font(size), fill=fill, anchor='lt')


def centered(d, box, content, size=28, fill=INK):
    x, y, w, h = box
    d.text((x+w/2, y+h/2), content, font=font(size), fill=fill, anchor='mm')


def rounded(im, xy, size, radius=18):
    mask = Image.new('L', size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0]-1, size[1]-1), radius, fill=255)
    return mask


def paste_round(page, image, xy, size, radius=18):
    image = ImageOps.fit(image.convert('RGB'), size, method=Image.Resampling.LANCZOS)
    page.paste(image, xy, rounded(page, xy, size, radius))


def paragraph(d, xy, text, width, size=30, line_height=47, fill=INK):
    line, y = '', xy[1]
    for char in text:
        if d.textlength(line+char, font=font(size)) > width:
            txt(d, (xy[0], y), line, size, fill); y += line_height; line = ''
        line += char
    if line: txt(d, (xy[0], y), line, size, fill)


def layout(spec, index, view, phase):
    page = Image.new('RGB', (W, H), BG); d = ImageDraw.Draw(page)
    txt(d, (48, 42), '栖光', 42); txt(d, (162, 52), 'LUMA', 25, MUTED)
    txt(d, (592, 44), '让空间回应此刻的需要', 36)
    txt(d, (1743, 55), f'0{index+1} / 03', 26, MUTED)
    d.line((48, 113, 1872, 113), fill='#DCE1D6', width=2)
    for i, other in enumerate(SPECS):
        x=592+i*211
        d.rounded_rectangle((x, 137, x+187, 181), 22, fill=GREEN if i==index else '#E7EBE1')
        centered(d, (x,137,187,44), other['title'], 24, '#FFFFFF' if i==index else MUTED)
    txt(d, (48, 148), 'INPUT / 真人视频', 23, MUTED)
    d.rounded_rectangle((48, 202, 552, 916), 20, fill='#FFFEF8', outline='#DCE1D6', width=2)
    txt(d, (72, 226), spec['title'], 32)
    txt(d, (362, 237), '原始表情与原声', 18, MUTED)
    face = Image.open(ASSETS / (spec['id']+'-face.jpg'))
    page.paste(face, (66, 286))
    d=ImageDraw.Draw(page)
    txt(d, (72, 786), '用户目标', 21, MUTED)
    paragraph(d, (72, 831), spec['goal'], 448, 29, 44)
    scene=Image.open(ASSETS/f'{view}-{spec["id"] if phase=="result" else "reference"}.png')
    paste_round(page, scene, (592,202),(1280,720),20)
    d=ImageDraw.Draw(page)
    result=phase=='result'
    d.rounded_rectangle((616,226,1045,282),28,fill=GREEN)
    centered(d,(616,226,429,56),'Result · 调光后' if result else 'Reference · 调光前',26,'#F5F5EE')
    d.rounded_rectangle((1588,226,1848,282),28,fill='#233635')
    centered(d,(1588,226,260,56),'远景 · 全屋' if view=='overview' else '近景 · 沙发与灯光',23,'#E4EADC')
    d.rounded_rectangle((592,946,974,1016),13,fill='#869789' if result else GREEN)
    centered(d,(592,946,382,70),'已显示 Result' if result else '一键调光  →',29,'#FFFFFF')
    d.rounded_rectangle((998,946,1328,1016),13,outline='#BBC9B5',width=2)
    centered(d,(998,946,330,70),'切回 Reference',26,INK if result else '#98A490')
    txt(d,(1383,969),spec['result'] if result else '同一初始场景',26,INK if result else MUTED)
    txt(d,(48,972),'真人输入 → 用户目标 → 空间回应',24,MUTED)
    txt(d,(592,1040),'同一镜头，直接切换前后。',20,MUTED)
    path=ASSETS/f'{spec["id"]}-{view}-{phase}.png'; page.save(path)
    return path


def prepare():
    ASSETS.mkdir(parents=True, exist_ok=True)
    for index,spec in enumerate(SPECS):
        record=next(r for r in DATA['cases'] if r['case']['id']==spec['id'])
        spec['video']=ROOT/'results/emotion-candidates'/record['case']['video']
        probe=json.loads(subprocess.check_output([FFPROBE,'-v','error','-show_entries','format=duration','-of','json',str(spec['video'])]))
        spec['duration']=float(probe['format']['duration'])
        run([FFMPEG,'-hide_banner','-loglevel','error','-y','-ss','2','-i',str(spec['video']),'-frames:v','1',
             '-vf','crop=720:720:280:0,scale=468:468',str(ASSETS/(spec['id']+'-face.jpg'))])
        for view in ['overview','immersive']:
            for phase in ['reference','result']: layout(spec,index,view,phase)
    intro=Image.new('RGB',(W,H),'#09171B');d=ImageDraw.Draw(intro)
    txt(d,(96,120),'栖光  LUMA',54,'#E8EDDD')
    txt(d,(96,312),'让空间回应',70,'#F3F3E9');txt(d,(96,415),'此刻的需要。',70,'#F3F3E9')
    txt(d,(100,628),'三种情绪 · 同一间房',30,'#B4C2B1')
    txt(d,(100,689),'一次点击，看见改变。',30,'#B4C2B1')
    scene=Image.open(ASSETS/'overview-reference.png').resize((1184,666),Image.Resampling.LANCZOS)
    intro.paste(scene,(704,210));intro.save(ASSETS/'intro.png')
    recap=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(recap)
    txt(d,(64,83),'同一间房，三种回应。',56)
    txt(d,(67,173),'根据当下的状态，也根据你想要的状态。',30,MUTED)
    for i,spec in enumerate(SPECS):
        x=64+i*608
        paste_round(recap,Image.open(ASSETS/f'overview-{spec["id"]}.png'),(x,282),(576,324),18)
        d=ImageDraw.Draw(recap);d.rounded_rectangle((x,645,x+576,658),6,fill=spec['color'])
        txt(d,(x,702),spec['title'],37);txt(d,(x,773),spec['goal'],27,MUTED)
        txt(d,(x,855),spec['result'],27)
    recap.save(ASSETS/'recap.png')
    credit=Image.new('RGB',(W,H),'#112522');d=ImageDraw.Draw(credit)
    centered(d,(0,252,W,120),'栖光  LUMA',78,'#F2F3E7')
    centered(d,(0,422,W,60),'让空间回应此刻的需要',36,'#C9D5C0')
    centered(d,(0,644,W,55),'真实视频分析 · 实际场景结果回放',27,'#C9D5C0')
    centered(d,(0,783,W,50),'视频素材：RAVDESS · Livingstone & Russo (2018)',26,'#ACBFA9')
    centered(d,(0,841,W,50),'CC BY-NC-SA 4.0 · doi.org/10.1371/journal.pone.0196391',24,'#ACBFA9')
    credit.save(ASSETS/'credits.png')
    cursor=Image.new('RGBA',(56,68));d=ImageDraw.Draw(cursor)
    d.polygon([(3,3),(3,52),(16,40),(27,64),(37,59),(26,36),(45,35)],fill='white',outline='#152D24',width=3)
    cursor.save(ASSETS/'cursor.png')
    ring=Image.new('RGBA',(88,88));d=ImageDraw.Draw(ring);d.ellipse((6,6,82,82),outline=(244,255,216,245),width=5);ring.save(ASSETS/'click.png')
    rate=48000; samples=np.zeros(18*rate,dtype=np.float64)
    for t in [6,12]:
        n=int(.045*rate); x=np.arange(n)/rate
        click=.10*np.sin(2*math.pi*1650*x)*np.exp(-x*110)
        samples[int(t*rate):int(t*rate)+n]+=click
    with wave.open(str(ASSETS/'clicks.wav'),'wb') as f:
        f.setparams((1,2,rate,0,'NONE','not compressed'));f.writeframes((samples*32767).astype('<i2').tobytes())


ENC=['-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p','-r','30','-threads','6',
     '-c:a','aac','-b:a','192k','-ar','48000','-ac','2','-movflags','+faststart']


def still(name,duration):
    run([FFMPEG,'-hide_banner','-loglevel','error','-y','-loop','1','-framerate','30','-i',str(ASSETS/(name+'.png')),
         '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t',str(duration),*ENC,str(OUT/(name+'.mp4'))])


def render_case(spec):
    command=[FFMPEG,'-hide_banner','-loglevel','error','-y','-filter_complex_threads','4']
    for view,phase,duration in [('overview','reference',6),('overview','result',4),('immersive','reference',2),('immersive','result',6)]:
        command+=['-loop','1','-framerate','30','-t',str(duration),'-i',str(ASSETS/f'{spec["id"]}-{view}-{phase}.png')]
    command+=['-i',str(spec['video']),'-loop','1','-framerate','30','-i',str(ASSETS/'cursor.png'),
              '-loop','1','-framerate','30','-i',str(ASSETS/'click.png'),'-i',str(ASSETS/'clicks.wav')]
    progress='min(1,max(0,if(lt(t,10),(t-4.5)/1.5,(t-10.5)/1.5)))'
    filters=("[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0,setsar=1[bg];"
             "[4:v]crop=720:720:280:0,scale=468:468,setsar=1,fps=30,setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=18[actor];"
             f"[bg][actor]overlay=66:286:enable='lt(t,{spec['duration']})'[face];"
             f"[face][5:v]overlay=x='1100-246*{progress}':y='1020-42*{progress}':enable='between(t,4.5,6.3)+between(t,10.5,12.3)'[pointer];"
             "[pointer][6:v]overlay=810:934:enable='between(t,6,6.16)+between(t,12,12.16)',format=yuv420p[out];"
             "[4:a]aresample=48000,apad,atrim=duration=18,asetpts=PTS-STARTPTS[voice];"
             "[voice][7:a]amix=inputs=2:duration=first:normalize=0[audio]")
    command+=['-filter_complex',filters,'-map','[out]','-map','[audio]','-t','18',*ENC,str(OUT/(spec['id']+'.mp4'))]
    run(command)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--assets-only',action='store_true');args=parser.parse_args()
    prepare();print('Film layouts prepared.',flush=True)
    if args.assets_only:return
    still('intro',3);print('Intro rendered.',flush=True)
    for spec in SPECS:
        render_case(spec);print(spec['id']+' rendered.',flush=True)
    still('recap',4);still('credits',2)
    segments=OUT/'segments.txt';segments.write_text(''.join(f"file '{name}.mp4'\n" for name in ['intro','happy','sad','angry','recap','credits']))
    run([FFMPEG,'-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(segments),
         '-c:v','copy','-c:a','aac','-b:a','192k','-t','63','-movflags','+faststart',str(OUT/'Luma-demo.mp4')])
    manifest={'duration_seconds':63,'resolution':[W,H],'fps':FPS,'edit':'hard cuts; actual rendered scenes; original source video/audio',
              'reference':DATA['reference'],'timeline':[{'id':s['id'],'start':3+18*i,'end':21+18*i,'far_result_at':9+18*i,'near_reference_at':13+18*i,'near_result_at':15+18*i} for i,s in enumerate(SPECS)],
              'sessions':[{'id':r['case']['id'],'session_id':r['session_id'],'video':r['case']['video'],'target':r['actual_light']} for r in DATA['cases']],
              'source':'RAVDESS, Livingstone & Russo (2018), CC BY-NC-SA 4.0'}
    (OUT/'film-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print('Finished: '+str(OUT/'Luma-demo.mp4'),flush=True)


if __name__=='__main__':main()
