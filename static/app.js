const $ = s => document.querySelector(s);
const api = async (url, opt = {}) => {
  let r = await fetch(url, opt);
  let j = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(j.detail || 'Request failed');
  return j;
};
const badgeClass = s => ({
  AWAITING_APPROVAL: 'warn', APPROVED: 'ok', PUBLISHED: 'ok', PROCESSING: 'info',
  SCHEDULED: 'info', RENDER_FAILED: 'err', QUALITY_FAILED: 'err', PUBLISH_FAILED: 'err'
}[s] || '');
const chips = t => (t || '').split(/\s+/).filter(Boolean)
  .map(h => `<span class="chip">${h}</span>`).join('');

async function boot() {
  try {
    let u = await api('/api/me');
    $('#auth').hidden = true; $('#app').hidden = false; $('#who').textContent = u.name;
    await load();
  } catch (e) {
    $('#auth').hidden = false; $('#app').hidden = true;
  }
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

$('#brand').onsubmit = async e => {
  e.preventDefault();
  try {
    await api('/api/brand', { method: 'POST', body: new FormData(e.target) });
    $('#status').innerHTML = '<span class="ok-msg">✓ Profile saved.</span>';
  } catch (x) { alert(x.message); }
};

const genBtn = $('#generate');
genBtn.onclick = async () => {
  genBtn.disabled = true;
  const old = genBtn.textContent;
  genBtn.textContent = '⏳ Generating…';
  $('#status').textContent = 'Scripting, rendering your MP4… this takes ~20 seconds.';
  try {
    await api('/api/reels/generate', { method: 'POST' });
    $('#status').innerHTML = '<span class="ok-msg">✓ Reel generated — scroll down to watch.</span>';
    load();
  } catch (x) { alert(x.message); $('#status').textContent = ''; }
  finally { genBtn.disabled = false; genBtn.textContent = old; }
};

$('#logout').onclick = async () => { await api('/api/logout', { method: 'POST' }); boot(); };

async function load() {
  let brand = await api('/api/brand');
  if (brand) for (let [k, v] of Object.entries(brand)) {
    let el = $(`#brand [name="${k}"]`); if (el) el.value = v ?? '';
  }
  let rows = await api('/api/reels');
  $('#reels').innerHTML = rows.map(r => `
    <article class="card reel">
      <div class="reel-top">
        <span class="badge ${badgeClass(r.status)}">${r.status}</span>
        <div class="score">${Math.round(r.quality_score)}<small>/100</small></div>
      </div>
      <h3>${r.title}</h3>
      <small>${r.topic}</small>
      ${r.video_url ? `<video controls preload="metadata" src="${r.video_url}"></video>` : ''}
      <p class="hook">“${r.hook}”</p>
      <p class="caption">${r.caption}</p>
      <div class="chips">${chips(r.hashtags)}</div>
      <div class="actions">
        ${r.status === 'AWAITING_APPROVAL' ? `<button onclick="approve(${r.id})">✓ Approve</button>` : ''}
        ${r.status === 'APPROVED' ? `<button onclick="publishReel(${r.id})">🚀 Publish</button>` : ''}
        ${r.video_url ? `<a class="btn ghost" href="${r.video_url}" download>⬇ Download</a>` : ''}
      </div>
    </article>`).join('') || '<p class="empty">No Reels yet — hit <b>⚡ Generate Reel</b> above ✨</p>';
}
async function approve(id) { await api(`/api/reels/${id}/approve`, { method: 'POST' }); load(); }
async function publishReel(id) { let x = await api(`/api/reels/${id}/publish`, { method: 'POST' }); alert(x.message); load(); }

boot();
