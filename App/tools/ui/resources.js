'use strict';
const $ = sel => document.querySelector(sel);
const bridge = window.chrome.webview, waiting = new Map();
let id = 0, current, timer, closed = false;
function request(op, data = null, option = '') {
  return new Promise(resolve => {
    waiting.set(++id, resolve);
    bridge.postMessage({id, op, data, option});
  });
}
bridge.addEventListener('message', ({data}) => {
  const callback = waiting.get(data.id);
  waiting.delete(data.id);
  if (callback) callback(data.result);
});
const icons = {
  start:'M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
  pause:'M8 5v14m8-14v14',
  resume:'M7 4v16l13-8z',
  finish:'M4 12h16m-7-7 7 7-7 7',
  retry:'M4 5v6h6M4 11a8 8 0 1 1 1 6'
};
const title = {
  managed:'Manage downloads', checking:'Checking local files…', idle:'Set up local voices', running:'Setting up Voice Studio',
  paused:'Download paused', cancelled:'Download cancelled', cancelling:'Cancelling download…',
  pausing:'Pausing download…', error:'Setup needs attention', done:'Your studio is ready', ready:'Opening Voice Studio…'
};
const text = {
  managed:'Your speech files are installed. You can verify all four models offline.',
  checking:'Studio checks this installation before offering any downloads.',
  running:'Pause at any time. Closing this window saves your progress for next time.',
  paused:'Your progress is saved. Resume now or close Studio and come back later.',
  pausing:'Saving your progress on this PC.', cancelling:'Keeping installed files and your voice library.',
  cancelled:'Unfinished downloads were removed. Installed files and your voices are safe.',
  error:'Your voices and recordings are safe.', done:'You can now record, clone and transcribe offline.',
  ready:'All required files are available on this PC.'
};
function bytes(n) {
  if (!n) return '0 B';
  const unit = Math.max(0, Math.min(3, Math.floor(Math.log10(n) / 3)));
  return (n / 1000**unit).toLocaleString('en-US', {maximumFractionDigits:unit === 3 ? 2 : 1})
       + ' ' + ['B','KB','MB','GB'][unit];
}
function button(action, label, icon = action) {
  const b = $('#primary');
  b.hidden = !action;
  if (!action) return;
  if (b.dataset.action !== action || b.textContent !== label) {
    b.dataset.action = action;
    b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[icon]}"/></svg>`;
    b.append(document.createTextNode(label));
  }
}
function render(s) {
  current = s;
  const phase = s.phase, active = ['running','pausing','cancelling'].includes(phase);
  const managed = phase === 'managed';
  const finished = ['ready','done','managed'].includes(phase);
  const idle = ['idle','cancelled'].includes(phase), plan = Boolean(s.groups);
  const lowSpace = plan && idle && s.space > s.free;
  $('#title').textContent = managed && s.verified ? 'All four models verified' : title[phase];
  $('#explain').textContent = text[phase] || (s.remaining ?
    'Download the missing files once to create and transcribe speech offline.' :
    'Studio can finish setup using files already on this PC.');
  if (managed) $('#explain').textContent = s.verified ?
    'All model files match this release. You can open Studio and work offline.' :
    s.choose ? 'Verify the models offline or select a different speech engine to review the download size.' : text.managed;
  if (idle && s.active && s.active !== s.engine)
    $('#explain').textContent = 'Your existing models stay in place. Studio will keep the previous engine so you can switch back.';
  $('#components').hidden = !plan;
  $('#about').hidden = !plan || finished;
  $('#problem').hidden = phase !== 'error' && !lowSpace;
  $('#problem').textContent = lowSpace ? 'Free some disk space, then check again.' : s.error || '';
  $('#disk').hidden = !plan || !idle;
  if (plan) {
    $('#disk').textContent = `Allow ${bytes(s.space)} for setup  ·  ${bytes(s.free)} available on ${s.drive || 'this drive'}`;
    $('#engineChoice').hidden = !s.choose || !(idle || managed);
    if ($('#engineChoice').value !== s.engine) $('#engineChoice').value = s.engine;
    $('#engineInfo').textContent = s.engine === 'source' ? 'Processing and audio tools' :
      s.choose && (idle || managed) ? (s.engine === 'cu128' ? 'For compatible NVIDIA cards' : 'Works without a graphics card') :
      (s.engine === 'cu128' ? 'NVIDIA + CPU' : 'CPU only');
    const order = ['engine','qwen','whisper'];
    for (const group of order) {
      const row = $('#' + group);
      const complete = finished || (!s.groups[group] && !s.local.includes(group)) ||
        ((active || phase === 'paused' || phase === 'error') &&
          order.indexOf(s.group) > order.indexOf(group) && s.action && s.action !== 'check');
      row.classList.toggle('complete', complete);
      row.classList.toggle('current', active && s.group === group);
      row.querySelector('.size').textContent = complete ? '✓ Ready' :
        s.groups[group] ? bytes(s.groups[group]) : 'On this PC';
    }
  }
  const meter = $('#meter');
  meter.hidden = !(active || phase === 'checking' || (phase === 'paused' || phase === 'error') && s.saved);
  if (!meter.hidden) {
    const progress = $('progress');
    const percent = s.total ? s.done * 100 / s.total : 0;
    const status = {connect:'Connecting',check:'Checking local files',verify:'Verifying',copy:'Copying',
                    download:'Downloading',retry:'Reconnecting',install:'Installing'};
    const file = !s.name ? '' : s.group === 'engine' ? s.name.split('-')[0].replaceAll('_', ' ') :
      s.group === 'whisper' ? 'Whisper' : s.name.includes('speech_tokenizer/') ? 'Shared audio files' :
      s.name.includes('CustomVoice') ? 'Voice presets' : s.name.includes('VoiceDesign') ? 'Voice design' : 'Voice cloning';
    $('#activity').title = s.name || '';
    $('#activity').textContent = (phase === 'paused' ? 'Paused' : status[s.action] || 'Preparing') + (file ? '  ·  ' + file : '');
    if (s.total && phase !== 'checking') {
      progress.value = percent;
      $('#percent').textContent = Math.floor(percent) + '%';
    } else {
      progress.removeAttribute('value');
      $('#percent').textContent = '';
    }
    $('#amount').textContent = s.total ? `${bytes(s.done)} of ${bytes(s.total)}` : 'On this PC';
    $('#speed').textContent = s.action === 'download' && phase === 'running' && s.speed ? bytes(s.speed) + '/s' :
      (s.action === 'install' && phase === 'running' ? 'Package ' + s.step + ' of ' + s.packages : '');
  }
  $('#defer').textContent = idle ? 'Set up later' : active ? 'Pause and close' : 'Close';
  $('#defer').hidden = ['ready','cancelling','pausing'].includes(phase);
  $('#verify').hidden = !managed;
  $('#cancel').hidden = !(phase === 'running' || phase === 'paused' || (phase === 'error' && s.saved));
  if ($('#confirm').open && $('#cancel').hidden && phase !== 'pausing') $('#confirm').close();
  if (lowSpace) button('check', 'Check again', 'retry');
  else if (idle) button('start', s.remaining ? 'Download ' + bytes(s.remaining) :
    (s.active && s.active !== s.engine ? 'Switch engine' : 'Finish setup'));
  else if (phase === 'paused') button('start', 'Resume', 'resume');
  else if (phase === 'error') button(plan ? 'start' : 'check', 'Retry', 'retry');
  else if (phase === 'running') button('pause', 'Pause');
  else if (managed || phase === 'done') button('finish', 'Open Voice Studio');
  else button(null);
}
function exit() {
  closed = true;
  clearTimeout(timer);
  bridge.postMessage({id:++id, op:'exit'});
}
async function refresh(op, data) {
  if (closed) return;
  clearTimeout(timer);
  const state = await request(op, data);
  if (closed) return;
  clearTimeout(timer);
  if (op === 'finish') {
    if (state) exit();
    else await refresh('status');
    return;
  }
  render(state);
  if (state.phase === 'ready') return refresh('finish');
  if (['checking','running','pausing','cancelling'].includes(state.phase))
    timer = setTimeout(() => refresh('status'), 240);
}
$('#engineChoice').onchange = event => refresh('choose', event.target.value);
$('#primary').onclick = () => refresh($('#primary').dataset.action);
$('#verify').onclick = () => refresh('verify');
$('#cancel').onclick = () => {
  $('#confirm').showModal();
  $('#back').focus();
  if (current.phase === 'running') refresh('pause');
};
$('#back').onclick = () => $('#confirm').close();
$('#discard').onclick = () => { $('#confirm').close(); refresh('cancel'); };
$('#defer').onclick = exit;
window.requestClose = exit;
const boot = refresh('check');
