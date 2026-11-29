"use strict";
// All dynamic values are inserted with textContent/DOM APIs. Never innerHTML.
const $ = id => document.getElementById(id);
let profiles = [];
let running = false;

function headers() {
  const t = $('token').value.trim();
  return t ? {'Authorization': 'Bearer ' + t} : {};
}

async function api(path, opts = {}) {
  opts.headers = {...(opts.headers || {}), ...headers(), 'Content-Type': 'application/json'};
  const r = await fetch('/api' + path, opts);
  const d = await r.json().catch(() => ({detail: r.statusText}));
  if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
  return d;
}

function option(value, label) {
  const o = document.createElement('option');
  o.value = value;
  o.textContent = label;
  return o;
}

function pill(label, value, cls) {
  const span = document.createElement('span');
  span.className = 'pill';
  span.appendChild(document.createTextNode(label + ': '));
  const b = document.createElement('b');
  if (cls) b.className = cls;
  b.textContent = value;
  span.appendChild(b);
  return span;
}

async function refreshStatus() {
  try {
    const s = await api('/health');
    $('status').replaceChildren(
      pill('local', s.settings.local_available ? 'ready' : 'not configured',
           s.settings.local_available ? 'ok' : 'bad'),
      pill('hosted', s.settings.hosted_available ? 'ready' : 'not configured',
           s.settings.hosted_available ? 'ok' : 'bad'),
      pill('models loaded', String(s.resources.loaded.length)),
      pill('est memory', s.resources.used_mb_est + '/' + s.resources.budget_mb + ' MB')
    );
    $('task').replaceChildren(...s.tasks.map(t => option(t, t)));
    const p = await api('/profiles');
    profiles = p.profiles;
    const modelOptions = [option('', 'auto (smallest suitable)')];
    for (const x of profiles) {
      modelOptions.push(option(x.id, x.label + ' ' + x.quantization + ' (~' + x.est_memory_mb + ' MB)'));
    }
    modelOptions.push(option('hosted:auto', 'hosted provider'));
    $('model').replaceChildren(...modelOptions);
    await refreshWorkspaces();
  } catch (e) {
    $('status').textContent = 'ERROR ' + e.message;
  }
}

async function refreshWorkspaces() {
  const d = await api('/workspaces');
  const cur = $('ws').value;
  $('ws').replaceChildren(...d.workspaces.map(w => option(w.name, w.name)));
  if (cur) $('ws').value = cur;
  await refreshFiles();
}

async function refreshFiles() {
  const n = $('ws').value;
  if (!n) { $('file').replaceChildren(); return; }
  const d = await api('/workspaces/' + encodeURIComponent(n) + '/files');
  const cur = $('file').value;
  $('file').replaceChildren(...d.files.map(f => option(f, f)));
  if (cur) $('file').value = cur;
  if ($('file').value) await loadSelectedFile();
}

async function loadSelectedFile() {
  const n = $('ws').value, f = $('file').value;
  if (!n || !f) return;
  try {
    const d = await api('/workspaces/' + encodeURIComponent(n) + '/file?path=' + encodeURIComponent(f));
    $('editor').value = d.content;
  } catch (e) {
    $('result').textContent = 'failed to load file: ' + e.message;
  }
}

$('refresh').addEventListener('click', refreshStatus);
$('ws').addEventListener('change', refreshFiles);
$('file').addEventListener('change', loadSelectedFile);

$('newWs').addEventListener('click', async () => {
  const name = prompt('Workspace name (letters, digits, - and _)');
  if (!name) return;
  try {
    await api('/workspaces', {method: 'POST', body: JSON.stringify({name})});
    await refreshWorkspaces();
  } catch (e) { alert(e.message); }
});

$('save').addEventListener('click', async () => {
  const n = $('ws').value, f = $('file').value || 'main.txt';
  if (!n) { alert('Create a workspace first'); return; }
  try {
    await api('/workspaces/' + encodeURIComponent(n) + '/file',
              {method: 'PUT', body: JSON.stringify({path: f, content: $('editor').value})});
    await refreshFiles();
    $('file').value = f;
    $('result').textContent = 'saved ' + f;
  } catch (e) { alert(e.message); }
});

$('del').addEventListener('click', async () => {
  const n = $('ws').value, f = $('file').value;
  if (!n || !f) return;
  try {
    await api('/workspaces/' + encodeURIComponent(n) + '/file?path=' + encodeURIComponent(f),
              {method: 'DELETE'});
    $('editor').value = '';
    await refreshFiles();
  } catch (e) { alert(e.message); }
});

$('unload').addEventListener('click', async () => {
  try {
    await api('/models/unload', {method: 'POST', body: '{}'});
    await refreshStatus();
  } catch (e) { $('result').textContent = 'unload failed: ' + e.message; }
});

$('run').addEventListener('click', async () => {
  if (running) return;
  running = true;
  $('run').disabled = true;
  $('result').textContent = 'running…';
  $('output').textContent = '';
  try {
    const body = {
      task: $('task').value, prompt: $('prompt').value, mode: $('mode').value,
      model_id: $('model').value || null,
      workspace: $('ws').value || null, file: $('file').value || null,
      allow_escalation: $('consent').checked
    };
    const r = await api('/tasks/run', {method: 'POST', body: JSON.stringify(body)});
    $('result').textContent = 'ok · ' + r.runtime + ' · ' + r.profile_id + ' · ' +
      r.mode + ' · ' + r.latency_ms + ' ms · load ' + r.load_ms + ' ms · ~' + r.est_memory_mb + ' MB';
    $('output').textContent = r.text;
  } catch (e) {
    $('result').textContent = 'failed: ' + e.message;
  } finally {
    running = false;
    $('run').disabled = false;
  }
});

refreshStatus();
