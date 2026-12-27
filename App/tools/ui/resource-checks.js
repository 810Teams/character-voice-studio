'use strict';
// Only the hidden desktop check calls this. Python supplies an isolated, offline test source.
window.runTests = async () => {
  const steps = [], pages = [], overflows = [];
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  function check(ok, label) {
    if (!ok) throw Error(label);
    steps.push(label);
  }
  async function waitFor(fn) {
    for (let i = 0; i < 450; i++) {
      if (fn()) return;
      await sleep(35);
    }
    throw Error('Timed out waiting for ' + fn + ', state ' + current?.phase);
  }
  async function snapshot(name) {
    await sleep(120);
    for (const el of document.querySelectorAll('body, .setup, .sheet, .component, .footer, button, .actions, dialog')) {
      if (el.clientWidth && el.scrollWidth > el.clientWidth + 2) overflows.push(name + ' ' + el.tagName);
    }
    pages.push(name);
    await request('snapshot', {}, name);
  }
  const choose = value => {
    $('#engineChoice').value = value;
    $('#engineChoice').dispatchEvent(new Event('change'));
  };
  try {
    await boot;
    await waitFor(() => ['idle','managed'].includes(current.phase));
    check(!$('#primary').hidden && !$('#defer').hidden && $('#meter').hidden, 'A download needs a click');
    if (current.phase === 'managed') {
      await snapshot('download-manage');
      choose('cu128');
      await waitFor(() => current.phase === 'idle' && current.engine === 'cu128');
      check(current.groups.engine > 0 && !current.groups.qwen && !current.groups.whisper, 'Engine switch reuses models');
      choose('cpu');
      await waitFor(() => current.phase === 'managed');
      $('#verify').click();
      await waitFor(() => current.verified);
      check(current.phase === 'managed', 'Optional offline model verification');
    } else if (current.choose) {
      choose('cu128');
      await waitFor(() => current.engine === 'cu128');
      const large = current.total;
      await snapshot('download-welcome');
      choose('cpu');
      await waitFor(() => current.engine === 'cpu');
      check(current.total < large, 'CPU changes the transfer before consent');
      await request('resize', {}, 'small');
      $('#about').open = true;
      await snapshot('download-cpu');
      check(current.phase === 'idle', 'Inspecting sources starts no download');
    } else {
      $('#primary').click();
      await waitFor(() => current.phase === 'running' && current.done > 0);
      await snapshot('download-working');
      $('#cancel').click();
      await snapshot('download-confirm');
      $('#back').click();
      check(!$('#confirm').open, 'Cancel can be dismissed');
      await waitFor(() => current.phase === 'paused');
      $('#cancel').click();
      $('#discard').click();
      await waitFor(() => current.phase === 'cancelled');
      check(!current.done, 'Confirmed cancellation clears partial data');
      $('#primary').click();
      await waitFor(() => current.phase === 'running' && current.done > 0);
      $('#primary').click();
      await waitFor(() => current.phase === 'paused');
      const saved = current.done;
      await snapshot('download-paused');
      check(saved > 0 && $('#primary').textContent === 'Resume', 'Pause keeps downloaded bytes');
      $('#primary').click();
      await waitFor(() => current.phase === 'done');
      check(current.done > saved && $('#primary').textContent === 'Open Voice Studio', 'Resume verifies the result');
      await snapshot('download-complete');
    }
    check(overflows.length === 0, 'Controls fit');
    await request('testDone', {ok:true, steps, pages, overflows});
  } catch (err) {
    await request('testDone', {ok:false, steps, pages, overflows, error:String(err), stack:err.stack});
  }
  exit();
};
