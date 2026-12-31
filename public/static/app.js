import { CheckFailed, Stopped, StoreRunner, scenarios } from './runner.js';
import { explain, sentryEvent } from './report.js';

const $ = (id) => document.getElementById(id);
const quick = matchMedia('(prefers-reduced-motion: reduce)').matches;
const results = [];
let filter = 'all';
let stopper = null;

function el(tag, options = {}, ...children) {
  const { data = {}, on = {}, ...props } = options;
  const node = Object.assign(document.createElement(tag), props);
  Object.assign(node.dataset, data);
  for (const [name, handler] of Object.entries(on)) node.addEventListener(name, handler);
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}
const pairs = (className, items) => el('dl', { className }, ...items.filter(([, value]) => value).map(([name, value]) => el('div', {}, el('dt', { textContent: name }), el('dd', { textContent: value }))));
const say = (text) => { $('announce').textContent = text; };

/* Tabs */
const tabs = [...document.querySelectorAll('[role=tab]')];
function openTab(tab) {
  for (const item of tabs) {
    const on = item === tab;
    item.setAttribute('aria-selected', on);
    item.tabIndex = on ? 0 : -1;
    $(item.getAttribute('aria-controls')).hidden = !on;
  }
}
for (const tab of tabs) {
  tab.addEventListener('click', () => openTab(tab));
  tab.addEventListener('keydown', (event) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    const next = tabs[(tabs.indexOf(tab) + 1) % tabs.length];
    openTab(next);
    next.focus();
  });
}

/* Results */
function resultCard(result) {
  const failed = !result.success;
  const card = el('article', { className: `result ${failed ? 'failed' : 'passed'}` },
    el('div', { className: 'resultTop' },
      el('div', {}, el('h3', { textContent: result.title }), el('p', { textContent: result.scenario }), el('p', { textContent: result.where })),
      el('span', { className: 'badge', textContent: failed ? 'Failed' : 'Passed' })));
  if (failed) {
    card.append(pairs('facts', [['Failed at', result.step], ['Expected', result.expected], ['Saw', result.actual], ['Error', result.expected ? null : result.error]]));
    card.append(el('div', { className: 'why' },
      el('h4', { textContent: 'Why it probably failed' }),
      el('p', { className: 'by', textContent: result.analysis_by === 'rules' ? 'Worked out by fixed rules, not an AI model' : `Written by ${result.analysis_by}. It can be wrong.` }),
      result.reasons
        ? pairs('', [['What went wrong', result.reasons.wrong], ['Likely cause', result.reasons.cause], ['Try first', result.reasons.fix], ['Severity', result.reasons.severity]])
        : el('p', { className: 'text', textContent: result.analysis })));
    if (result.event) {
      card.append(el('details', {}, el('summary', { textContent: 'What a live run would send to Sentry' }),
        el('p', { className: 'plain', textContent: 'A preview built from this test. Nothing was sent.' }),
        el('pre', { tabIndex: 0, textContent: JSON.stringify(result.event, null, 2) })));
    } else {
      card.append(el('p', { textContent: result.sentry_event_id ? `Sent to Sentry as ${result.sentry_event_id}.` : 'Sentry is off on this server, so nothing was sent there.' }));
    }
    if (result.again) card.append(el('button', { type: 'button', className: 'quiet', textContent: 'Run it again with the bugs fixed', on: { click: result.again } }));
  } else if (result.details) {
    card.append(el('p', { textContent: result.details }));
  }
  if (result.cost_usd) card.append(el('p', { textContent: `Cost: $${result.cost_usd}` }));
  return card;
}

function draw() {
  $('countAll').textContent = results.length;
  $('countPassed').textContent = results.filter((item) => item.success).length;
  $('countFailed').textContent = results.filter((item) => !item.success).length;
  const shown = results.filter((item) => filter === 'all' || item.success === (filter === 'passed'));
  $('results').replaceChildren(...(shown.length ? shown.map(resultCard) : [el('p', { className: 'empty', textContent: results.length ? `No ${filter} tests yet.` : 'Run a test and its result shows here.' })]));
}
function addResult(result) {
  results.unshift(result);
  draw();
  say(`${result.title} ${result.success ? 'passed' : `failed: ${result.actual || result.error}`}`);
  $('results').firstElementChild?.scrollIntoView({ block: 'nearest', behavior: quick ? 'auto' : 'smooth' });
}
for (const button of document.querySelectorAll('[data-show]')) {
  button.addEventListener('click', () => {
    filter = button.dataset.show;
    document.querySelectorAll('[data-show]').forEach((item) => item.setAttribute('aria-pressed', item === button));
    draw();
  });
}

/* Sample store */
scenarios.forEach((item, index) => {
  $('scenarioList').append(el('label', { className: 'pick' },
    el('input', { type: 'radio', name: 'scenario', value: item.id, checked: index === 0 }),
    el('strong', { textContent: item.name }), el('span', { textContent: item.scenario })));
});

function drawStep({ name, state }) {
  const last = $('steps').lastElementChild;
  if (last?.dataset.name === name && last.className === 'running') last.className = state;
  else {
    $('steps').querySelector('.waiting')?.remove();
    $('steps').append(el('li', { className: state, textContent: name, data: { name } }));
  }
}

async function runOne(item, bugs, signal) {
  $('steps').replaceChildren();
  $('stepsTitle').textContent = `Steps: ${item.name.toLowerCase()}`;
  $('cursor').hidden = true;
  const showAddress = (path) => { $('address').textContent = `sample store${path === '/' ? '' : path}`; };
  const runner = new StoreRunner({ frame: $('store'), cursor: $('cursor'), onStep: drawStep, onAddress: showAddress, signal, quick });
  const base = { title: item.name, scenario: item.scenario, where: `Sample store, ${bugs ? 'with two bugs' : 'bugs fixed'}` };
  try {
    await runner.open(bugs);
    showAddress('/');
    await item.run(runner);
    addResult({ ...base, success: true, details: `All ${$('steps').children.length} steps worked.` });
  } catch (error) {
    if (!(error instanceof CheckFailed)) throw error;
    const { evidence } = error;
    showAddress(evidence.page || '/');
    const reasons = explain(evidence);
    const url = new URL(`/store?bugs=${bugs ? 1 : 0}#${evidence.page || '/'}`, location.href).href;
    addResult({
      ...base, success: false, reasons, analysis_by: 'rules',
      step: evidence.step, expected: evidence.expected, actual: evidence.actual,
      event: sentryEvent({ url, scenario: item.scenario, evidence, analysis: `${reasons.wrong} ${reasons.cause}` }),
      again: bugs ? () => { document.querySelector('[name=version][value=fixed]').checked = true; runSample([item], false); } : null,
    });
  }
}

async function runSample(list, bugs) {
  if (stopper) return;
  stopper = new AbortController();
  const busy = (on) => {
    for (const id of ['runSample', 'runAll']) $(id).disabled = on;
    $('stopSample').hidden = !on;
    $('runSample').textContent = on ? 'Running…' : 'Run test';
  };
  busy(true);
  if (matchMedia('(max-width: 860px)').matches) $('store').closest('.card').scrollIntoView({ behavior: quick ? 'auto' : 'smooth' });
  try {
    for (const item of list) await runOne(item, bugs, stopper.signal);
  } catch (error) {
    $('steps').append(el('li', { className: 'waiting', textContent: error instanceof Stopped ? 'Stopped.' : error.message }));
  } finally {
    stopper = null;
    busy(false);
  }
}
const withBugs = () => document.querySelector('[name=version]:checked').value === 'bugs';
$('sampleForm').addEventListener('submit', (event) => {
  event.preventDefault();
  const id = document.querySelector('[name=scenario]:checked').value;
  runSample(scenarios.filter((item) => item.id === id), withBugs());
});
$('runAll').addEventListener('click', () => runSample(scenarios, withBugs()));
$('stopSample').addEventListener('click', () => stopper?.abort());

/* Live site */
const liveForm = $('liveForm');
liveForm?.addEventListener('submit', async (event) => {
  event.preventDefault();
  const { token, ...job } = Object.fromEntries(new FormData(liveForm));
  const call = async (path, options = {}) => {
    const response = await fetch(`/api/runs${path}`, { ...options, headers: { 'Content-Type': 'application/json', 'X-QA-Token': token } });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `The server answered with an error (${response.status}).`);
    return data;
  };
  const status = (text, problem = false) => { $('liveStatus').className = `status${problem ? ' problem' : ''}`; $('liveStatus').replaceChildren(text); };
  let id;
  const stop = () => { status('Stopping…'); call(`/${id}/cancel`, { method: 'POST' }).catch((error) => status(error.message, true)); };
  $('runLive').disabled = true;
  try {
    status('Starting the cloud browser…');
    ({ id } = await call('', { method: 'POST', body: JSON.stringify(job) }));
    $('stopLive').hidden = false;
    $('stopLive').addEventListener('click', stop);
    let watching = false;
    let misses = 0;
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 2500));
      let now;
      try { now = await call(`/${id}`); misses = 0; } catch (error) { if ((misses += 1) >= 5) throw error; continue; }
      if (now.done) break;
      if (now.live_url && !watching) {
        watching = true;
        status(el('a', { href: now.live_url, target: '_blank', rel: 'noopener noreferrer', textContent: 'Watch the agent’s browser' }));
      } else if (!watching) status('The agent is working…');
    }
    status('Reading the result…');
    const result = await call(`/${id}/report`, { method: 'POST', body: JSON.stringify(job) });
    addResult({ ...result, title: job.url, where: `Live site, ${result.model || 'default model'}` });
    status('');
  } catch (error) {
    status(error.message, true);
  } finally {
    $('runLive').disabled = false;
    $('stopLive').hidden = true;
    $('stopLive').removeEventListener('click', stop);
  }
});

draw();
