import { RoomScene } from './scene.js';

const $ = id => document.getElementById(id);
const baseline = { brightness: 65, temperature: 4000, color: '#F5C98B' };
const scene = new RoomScene($('room'));
const emotions = { happy: '开心', neutral: '中性', sad: '悲伤', angry: '生气', fear: '恐惧', surprise: '惊讶', disgust: '厌恶' };
let light = { ...baseline };
let room = 'living';
let active = null;
let lastRetained = null;
let applied = false;
let busy = false;
let animation = 0;
let rating = null;
let toastTimer;
let memoryData = { documents: [] };
const retryIds = new Map();

try { $('user-id').value = localStorage.getItem('luma-agent-user') || 'demo_user'; } catch {}

function toast(message) {
  $('toast').textContent = message;
  $('toast').classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $('toast').classList.remove('show'), 3500);
}

async function api(path, body) {
  const options = body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {};
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || '请求失败');
  return result;
}

async function postOnce(path, body, idField) {
  const signature = path + JSON.stringify(body);
  if (!retryIds.has(signature)) retryIds.set(signature, crypto.randomUUID());
  const result = await api(path, { ...body, [idField]: retryIds.get(signature) });
  retryIds.delete(signature);
  return result;
}

function controls() {
  $('analyze').disabled = busy || Boolean(active);
  $('apply').disabled = busy || !active || applied || active.stale;
  $('reject').disabled = busy || !active || applied;
  $('retain').disabled = busy || !active || !applied || Boolean(animation);
  $('undo').disabled = busy || !(active && applied || lastRetained);
  $('correct').disabled = busy || !active;
  $('abandon').disabled = busy || !active;
  $('save-preference').disabled = busy || Boolean(active);
  for (const id of ['user-id', 'goal', 'period', 'instruction', 'perception-json', 'json-file']) {
    $(id).disabled = busy || Boolean(active);
  }
  document.querySelectorAll('[data-room], [data-sample]').forEach(button => button.disabled = busy || Boolean(active));
  for (const id of ['brightness', 'temperature', 'color', 'restore']) $(id).disabled = busy;
}

async function operation(task) {
  if (busy) return;
  busy = true;
  controls();
  try {
    await task();
    $('input-status').textContent = '';
  } catch (error) {
    $('input-status').textContent = error.message;
    toast(error.message);
  } finally {
    busy = false;
    controls();
  }
}

function updateLight(value) {
  light = {
    brightness: Math.max(10, Math.min(100, Number(value.brightness))),
    temperature: Math.max(2200, Math.min(6500, Number(value.temperature))),
    color: value.color.toUpperCase()
  };
  scene.light = light;
  scene.draw();
  $('brightness').value = light.brightness;
  $('temperature').value = light.temperature;
  $('color').value = light.color;
  $('stat-bright').replaceChildren(document.createTextNode(Math.round(light.brightness) + '%'));
  $('stat-temp').textContent = Math.round(light.temperature) + ' K';
  $('stat-hex').textContent = light.color;
  $('stat-color').style.background = light.color;
  $('bright-value').textContent = Math.round(light.brightness) + '%';
  $('temp-value').textContent = Math.round(light.temperature) + ' K';
  try { localStorage.setItem('luma-agent-light:' + $('user-id').value, JSON.stringify(light)); } catch {}
}

function stopAnimation() {
  cancelAnimationFrame(animation);
  animation = 0;
}

function markManualChange() {
  if (active && !applied) {
    active.stale = true;
    $('decision-note').textContent = '环境已手动改变，请结束本次体验后重新生成建议。';
  }
  if (!active) lastRetained = null;
}

function animate(target) {
  stopAnimation();
  const from = { ...light };
  const start = performance.now();
  const duration = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : Number($('duration').value) * 1000;
  const rgb = hex => hex.slice(1).match(/../g).map(x => parseInt(x, 16));
  const a = rgb(from.color);
  const b = rgb(target.color);
  function tick(now) {
    const t = duration ? Math.min(1, (now - start) / duration) : 1;
    const eased = t * t * (3 - 2 * t);
    const color = '#' + a.map((v, i) => Math.round(v + (b[i] - v) * eased).toString(16).padStart(2, '0')).join('');
    updateLight({ brightness: from.brightness + (target.brightness - from.brightness) * eased,
      temperature: from.temperature + (target.temperature - from.temperature) * eased, color });
    if (t < 1) animation = requestAnimationFrame(tick);
    else {
      animation = 0;
      $('light-state').textContent = '当前 · 正在体验建议';
      controls();
    }
  }
  animation = requestAnimationFrame(tick);
}

function loadSample(emotion) {
  const uncertain = emotion === 'uncertain';
  $('perception-json').value = JSON.stringify({ request_id: crypto.randomUUID(),
    emotion: uncertain ? null : emotion, status: uncertain ? 'uncertain' : 'user_reported',
    confidence: null, activity_level: 'low', sources: uncertain ? [] : ['transcript', 'pose'] }, null, 2);
}

function showDecision(result, perception) {
  $('emotion').textContent = emotions[perception.emotion] || '状态不确定';
  $('perception-state').textContent = { user_reported: '用户自述', estimated: '模型推断', uncertain: '信息不足或冲突' }[perception.status];
  $('suggestion-title').textContent = { propose: '可以试试这组灯光', hold: '保持当前环境', ask: '需要进一步确认' }[result.decision];
  $('response').textContent = result.reason;
  $('target-values').textContent = result.target ? `${result.target.brightness}% 亮度 · ${result.target.temperature} K · ${result.target.color}` : '';
  $('duration').value = result.duration;
  $('trace').textContent = JSON.stringify({ engine: result.engine, retrieval: result.retrieval_mode,
    memory_ids: result.memory_ids, warnings: result.warnings, steps: result.trace,
    retrieved: result.retrieved.map(d => ({ id: d.id, kind: d.kind, text: d.text, score: d.retrieval_score })) }, null, 2);
}

$('analyze').onclick = () => operation(async () => {
  stopAnimation();
  const perception = JSON.parse($('perception-json').value);
  const request = { user_id: $('user-id').value.trim(), perception, goal: $('goal').value,
    context: { room, time_period: $('period').value, current_light: { ...light } }, instruction: $('instruction').value };
  try { localStorage.setItem('luma-agent-user', request.user_id); } catch {}
  $('input-status').textContent = '正在检索记忆并生成建议…';
  const result = await postOnce('/api/agent/decide', request, 'request_id');
  showDecision(result, perception);
  active = result.decision === 'propose' ? { ...result, beforeLight: { ...light }, userId: request.user_id } : null;
  lastRetained = null;
  applied = false;
  rating = null;
  $('comment').value = '';
  document.querySelectorAll('[data-rating]').forEach(b => b.classList.remove('selected'));
  $('feedback-area').hidden = true;
  $('decision-note').textContent = active ? '预览后可以微调，再保留当前效果。' : result.reason;
});

async function sendFeedback(action, trial, extra = {}) {
  return postOnce('/api/agent/feedback', { user_id: trial.userId, decision_id: trial.decision_id, action, ...extra }, 'event_id');
}

$('apply').onclick = () => operation(async () => {
  await sendFeedback('accepted', active);
  applied = true;
  $('feedback-area').hidden = false;
  $('stat-control').textContent = '预览建议';
  $('light-state').textContent = '正在平滑过渡…';
  animate(active.target);
});

async function finish(action) {
  const trial = active || lastRetained;
  if (!trial) return;
  const extra = { comment: $('comment').value };
  if (action === 'retained') Object.assign(extra, { final_light: { ...light }, rating });
  const result = await sendFeedback(action, trial, extra);
  stopAnimation();
  if (action === 'undone') updateLight(result.restore_light);
  if (action === 'corrected' && applied) updateLight(trial.beforeLight);
  lastRetained = action === 'retained' ? trial : null;
  active = null;
  applied = false;
  $('feedback-area').hidden = true;
  $('decision-note').textContent = action === 'retained' ? '已记录最终选择，下一次建议会检索这次体验。' : '已记录本次反馈。';
  $('light-state').textContent = action === 'undone' ? '当前 · 已恢复本次调整前' : '当前 · 体验已结束';
  $('stat-control').textContent = '在你手中';
  await refreshMemory(false);
}

$('retain').onclick = () => operation(() => finish('retained'));
$('reject').onclick = () => operation(() => finish('rejected'));
$('undo').onclick = () => operation(() => finish('undone'));
$('correct').onclick = () => operation(() => finish('corrected'));
$('abandon').onclick = () => operation(() => finish('abandoned'));

document.querySelectorAll('[data-rating]').forEach(button => button.onclick = () => {
  rating = Number(button.dataset.rating);
  document.querySelectorAll('[data-rating]').forEach(b => b.classList.toggle('selected', b === button));
});

for (const id of ['brightness', 'temperature', 'color']) {
  $(id).addEventListener('input', () => {
    stopAnimation();
    markManualChange();
    updateLight({ brightness: Number($('brightness').value), temperature: Number($('temperature').value), color: $('color').value });
    $('light-state').textContent = '当前 · 手动调光';
    $('stat-control').textContent = '手动接管';
    controls();
  });
}
$('restore').onclick = () => {
  stopAnimation();
  markManualChange();
  updateLight(baseline);
  $('light-state').textContent = '当前 · 日常照明';
  controls();
};

function setRoom(value) {
  room = value;
  scene.room = room;
  scene.draw();
  $('scene-name').textContent = room === 'living' ? 'LIVING ROOM / 01' : 'STUDY ROOM / 02';
  document.querySelectorAll('[data-room]').forEach(button => button.classList.toggle('selected', button.dataset.room === room));
}
document.querySelectorAll('[data-room]').forEach(button => button.onclick = () => setRoom(button.dataset.room));
document.querySelectorAll('[data-sample]').forEach(button => button.onclick = () => loadSample(button.dataset.sample));
$('json-file').onchange = () => operation(async () => {
  const file = $('json-file').files[0];
  if (file) $('perception-json').value = JSON.stringify(JSON.parse(await file.text()), null, 2);
});
$('reset-view').onclick = () => { scene.angle = -.68; scene.draw(); };
function compare(on) {
  scene.comparing = on;
  scene.draw();
  $('compare').textContent = on ? '正在查看日常基线' : '按住查看基线';
}
$('compare').onpointerdown = event => { $('compare').setPointerCapture(event.pointerId); compare(true); };
for (const event of ['pointerup', 'pointercancel', 'lostpointercapture', 'blur']) $('compare').addEventListener(event, () => compare(false));
$('compare').onkeydown = event => { if ([' ', 'Enter'].includes(event.key)) { event.preventDefault(); compare(true); } };
$('compare').onkeyup = () => compare(false);
window.addEventListener('blur', () => compare(false));

async function refreshMemory(recover = true) {
  memoryData = await api('/api/agent/memories?user_id=' + encodeURIComponent($('user-id').value.trim()));
  $('record-count').textContent = memoryData.documents.filter(d => d.kind === 'episode').length;
  $('memory-list').replaceChildren();
  if (!memoryData.documents.length) {
    const p = document.createElement('p');
    p.textContent = '还没有个人记忆。完成一次体验并保留效果后，这里会显示记录。';
    $('memory-list').append(p);
  }
  for (const doc of memoryData.documents) {
    const card = document.createElement('article');
    card.className = 'memory-item';
    const title = document.createElement('strong');
    title.textContent = doc.kind === 'preference' ? `偏好 · ${doc.evidence_level} · ${doc.status}` : `体验 · ${doc.outcome}`;
    const subtitle = document.createElement('p');
    subtitle.textContent = `${doc.scope.goal} · ${doc.scope.room} · ${doc.scope.time_period}`;
    const body = document.createElement('p');
    body.textContent = doc.kind === 'preference' ? doc.text : `建议 ${doc.proposed_light.brightness}% / ${doc.proposed_light.temperature} K；最终 ${doc.final_light ? doc.final_light.brightness + '% / ' + doc.final_light.temperature + ' K' : '未确认'}。${doc.comment}`;
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = '证据与版本';
    const pre = document.createElement('pre');
    pre.textContent = JSON.stringify(doc, null, 2);
    details.append(summary, pre);
    card.append(title, subtitle, body, details);
    $('memory-list').append(card);
  }
  if (recover && memoryData.pending) {
    const pending = memoryData.pending;
    const result = pending.response;
    $('goal').value = pending.input.scope.goal;
    $('period').value = pending.input.scope.time_period;
    setRoom(pending.input.scope.room);
    $('perception-json').value = JSON.stringify(pending.input.perception, null, 2);
    active = { ...result, beforeLight: pending.input.current_light, userId: pending.user_id };
    applied = pending.state === 'previewed';
    active.stale = !applied && (Math.abs(light.brightness - active.beforeLight.brightness) > 1 ||
      Math.abs(light.temperature - active.beforeLight.temperature) > 1 || light.color !== active.beforeLight.color);
    $('feedback-area').hidden = !applied;
    showDecision(result, pending.input.perception);
    $('decision-note').textContent = active.stale ? '环境已改变，请结束本次体验后重新生成建议。' : '已恢复尚未结束的体验，可继续操作或结束本次体验。';
  }
  controls();
}

$('refresh-memory').onclick = () => operation(() => refreshMemory());
$('user-id').onchange = () => operation(async () => {
  try { localStorage.setItem('luma-agent-user', $('user-id').value.trim()); } catch {}
  active = null;
  lastRetained = null;
  let stored = null;
  try { stored = JSON.parse(localStorage.getItem('luma-agent-light:' + $('user-id').value)); } catch {}
  updateLight(stored || baseline);
  await refreshMemory();
});
$('user-id').onblur = $('user-id').onchange;
$('save-preference').onclick = () => operation(async () => {
  if ($('goal').value === 'adaptive') throw new Error('请先选择放松、专注或交流目标，再保存偏好。');
  await api('/api/agent/preferences', { user_id: $('user-id').value.trim(),
    scope: { goal: $('goal').value, room, time_period: $('period').value },
    constraints: { brightness: { min: Number($('pref-b-min').value), max: Number($('pref-b-max').value) },
      temperature: { min: Number($('pref-t-min').value), max: Number($('pref-t-max').value) } } });
  $('preference-status').textContent = '已保存。此场景的新建议会遵守这些范围。';
  await refreshMemory(false);
});
$('export').onclick = () => operation(async () => {
  await refreshMemory(false);
  const blob = new Blob([JSON.stringify({ schema: 'luma-agent-memory-v1', exported_at: new Date().toISOString(), user_id: $('user-id').value, ...memoryData }, null, 2)], { type: 'application/json' });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = 'luma-agent-memory.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});
document.querySelectorAll('[data-tab]').forEach(button => button.onclick = () => {
  const id = button.dataset.tab;
  document.querySelectorAll('.view').forEach(view => view.hidden = view.id !== id);
  document.querySelectorAll('[data-tab]').forEach(b => { b.classList.toggle('selected', b.dataset.tab === id); b.classList.toggle('active', b.dataset.tab === id); });
  if (id === 'lab') scene.draw();
  if (id === 'records') operation(() => refreshMemory());
});
$('guide').onclick = () => $('guide-dialog').showModal();
$('close-guide').onclick = () => $('guide-dialog').close();
$('start-guide').onclick = () => $('guide-dialog').close();

loadSample('sad');
let initialLight = null;
try { initialLight = JSON.parse(localStorage.getItem('luma-agent-light:' + $('user-id').value)); } catch {}
updateLight(initialLight || baseline);
controls();
operation(async () => {
  const health = await api('/api/health');
  $('engine-status').textContent = `${health.decision_engine === 'llm' ? 'LLM 决策' : '本地规则决策'} · ${health.retrieval.toUpperCase()} 检索`;
  await refreshMemory();
});
