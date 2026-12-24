/* ============ helpers ============ */
const $ = s => document.querySelector(s);
const api = async (url, opt = {}) => {
  let r = await fetch(url, opt);
  let j = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(j.detail || 'Request failed');
  return j;
};
const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;')
  .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const badgeClass = s => ({
  'GENERATING': 'info', 'AI_FAILED': 'err', 'RENDER_FAILED': 'err',
  AWAITING_APPROVAL: 'warn', APPROVED: 'ok', PUBLISHED: 'ok', PROCESSING: 'info',
  SCHEDULED: 'info', RENDER_FAILED: 'err', QUALITY_FAILED: 'err', PUBLISH_FAILED: 'err'
}[s] || '');
const chipsHtml = t => (t || '').split(/\s+/).filter(Boolean)
  .map(h => `<span class="chip">${esc(h)}</span>`).join('');

/* ============ state ============ */
const BUILTIN_GENRES = [
  { id: 'Education', icon: '🎓' }, { id: 'Business', icon: '💼' },
  { id: 'Comedy', icon: '😂' }, { id: 'Fitness', icon: '💪' },
  { id: 'Food', icon: '🍳' }, { id: 'Lifestyle', icon: '✨' },
];
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { localStorage.setItem(k, JSON.stringify(v)); },
};
let tabOrder = store.get('ar_tab_order', null);
let customTabs = store.get('ar_custom_tabs', []);
let activeGenre = store.get('ar_active_genre', 'Education');
let brand = null, allReels = [], lastGenerate = null, promptEditMode = false;

const genres = () => {
  const known = new Map([...BUILTIN_GENRES, ...customTabs.map(c => ({ id: c.id, icon: c.icon || '📁' }))]
    .map(g => [g.id, g]));
  let order = tabOrder || [...known.keys()];
  order = order.filter(id => known.has(id));
  for (const id of known.keys()) if (!order.includes(id)) order.push(id);
  return order.map(id => known.get(id));
};

/* ============ auth boot ============ */
async function loadAiStatus() {
  try {
    const s = await api('/api/ai-status');
    const tag = $('#aiTag');
    if (!tag) return;
    if (s.provider === 'mock') {
      tag.textContent = '· 🤖 mock AI (set GEMINI_API_KEY in .env for real AI)';
      tag.title = 'Mock provider is active — every video uses built-in templates. Add GEMINI_API_KEY or CUSTOM_AI settings in .env and restart for real AI.';
    } else {
      tag.textContent = `· ✨ AI: ${s.provider}`;
      tag.title = 'Real AI provider is active';
    }
  } catch (e) { /* non-critical */ }
}
async function boot() {
  try {
    const u = await api('/api/me');
    $('#auth').hidden = true; $('#app').hidden = false;
    $('#who').textContent = u.name; $('#logout').hidden = false;
    personalize(u);
    await Promise.all([loadBrand(), loadReels()]);
    renderTabs(); renderChips(); renderPreview(); updateSummary();
  } catch (e) {
    $('#auth').hidden = false; $('#app').hidden = true; $('#logout').hidden = true;
  }
  loadAiStatus();
}
function formHandler(id, url) {
  $(id).onsubmit = async e => {
    e.preventDefault();
    try { await api(url, { method: 'POST', body: new FormData(e.target) }); boot(); }
    catch (x) { alert(x.message); }
  };
}
formHandler('#register', '/api/register');
formHandler('#login', '/api/login');

/* ============ brand bar ============ */
async function loadBrand() {
  brand = await api('/api/brand');
  syncForms();
}
function syncForms() {
  for (const form of ['#brandQuickForm', '#brand']) {
    for (const [k, v] of Object.entries(brand || {})) {
      const el = $(`${form} [name="${k}"]`); if (el) el.value = v ?? '';
    }
  }
  showLogo(brand?.logo_path);
  for (const b of document.querySelectorAll('#toneChips [data-tone]')) {
    const on = (brand?.tone === b.dataset.tone);
    b.classList.toggle('on', on); b.setAttribute('aria-pressed', on);
  }
}
function updateSummary() {
  const b = brand || {};
  $('#brandSummary').textContent =
    [b.brand_name || 'Set up your brand', b.target_audience || 'audience', b.tone || 'tone'].join('  •  ');
}
$('#brandToggle').onclick = () => {
  const open = $('#brandQuick').hidden;
  $('#brandQuick').hidden = !open;
  $('#brandToggle').setAttribute('aria-expanded', open);
};
$('#toneChips').onclick = e => {
  const b = e.target.closest('[data-tone]'); if (!b) return;
  $('#toneChips [name="tone"]').value = b.dataset.tone;
  for (const x of document.querySelectorAll('#toneChips [data-tone]')) {
    const on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on);
  }
};
$('#brandQuickForm').onsubmit = async e => {
  e.preventDefault();
  try {
    brand = await api('/api/brand', { method: 'POST', body: new FormData(e.target) });
    syncForms(); updateSummary(); renderPreview();
    flash('✓ Brand saved.');
  } catch (x) { alert(x.message); }
};

/* ============ logo upload ============ */
function showLogo(p) {
  if (!p) return;
  const img = $('#logoPreview');
  img.src = String(p).replace(/^\.\//, '/');
  img.hidden = false;
}
$('#logoFile').onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  const fd = new FormData(); fd.append('file', f);
  try {
    brand = await api('/api/brand/logo', { method: 'POST', body: fd });
    showLogo(brand.logo_path);
    flash('✓ Logo uploaded — new reels will show it top-right.');
  } catch (x) { alert('Logo upload failed: ' + x.message); }
  e.target.value = '';
};

/* ============ drawer (full profile) ============ */
const openDrawer = () => { syncForms(); $('#drawer').hidden = false; $('#drawerOverlay').hidden = false; $('#drawerClose').focus(); };
const closeDrawer = () => { $('#drawer').hidden = true; $('#drawerOverlay').hidden = true; };
$('#editFull').onclick = openDrawer;
$('#drawerClose').onclick = closeDrawer;
$('#drawerOverlay').onclick = closeDrawer;
$('#brand').onsubmit = async e => {
  e.preventDefault();
  try {
    brand = await api('/api/brand', { method: 'POST', body: new FormData(e.target) });
    syncForms(); updateSummary(); renderPreview(); closeDrawer(); flash('✓ Profile saved.');
  } catch (x) { alert(x.message); }
};

/* ============ genre tabs ============ */
function renderTabs() {
  const tabs = $('#tabs');
  tabs.innerHTML = genres().map(g => `
    <button class="tab ${g.id === activeGenre ? 'active' : ''}" role="tab"
      aria-selected="${g.id === activeGenre}" data-genre="${esc(g.id)}" draggable="true"
      title="${customTabs.some(c => c.id === g.id) ? 'Right-click to rename or delete' : ''}">
      <span>${g.icon}</span> ${esc(g.id)}</button>`).join('') +
    `<button class="tab add" id="addTab" title="Create a custom genre">➕ Custom</button>`;
}
$('#tabs').addEventListener('click', e => {
  if (e.target.closest('#addTab')) {
    const name = (prompt('Name your new genre folder:') || '').trim();
    if (!name) return;
    if (genres().some(g => g.id.toLowerCase() === name.toLowerCase())) { alert('That genre already exists.'); return; }
    customTabs.push({ id: name, icon: '📁' }); store.set('ar_custom_tabs', customTabs);
    activeGenre = name; store.set('ar_active_genre', activeGenre);
    renderTabs(); onGenreChange(); return;
  }
  const t = e.target.closest('[data-genre]'); if (!t) return;
  activeGenre = t.dataset.genre; store.set('ar_active_genre', activeGenre);
  renderTabs(); onGenreChange();
});
$('#tabs').addEventListener('contextmenu', e => {
  const t = e.target.closest('[data-genre]'); if (!t) return;
  e.preventDefault();
  const id = t.dataset.genre;
  const custom = customTabs.find(c => c.id === id);
  if (!custom) { alert('Built-in genres cannot be renamed or deleted.'); return; }
  const act = prompt('Type "rename" or "delete" for this folder:', 'rename');
  if (act === 'rename') {
    const name = (prompt('New name:', id) || '').trim();
    if (!name || genres().some(g => g.id.toLowerCase() === name.toLowerCase())) return;
    custom.id = name; activeGenre = name;
  } else if (act === 'delete') {
    if (!confirm(`Delete folder "${id}"? Reels keep their genre but the folder disappears.`)) return;
    customTabs = customTabs.filter(c => c !== custom);
    if (activeGenre === id) activeGenre = 'Education';
  } else return;
  store.set('ar_custom_tabs', customTabs); store.set('ar_active_genre', activeGenre);
  renderTabs(); onGenreChange();
});
/* drag to reorder */
let dragId = null;
$('#tabs').addEventListener('dragstart', e => {
  const t = e.target.closest('[data-genre]'); if (!t) return;
  dragId = t.dataset.genre; e.dataTransfer.effectAllowed = 'move';
});
$('#tabs').addEventListener('dragover', e => { if (dragId) e.preventDefault(); });
$('#tabs').addEventListener('drop', e => {
  const t = e.target.closest('[data-genre]'); if (!dragId || !t || t.dataset.genre === dragId) return;
  const ids = genres().map(g => g.id);
  ids.splice(ids.indexOf(dragId), 1);
  ids.splice(ids.indexOf(t.dataset.genre), 0, dragId);
  tabOrder = ids; store.set('ar_tab_order', tabOrder);
  dragId = null; renderTabs();
});

function onGenreChange() {
  $('#genreLabel').textContent = activeGenre;
  $('#reelsHeading').textContent = activeGenre;
  renderChips(); renderPreview(); renderReels();
}

/* ============ generator ============ */
function renderChips() {
  const fallback = {
    Education: ['5 AI tools every student should know', 'How I learned coding in 30 days', 'Common mistakes beginners make in Excel', 'Study hacks that actually work'],
    Business: ['5 AI tools every small business should use', 'How to get your first 10 customers', 'Pricing mistakes that kill startups', 'Automate your business in one weekend'],
    Comedy: ['Things only programmers understand', 'POV: your first day at a startup', 'Types of coworkers everyone knows', 'Expectation vs reality: working from home'],
    Fitness: ['5 exercises you can do at your desk', 'What I eat in a day as a developer', 'Beginner mistakes at the gym', '30-day plank challenge results'],
    Food: ['5-minute breakfast for busy mornings', 'Street food secrets revealed', 'Meal prep for a week on a budget', 'Restaurant dishes you can make at home'],
    Lifestyle: ['Morning routine of productive people', '5 habits that changed my life', 'Declutter your desk in 10 minutes', 'Weekend reset routine'],
  }[activeGenre] || ['Behind the scenes of my work', '3 lessons from this month', 'Answering your top questions', 'My favorite tools right now'];
  $('#chips').innerHTML = fallback.map(s => `<button class="chip-btn" type="button">${esc(s)}</button>`).join('');
}
$('#chips').onclick = e => {
  const c = e.target.closest('.chip-btn'); if (!c) return;
  $('#userPrompt').value = c.textContent; renderPreview();
};
$('#userPrompt').addEventListener('input', renderPreview);

function buildPreviewText() {
  const topic = promptEditMode
    ? $('#promptEdit').value
    : $('#userPrompt').value.trim();
  const b = brand || {};
  return `You are a short-form video scriptwriter. Write a 30-second Instagram reel script for ${b.brand_name || 'your brand'}, targeting ${b.target_audience || 'your audience'}, ${(b.tone || 'professional').toLowerCase()} tone, genre ${activeGenre}, topic: ${topic || '… (type above)'}.`;
}
function renderPreview() {
  const text = buildPreviewText();
  if (promptEditMode) { $('#promptEdit').value = text; $('#promptPreview').hidden = true; }
  else { $('#promptPreview').textContent = text; $('#promptPreview').hidden = false; }
}
$('#editPrompt').onclick = () => { promptEditMode = true; renderPreview(); $('#promptEdit').focus(); };
$('#promptEdit').addEventListener('input', () => { $('#promptEdit').dataset.dirty = '1'; });

function activePrompt() {
  return promptEditMode && $('#promptEdit').value.trim()
    ? $('#promptEdit').value.trim() : $('#userPrompt').value.trim();
}

$('#suggest').onclick = async () => {
  const btn = $('#suggest'); btn.disabled = true; btn.textContent = '✨ Thinking…';
  try {
    const { ideas } = await api(`/api/suggest?genre=${encodeURIComponent(activeGenre)}`);
    $('#chips').innerHTML = ideas.map(s => `<button class="chip-btn" type="button">${esc(s)}</button>`).join('');
  } catch (x) { alert(x.message); }
  finally { btn.disabled = false; btn.textContent = '✨ Suggest for me'; }
};

$('#suggestUse').onclick = () => {
  const card = $('#promptSuggest');
  const improved = card.dataset.improved, genre = card.dataset.genre;
  card.hidden = true;
  $('#userPrompt').value = improved;
  doGenerate({ genre, prompt: improved, skipCoach: true });
};
$('#suggestKeep').onclick = () => {
  const card = $('#promptSuggest');
  const genre = card.dataset.genre;
  card.hidden = true;
  doGenerate({ genre, skipCoach: true });
};
$('#generate').onclick = () => doGenerate();
$('#regenSame').onclick = () => doGenerate(lastGenerate);
$('#regenEdit').onclick = () => { promptEditMode = true; renderPreview(); $('#promptEdit').focus(); $('#promptEdit').scrollIntoView({ behavior: 'smooth', block: 'center' }); };
$('#regenSurprise').onclick = async () => {
  try {
    const { ideas } = await api(`/api/suggest?genre=${encodeURIComponent(activeGenre)}`);
    doGenerate({ genre: activeGenre, prompt: ideas[Math.floor(Math.random() * ideas.length)] });
  } catch (x) { alert(x.message); }
};

const EFFECT_RE = /(letter[- ]by[- ]letter|one by one|animat|explod|explosion|blast|fire effect|\b3d\b|\bvfx\b|special effect|motion graphic|transition|neon effect|particle)/i;

async function doGenerate(opts) {
  const genre = opts?.genre || activeGenre;
  let prompt = opts?.prompt ?? activePrompt();
  if (!prompt) { alert('Tell me what to create first — type a topic or pick a suggestion ✨'); $('#userPrompt').focus(); return; }
  if (!opts?.skipCoach && EFFECT_RE.test(prompt)) {
    try {
      const { improved } = await api('/api/improve-prompt', { method: 'POST', body: new URLSearchParams({ genre, prompt }) });
      if (improved && improved !== prompt) {
        $('#suggestText').textContent = improved;
        $('#promptSuggest').hidden = false;
        $('#promptSuggest').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        $('#promptSuggest').dataset.improved = improved;
        $('#promptSuggest').dataset.genre = genre;
        return; // wait for the user's choice — permission before generating
      }
    } catch (e) { /* fall through and generate as-is */ }
  }
  $('#promptSuggest').hidden = true;
  lastGenerate = { genre, prompt };
  const btn = $('#generate'); btn.disabled = true; btn.textContent = '⏳ Generating…';
  $('#regenRow').hidden = true;
  skeletonOn();
  try {
    await api('/api/reels/generate', { method: 'POST', body: new URLSearchParams({ genre, user_prompt: prompt }) });
    await loadReels();
    $('#regenRow').hidden = false;
    $('#reels').scrollIntoView({ behavior: 'smooth', block: 'start' });
    pollGeneration();
  } catch (x) { alert(x.message); }
  finally { skeletonOff(); btn.disabled = false; btn.textContent = '⚡ Generate Reel'; }
}
let pollTimer = null;
async function pollGeneration() {
  if (pollTimer) return; // already polling
  pollTimer = true;
  for (let i = 0; i < 80; i++) { // up to ~4 minutes
    await new Promise(r => setTimeout(r, 3000));
    try { await loadReels(); } catch (e) { continue; }
    if (!allReels.some(r => ['GENERATING', 'RENDERING', 'RENDERED', 'QUALITY_CHECKING'].includes(r.status))) break;
  }
  pollTimer = null;
}
function skeletonOn() {
  $('#reels').insertAdjacentHTML('afterbegin', `
    <div class="card reel skel" aria-hidden="true">
      <div class="sk sk1"></div><div class="sk sk2"></div>
      <div class="sk sk3"></div><div class="sk sk-btn"></div>
    </div>`);
}
function skeletonOff() { document.querySelectorAll('.skel').forEach(x => x.remove()); }

/* ============ reels ============ */
async function loadReels() {
  allReels = await api('/api/reels');
  renderReels();
}
$('#filterStatus').onchange = renderReels;
$('#sortBy').onchange = renderReels;

function renderReels() {
  const status = $('#filterStatus').value;
  const sort = $('#sortBy').value;
  let rows = allReels.filter(r => (r.genre || 'Education') === activeGenre);
  if (status) rows = rows.filter(r => r.status === status);
  rows = [...rows].sort((a, b) =>
    sort === 'score' ? b.quality_score - a.quality_score :
    sort === 'status' ? a.status.localeCompare(b.status) : b.id - a.id);
  const box = $('#reels');
  box.innerHTML = rows.map(r => `
    <article class="card reel">
      <div class="reel-top">
        <span class="badge ${badgeClass(r.status)}">${esc(r.status)}</span>
        <div class="score">${Math.round(r.quality_score)}<small>/100</small></div>
      </div>
      <h3>${esc(r.title)}</h3>
      <small>${esc(r.topic)}</small>
      ${['GENERATING','RENDERING','RENDERED','QUALITY_CHECKING'].includes(r.status) ? `<p class="hook gen-working">⏳ Writing your script and rendering the video… this page updates automatically.</p>`
        : r.status === 'AI_FAILED' ? `<p class="hook gen-failed">⚠️ ${esc(r.hook)}</p>`
        : r.status === 'RENDER_FAILED' ? `<p class="hook gen-failed">⚠️ Script ready, but video rendering failed.</p>`
        : `${r.video_url ? `<video controls preload="metadata" src="${r.video_url}"></video>` : ''}
      <p class="hook">“${esc(r.hook)}”</p>
      <p class="caption">${esc(r.caption)}</p>
      <div class="chips">${chipsHtml(r.hashtags)}</div>`}
      ${r.user_prompt ? `<details class="promptd"><summary>📝 Prompt used</summary><p>${esc(r.user_prompt)}</p></details>` : ''}
      <div class="actions">
        ${r.status === 'AWAITING_APPROVAL' ? `<button onclick="approve(${r.id})">✓ Approve</button>` : ''}
        ${r.status === 'APPROVED' ? `<button onclick="publishReel(${r.id})">🚀 Publish</button>` : ''}
        ${r.video_url ? `<a class="btn ghost" href="${r.video_url}" download>⬇ Download</a>` : ''}
        ${r.user_prompt ? `<button class="ghost" onclick="regenFrom(${r.id})" title="Generate again with this prompt">🔁</button>` : ''}
        <button class="ghost danger" onclick="deleteReel(${r.id})" title="Delete this reel">🗑️</button>
      </div>
    </article>`).join('');
  const empty = rows.length === 0;
  $('#emptyState').hidden = !empty;
  /* hover preview */
  box.querySelectorAll('video').forEach(v => {
    v.addEventListener('mouseenter', () => { v.muted = true; v.play().catch(() => {}); });
    v.addEventListener('mouseleave', () => { v.pause(); v.currentTime = 0; });
  });
}
window.approve = async id => { await api(`/api/reels/${id}/approve`, { method: 'POST' }); loadReels(); };
window.deleteReel = async id => {
  if (!confirm('Delete this reel? The video and its script will be removed permanently.')) return;
  try { await api(`/api/reels/${id}`, { method: 'DELETE' }); flash('Reel deleted'); loadReels(); }
  catch (e) { alert(e.message); }
};
window.publishReel = async id => { const x = await api(`/api/reels/${id}/publish`, { method: 'POST' }); alert(x.message); loadReels(); };
window.regenFrom = id => {
  const r = allReels.find(x => x.id === id); if (!r) return;
  if ((r.genre || 'Education') !== activeGenre) { activeGenre = r.genre || 'Education'; store.set('ar_active_genre', activeGenre); renderTabs(); onGenreChange(); }
  promptEditMode = true; $('#promptEdit').value = r.user_prompt; $('#promptEdit').dataset.dirty = '1';
  renderPreview(); doGenerate({ genre: activeGenre, prompt: r.user_prompt });
};

/* ============ misc ============ */
let flashTimer = null;
function flash(msg) {
  const s = $('#status'); if (!s) return;
  s.innerHTML = `<span class="ok-msg">${esc(msg)}</span>`;
  clearTimeout(flashTimer); flashTimer = setTimeout(() => { s.textContent = ''; }, 3500);
}
$('#logout').onclick = async () => { await api('/api/logout', { method: 'POST' }); location.reload(); };

/* ============ personalized welcome ============ */
async function personalize(u) {
  const line = $('#helloLine');
  let prefs = {};
  try { prefs = await api('/api/prefs'); } catch (e) {}
  line.textContent = `Welcome to AutoReel AI, ${u.name.split(' ')[0]}! 👋 Turn your ideas into engaging reels using AI — no video editing experience required.`;
  if (!prefs.onboarded) startOnboarding();
  return prefs;
}

/* ============ onboarding wizard ============ */
const OB_STEPS = [
  { key: 'interests', title: 'What type of reels do you want to create?', type: 'cards', options: [
    ['Business and marketing', '💼', 'Business'], ['Education and tutorials', '🎓', 'Education'],
    ['Entertainment and comedy', '😂', 'Comedy'], ['Motivation and inspiration', '🔥', 'Lifestyle'],
    ['Lifestyle and travel', '✈️', 'Lifestyle'], ['Food and cooking', '🍳', 'Food'],
    ['Fitness and health', '💪', 'Fitness'], ['Technology and AI', '🤖', 'Education'],
    ['Recruitment and careers', '🧑\u200d💼', 'Business'], ['Personal branding', '⭐', 'Lifestyle'],
    ['Other / Custom', '✨', 'Custom']] },
  { key: 'audience', title: 'Who is your target audience?', type: 'text',
    placeholder: 'e.g. small business owners, students, gym beginners…',
    sugg: ['Small business owners', 'Students & beginners', 'Working professionals', 'Fitness beginners', 'Food lovers', 'Job seekers'] },
  { key: 'objective', title: 'What is your main objective?', type: 'chips', options:
    ['Increase followers', 'Generate leads', 'Promote products or services', 'Educate people', 'Build personal branding', 'Increase engagement', 'Entertainment'] },
  { key: 'style', title: 'What style do you prefer?', type: 'chips', options:
    ['Professional', 'Casual', 'Funny', 'Cinematic', 'Inspirational', 'Storytelling', 'Viral / Trending'] },
  { key: 'language', title: 'What language should your reels use?', type: 'chips', options:
    ['English', 'Hindi', 'Telugu', 'Tamil', 'Spanish', 'French'], extraText: 'Or type any other language…' },
];
const obState = { step: 0, answers: {}, genreMap: 'Education' };

function startOnboarding() { obState.step = 0; obState.answers = {}; $('#ob').hidden = false; renderOb(); }
function renderOb() {
  const s = OB_STEPS[obState.step];
  $('#obStep').textContent = `Step ${obState.step + 1} of ${OB_STEPS.length}`;
  $('#obBar').style.width = `${((obState.step + 1) / OB_STEPS.length) * 100}%`;
  $('#obBack').hidden = obState.step === 0;
  let html = `<h2 class="ob-title">${s.title}</h2>`;
  if (s.type === 'cards') {
    html += `<div class="ob-cards">` + s.options.map(([label, icon, tab]) =>
      `<button type="button" class="ob-card-btn ${obState.answers[s.key] === label ? 'on' : ''}" data-v="${esc(label)}" data-tab="${tab}"><span>${icon}</span>${esc(label)}</button>`).join('') + `</div>`;
  } else if (s.type === 'chips') {
    html += `<div class="ob-chips">` + s.options.map(o =>
      `<button type="button" class="chip-btn ${obState.answers[s.key] === o ? 'on' : ''}" data-v="${esc(o)}">${esc(o)}</button>`).join('') + `</div>`;
    if (s.extraText) html += `<input id="obExtra" class="ob-input" placeholder="${s.extraText}" value="${s.key === 'language' && obState.answers[s.key] && !s.options.includes(obState.answers[s.key]) ? esc(obState.answers[s.key]) : ''}">`;
  } else if (s.type === 'text') {
    html += `<input id="obText" class="ob-input" placeholder="${s.placeholder}" value="${esc(obState.answers[s.key] || '')}">`;
    html += `<div class="ob-chips">` + s.sugg.map(o => `<button type="button" class="chip-btn" data-fill="${esc(o)}">${esc(o)}</button>`).join('') + `</div>`;
  }
  html += `<button id="obNext" class="big ob-next">${obState.step === OB_STEPS.length - 1 ? '🚀 Start creating' : 'Continue →'}</button>`;
  $('#obBody').innerHTML = html;
  $('#obBody').onclick = e => {
    const b = e.target.closest('[data-v],[data-fill]'); if (!b) return;
    if (b.dataset.fill) { $('#obText').value = b.dataset.fill; obState.answers[s.key] = b.dataset.fill; renderOb(); return; }
    obState.answers[s.key] = b.dataset.v;
    if (s.key === 'interests') obState.genreMap = b.dataset.tab;
    renderOb();
  };
  $('#obNext').onclick = async () => {
    if (s.type === 'text') obState.answers[s.key] = $('#obText').value.trim();
    if (s.type === 'chips' && s.extraText && $('#obExtra')?.value.trim()) obState.answers[s.key] = $('#obExtra').value.trim();
    if (obState.step < OB_STEPS.length - 1) { obState.step++; renderOb(); return; }
    try {
      const a = obState.answers;
      await api('/api/prefs', { method: 'POST', body: new URLSearchParams({
        interests: a.interests || '', audience: a.audience || '', objective: a.objective || '',
        style: a.style || '', language: a.language || 'English' }) });
      activeGenre = obState.genreMap; store.set('ar_active_genre', activeGenre);
    } catch (e) { /* non-blocking */ }
    $('#ob').hidden = true;
    renderTabs(); onGenreChange(); renderChips();
  };
}
$('#obBack').onclick = () => { if (obState.step > 0) { obState.step--; renderOb(); } };
$('#obSkip').onclick = async () => {
  try { await api('/api/prefs', { method: 'POST', body: new URLSearchParams({ language: 'English' }) }); } catch (e) {}
  $('#ob').hidden = true;
};

/* ============ AI assistant chat ============ */
const CHAT_QUICK = [
  'Give me five viral reel ideas for my business',
  'I want to promote my restaurant. What reels should I create?',
  'Help me create a 30-second motivational reel',
  'I want to create educational content for beginners',
];
function chatHello() {
  if ($('#chatLog').children.length) return;
  $('#chatQuick').innerHTML = CHAT_QUICK.map(q => `<button type="button" class="chip-btn" data-q="${esc(q)}">${esc(q)}</button>`).join('');
  addBubble("Hi! I'm your Reel Assistant 🤖 Tell me what you want to create — or ask for ideas — and I'll help you make it.", 'bot');
}
function addBubble(text, who, ideaBtn) {
  const d = document.createElement('div');
  d.className = `bubble ${who}`;
  d.innerHTML = esc(text).replace(/\n/g, '<br>');
  $('#chatLog').appendChild(d);
  if (ideaBtn) {
    const b = document.createElement('button');
    b.className = 'use-idea'; b.textContent = '✨ Use this idea in the generator';
    b.onclick = () => { $('#userPrompt').value = ideaBtn; $('#chat').hidden = true; $('#userPrompt').focus(); renderPreview(); flash('Idea added — click Generate when ready!'); };
    d.appendChild(document.createElement('br')); d.appendChild(b);
  }
  $('#chatLog').scrollTop = $('#chatLog').scrollHeight;
}
async function sendChat(msg) {
  addBubble(msg, 'me');
  const t = document.createElement('div'); t.className = 'bubble bot typing'; t.textContent = '…';
  $('#chatLog').appendChild(t); $('#chatLog').scrollTop = $('#chatLog').scrollHeight;
  try {
    const r = await api('/api/assistant', { method: 'POST', body: new URLSearchParams({ message: msg }) });
    t.remove();
    addBubble(r.reply, 'bot');
    (r.ideas || []).slice(0, 5).forEach(i => addBubble(i, 'bot idea', i));
  } catch (e) { t.remove(); addBubble('Sorry — I hit an error. Try again in a moment.', 'bot'); }
}
$('#chatFab').onclick = () => { $('#chat').hidden = !$('#chat').hidden; if (!$('#chat').hidden) chatHello(); };
$('#chatClose').onclick = () => { $('#chat').hidden = true; };
$('#chatForm').onsubmit = e => {
  e.preventDefault();
  const m = $('#chatInput').value.trim(); if (!m) return;
  $('#chatInput').value = ''; sendChat(m);
};
$('#chatQuick').onclick = e => { const b = e.target.closest('[data-q]'); if (b) sendChat(b.dataset.q); };

boot();
