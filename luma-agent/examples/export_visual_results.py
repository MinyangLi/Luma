"""Export the five live Qwen visual decisions and their rendered scenes."""
import html
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/qwen'
OUT.mkdir(parents=True, exist_ok=True)
database = sqlite3.connect(str(ROOT / 'data/luma-simulation.sqlite3'))
rows = [(sid, json.loads(state), json.loads(meta)) for sid, state, meta in database.execute('SELECT * FROM sessions ORDER BY rowid')]
names = [('happy', '开心'), ('sad', '悲伤'), ('angry', '生气'), ('neutral', '中性'), ('uncertain', '不确定')]
results = []
for i, (name, label) in enumerate(names, 1):
    matches = [row for row in rows if row[2]['user_id'] == 'qwen_output_' + name and row[2].get('result')]
    if not matches: raise SystemExit('Missing completed case: ' + name)
    sid, state, meta = matches[-1]
    result = meta['result']; command = state['command']
    if result['decision'] == 'propose':
        assert command and command['status'] == 'applied', name + ': render ACK missing'
        assert state['actual_light'] == command['target'] == result['target']
        assert result['engine'] == 'vision_llm', name + ': expected live visual result'
    else:
        assert state['actual_light'] == {'brightness': 65, 'temperature': 4000, 'color': '#EDC58C'}
    assert result['engine'] == 'vision_llm' and result['model'] == 'qwen4-max'
    assert result['audit']['image_count'] == 9 and result['feedback_scale']['sample_count'] == 0
    assert 'current' in result['visual_reference_ids']
    screenshot = f'{i:02}-{name}.jpg'
    assert (OUT / screenshot).exists(), name + ': screenshot missing'
    value = {'case': i, 'label': label, 'name': name, 'input': meta['perception'], 'mock_input': True,
             'initial_light': {'brightness': 65, 'temperature': 4000, 'color': '#EDC58C'},
             'goal': 'adaptive', 'room': 'living', 'time_period': 'evening', 'user_id': meta['user_id'],
             'session_id': sid, 'decision': result['decision'], 'reason': result['reason'],
             'model': result['model'], 'reference_image_count': 9, 'scale_basis': result['scale_basis'],
             'final_light': state['actual_light'], 'engine': result['engine'], 'retrieval_mode': result['retrieval_mode'],
             'execution': command['status'] if command else 'unchanged', 'transition_ms': command['transition_ms'] if command else 0,
             'screenshot': screenshot, 'agent_result': result, 'events': state['events']}
    value['validation_notes'] = []
    comparison = re.search(r'介于brightness-(\d+)与current之间', result['reason'])
    if comparison and result['target']:
        a, b = int(comparison.group(1)), value['initial_light']['brightness']
        target = result['target']['brightness']
        if not min(a,b) <= target <= max(a,b):
            value['validation_notes'].append(f'模型说明中的数值区间不准确：{target}不在{min(a,b)}至{max(a,b)}之间；实际执行值为{target}。原始回答已保留。')
    (OUT / f'{i:02}-{name}.json').write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    results.append(value)
(OUT / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')
cards=[]
for r in results:
    light=r['final_light']; name=r['name']; i=r['case']; esc=html.escape
    cards.append(f'''<article>
<header>
<span>0{i} / {esc(name)}</span>
<h2>{esc(r['label'])}</h2>
<b>{'已应用建议' if r['execution']=='applied' else '保持初始场景'}</b>
</header>
<a href="{r['screenshot']}">
<img src="{r['screenshot']}" alt="{esc(r['label'])}输入的最终场景">
</a>
<div class="body">
<div class="params">
<strong>{light['brightness']}<small>%</small>
</strong>
<strong>{light['temperature']}<small>K</small>
</strong>
<code>{light['color']}</code>
</div>
<details><summary>查看模型说明与幅度依据</summary>
<p>{esc(r['reason'])}</p>
<p class="meta">幅度依据：{esc(r['scale_basis'])}</p>
<p class="meta">{esc(' '.join(r['validation_notes']))}</p>
</details>
<p class="meta">{esc(r['engine'])} · {esc(r['retrieval_mode'])} · {esc(r['decision'])}</p>
<div class="links">
<a href="{i:02}-{name}.json">完整输入与输出 JSON</a>
<a href="/?session={r['session_id']}">打开实际仿真 ↗</a>
</div>
</div>
</article>''')
personalization = OUT / 'personalization.json'
if personalization.exists():
    personal = json.loads(personalization.read_text())
    light = personal['with_feedback_light']
    assert (OUT / 'personalized.jpg').is_file()
    cards.append(f"""<article>
<header><span>MEMORY / 同样的开心输入</span><h2>有历史反馈后</h2><b>独立测试用户 · 已应用</b></header>
<a href="personalized.jpg"><img src="personalized.jpg" alt="读取个人反馈后的最终场景"></a>
<div class="body"><div class="params"><strong>{light['brightness']}<small>%</small></strong><strong>{light['temperature']}<small>K</small></strong><code>{light['color']}</code></div>
<p>无历史反馈：58% / 3400 K。读取此前72% / 4000 K的5分测试反馈后，模型采用了该次实际选择。</p>
<details><summary>查看引用依据</summary><p>{html.escape(personal['agent_result']['scale_basis'])}</p></details>
<div class="links"><a href="personalization.json">反馈与完整输出 JSON</a><a href="/?session={personal['session_id']}">打开实际仿真 ↗</a></div></div></article>""")
page='''<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Luma · 千问多图决策结果</title>
<style>*{box-sizing:border-box}body{margin:0;background:#0c181b;color:#edf0d9;font:15px/1.7 system-ui,-apple-system,sans-serif}main{max-width:1400px;margin:auto;padding:36px 24px}.eyebrow{color:#b9ce91;letter-spacing:.2em;font-size:12px}h1{font-size:34px;margin:6px 0 12px}p{color:#b9c5bc}a{color:#c4df99;text-decoration:none}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;margin-top:28px}article{border:1px solid #35463f;background:#172729;border-radius:16px;overflow:hidden}article header{padding:16px 20px}article header span,.meta{font-size:12px;color:#a2b29d}h2{margin:0;font-size:24px}header b{font-size:12px;font-weight:400;color:#c4df99}img{display:block;width:100%;height:auto}.body{padding:16px 20px}.params{display:flex;gap:20px;align-items:center}.params strong{font-size:23px}.params small{font-size:12px;margin-left:3px;font-weight:400}code{font-size:12px}.links{display:flex;justify-content:space-between;font-size:12px;gap:10px}footer{margin-top:24px;border-top:1px solid #35463f;padding-top:18px;color:#98aa9d;font-size:13px}@media(max-width:1000px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:600px){.grid{grid-template-columns:1fr}}</style>
<main>
<div class="eyebrow">LUMA / QWEN4-MAX + 9 IMAGES + RAG</div>
<h1>看过参考图之后，空间怎样回应。</h1>
<p>使用五组模拟 A 输出。每组独立用户、无历史反馈，从客厅、晚上、65% / 4000 K / #EDC58C 开始。每次把当前画面和8张不同参数的参考图实际传入 qwen4-max，再由模型直接生成环境参数或决定保持。截图对应模型决策后的实际仿真状态。</p>
<a href="results.json">下载全部结果 JSON</a> · <a href="/">进入交互仿真</a>
<div class="grid">'''+''.join(cards)+'''</div>
<footer>截图来自实际 Three.js 渲染与对应参数栏。情绪输入为模拟数据；未把演示执行当作用户喜好。此页五组没有写入评分；反馈学习另用隔离测试用户验证。</footer>
</main>
</html>'''
(OUT / 'index.html').write_text(page)
print(json.dumps([{'case':r['case'],'name':r['name'],'decision':r['decision'],'final_light':r['final_light'],'engine':r['engine'],'execution':r['execution']} for r in results],ensure_ascii=False,indent=2))
