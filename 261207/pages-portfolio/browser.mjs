import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { setTimeout as delay } from 'node:timers/promises';

const [stage, base, output] = process.argv.slice(2);
const chromePath = process.env.PAGES_CHROME;
assert(['before', 'after'].includes(stage) && base?.endsWith('/') && output && chromePath,
  'Set PAGES_CHROME and pass before|after, base URL, and output directory.');
const profile = await mkdtemp(resolve(tmpdir(), 'kenobix-pages-browser-'));
const legacy = '260502/kenshin/ui_kits/portfolio/';
const portfolio = '260502/kenobix/ui_kits/portfolio/';
const inputs = [['desktop', 1440, 1000], ['mobile', 360, 820], ['tablet', 768, 1024]];
const chrome = spawn(chromePath, [
  '--remote-debugging-pipe', '--disable-background-networking', '--disable-gpu',
  `--user-data-dir=${profile}`, 'about:blank',
], { stdio: ['ignore', 'ignore', 'inherit', 'pipe', 'pipe'] });
const pending = new Map();
let sequence = 0;
let buffer = '';
let session;
let events = [];
const allowed = new Set([new URL(base).origin]);
if (stage === 'before') {
  for (const origin of ['https://fonts.googleapis.com', 'https://fonts.gstatic.com', 'https://unpkg.com']) {
    allowed.add(origin);
  }
}

function cdp(method, params = {}, sessionId = session) {
  const id = ++sequence;
  return new Promise((resolveCommand, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(Error(`CDP timed out: ${method}`));
    }, 10000);
    pending.set(id, (message) => {
      clearTimeout(timer);
      if (message.error) reject(Error(JSON.stringify(message.error)));
      else resolveCommand(message.result);
    });
    chrome.stdio[3].write(JSON.stringify({ id, method, params, sessionId }) + '\0');
  });
}

chrome.stdio[4].setEncoding('utf8');
chrome.stdio[4].on('data', (chunk) => {
  buffer += chunk;
  const messages = buffer.split('\0');
  buffer = messages.pop();
  for (const entry of messages) {
    const message = JSON.parse(entry);
    if (message.method === 'Fetch.requestPaused') {
      const { requestId, request } = message.params;
      const permit = allowed.has(new URL(request.url).origin);
      cdp(permit ? 'Fetch.continueRequest' : 'Fetch.failRequest',
        permit ? { requestId } : { requestId, errorReason: 'BlockedByClient' }).catch(console.error);
    }
    if (['Log.entryAdded', 'Runtime.exceptionThrown', 'Runtime.consoleAPICalled'].includes(message.method)) {
      events.push(message);
    }
    pending.get(message.id)?.(message);
    pending.delete(message.id);
  }
});

async function js(expression) {
  const result = await cdp('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (result.exceptionDetails) throw Error(result.exceptionDetails.exception?.description ?? result.exceptionDetails.text);
  return result.result.value;
}

async function waitFor(expression) {
  for (let attempt = 0; attempt < 100; attempt++) {
    if (await js(expression).catch(() => false)) return;
    await delay(120);
  }
  throw Error(`Page condition timed out: ${expression}`);
}

async function navigate(path, condition) {
  events = [];
  const url = new URL(path, base).href;
  const response = await cdp('Page.navigate', { url });
  assert.equal(response.errorText, undefined, response.errorText);
  if (condition) await waitFor(condition);
  else await waitFor(`location.href === ${JSON.stringify(url)} && document.readyState === 'complete'`);
  await js('document.fonts.ready.then(() => true)');
}

async function capture(name, full = false) {
  const options = { format: 'png', captureBeyondViewport: full, fromSurface: true };
  if (full) {
    const { cssContentSize: { width, height } } = await cdp('Page.getLayoutMetrics');
    options.clip = { x: 0, y: 0, width, height, scale: 1 };
  }
  const { data } = await cdp('Page.captureScreenshot', options);
  await writeFile(resolve(output, `${stage}-${name}.png`), Buffer.from(data, 'base64'));
}

async function diagnostics() {
  return js(`({
    url: location.href,
    headings: Array.from(document.querySelectorAll('h1,h2')).map(el => el.textContent.trim()),
    viewport: innerWidth, client: document.documentElement.clientWidth, content: document.documentElement.scrollWidth,
    placeholderLinks: document.querySelectorAll('a[href="#"]').length,
    scripts: Array.from(document.scripts, el => el.getAttribute('src')).filter(Boolean),
    bodyFont: getComputedStyle(document.body).fontFamily,
    forms: document.forms.length
  })`);
}

async function activate(selector) {
  await js(`document.querySelector(${JSON.stringify(selector)}).click()`);
}

async function enterValue(selector, value) {
  await js(`(() => {
    const control = document.querySelector(${JSON.stringify(selector)});
    control.value = ${JSON.stringify(value)};
    control.dispatchEvent(new Event(control.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
  })()`);
}

async function key(name, code) {
  for (const type of ['keyDown', 'keyUp']) {
    await cdp('Input.dispatchKeyEvent', { type, key: name, code: name, windowsVirtualKeyCode: code });
  }
}

async function screenshotAt(selector, name) {
  await js(`document.querySelector(${JSON.stringify(selector)}).scrollIntoView()`);
  await capture(name);
}

async function checkStructure() {
  const bad = await js(`(() => {
    const headings = [...document.querySelectorAll('main h1, main h2, main h3')];
    const invalid = headings.filter((item, index) => !item.textContent.trim()
      || (index > 0 && Number(item.tagName[1]) > Number(headings[index - 1].tagName[1]) + 1));
    return {
      headingCounts: headings.filter(item => item.tagName === 'H1').length,
      invalid: invalid.map(item => item.outerHTML),
      imagesWithoutText: document.querySelectorAll('img:not([alt]), svg:not([aria-hidden]):not([aria-label])').length,
      controlsWithoutLabels: [...document.querySelectorAll('input, select')].filter(item => !item.labels.length).length,
      deadAnchors: [...document.querySelectorAll('a[href^="#"]')].filter(item => !document.getElementById(item.hash.slice(1))).length
    };
  })()`);
  assert.deepEqual(bad, { headingCounts: 1, invalid: [], imagesWithoutText: 0, controlsWithoutLabels: 0, deadAnchors: 0 });
}

async function checkContrast() {
  return js(`(() => {
    const tokens = getComputedStyle(document.documentElement);
    const pairs = [
      ['--ink', '--paper'], ['--ink', '--surface'], ['--ink', '--accent-wash'],
      ['--muted', '--paper'], ['--muted', '--surface'], ['--muted', '--accent-wash'],
      ['--accent', '--paper'], ['--accent', '--surface'], ['--accent', '--accent-wash'],
      ['--deep-muted', '--deep'], ['--signal', '--deep'], ['#f4faf8', '--deep'],
      ['--deep-muted', '#234850'], ['#f4faf8', '#234850'], ['#ffffff', '--accent'],
    ];
    const luminance = value => {
      const hex = (value.startsWith('--') ? tokens.getPropertyValue(value).trim() : value).slice(1);
      const expanded = hex.length === 3 ? [...hex].map(digit => digit + digit).join('') : hex;
      const rgb = expanded.match(/[a-f0-9]{2}/gi).map(pair => parseInt(pair, 16) / 255);
      return rgb.map((channel) => channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4)
        .reduce((sum, value, index) => sum + value * [.2126, .7152, .0722][index], 0);
    };
    return pairs.map(pair => {
      const [a, b] = pair.map(luminance);
      return { pair, ratio: (Math.max(a, b) + .05) / (Math.min(a, b) + .05) };
    });
  })()`);
}

async function acceptance() {
  await cdp('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await cdp('Emulation.setTouchEmulationEnabled', { enabled: false });
  await navigate('');
  await waitFor('document.documentElement.dataset.ready === "true"');
  const source = await js('fetch("docs/project-catalog.json").then(response => response.json())');
  const keys = Object.keys(source.projects);
  const groups = Object.values(source.pages).filter(item => item.category !== 'entry');
  const received = await js('[...document.querySelectorAll("[data-project]")].map(item => item.dataset.project)');
  assert.deepEqual(received.sort(), keys.sort(), 'Catalog should show each project exactly once.');
  assert.equal(await js('document.querySelectorAll(".resource-items > li").length'), groups.length);
  const byCategory = Object.groupBy(Object.values(source.projects), item => item.category);
  assert.deepEqual(await js('[...document.querySelectorAll(".catalog-domains [data-category]")].slice(1).map(e => [e.dataset.category, +e.querySelector("span").textContent])'),
    Object.keys(source.categories).filter(category => category !== 'learning').map(category => [category, byCategory[category].length]));
  await checkStructure();
  const contrast = await checkContrast();
  assert.ok(contrast.every(({ ratio }) => ratio >= 4.5), JSON.stringify(contrast));
  assert.equal(await js("matchMedia('(prefers-reduced-motion: reduce)').matches"), true);
  await key('Tab', 9);
  assert.deepEqual(await js(`[document.activeElement.className, document.activeElement.matches(':focus-visible'),
    getComputedStyle(document.activeElement).outlineStyle]`), ['skip', true, 'solid']);
  await key('Enter', 13);
  assert.equal(await js('document.activeElement.id'), 'main');
  await js('document.activeElement.blur()');
  await screenshotAt('#catalog', 'catalog-desktop');
  await activate('[data-category="distributed"]');
  assert.match(await js('location.search'), /category=distributed/);
  await enterValue('select[name="tech"]', 'Python');
  await enterValue('input[name="q"]', 'ｒａｆｔ');
  assert.deepEqual(await js('[...document.querySelectorAll("#project-results [data-project]")].map(item => item.dataset.project)'), ['raft-kv']);
  await js('document.getElementById("resources-technical").open = true');
  await activate('#language');
  assert.deepEqual(await js(`[document.documentElement.lang, location.hash,
    document.querySelector('[name=q]').value, document.querySelector('[name=category]').value,
    document.querySelector('[name=tech]').value, document.activeElement.id,
    document.getElementById('resources-technical').open]`),
    ['en', '#main', 'ｒａｆｔ', 'distributed', 'Python', 'language', true]);
  await checkStructure();
  const englishURL = await js('location.href');
  await navigate(englishURL);
  await waitFor('document.documentElement.dataset.ready === "true"');
  assert.equal(await js('document.getElementById("results-count").textContent'), `1 of ${keys.length - byCategory.learning.length} projects`);
  await screenshotAt('#catalog', 'catalog-en-desktop');
  await activate('#project-results [data-project="raft-kv"] a');
  await waitFor('document.documentElement.dataset.ready === "true" && new URL(location.href).searchParams.get("id") === "raft-kv"');
  assert.equal(await js('document.querySelector(".back-link a").textContent'), 'Back to project catalog');
  await activate('.back-link a');
  await waitFor('document.documentElement.dataset.ready === "true" && location.hash === "#catalog"');
  assert.equal(await js('document.getElementById("results-count").textContent'), `1 of ${keys.length - byCategory.learning.length} projects`);
  assert.deepEqual(await js(`[document.querySelector('[name=q]').value, document.querySelector('[name=category]').value,
    document.querySelector('[name=tech]').value]`), ['ｒａｆｔ', 'distributed', 'Python']);
  await enterValue('input[name="q"]', 'no-project-matches-this');
  assert.match(await js('document.querySelector(".empty").textContent'), /No projects match/);
  await activate('button[type="reset"]');
  assert.equal(await js('document.querySelectorAll("#project-results [data-project]").length'), keys.length - byCategory.learning.length);
  await js('history.back()');
  await waitFor('document.querySelector(".empty")');
  await cdp('Emulation.setDeviceMetricsOverride', { width: 360, height: 820, deviceScaleFactor: 1, mobile: true });
  await navigate('?lang=en#catalog');
  await waitFor('document.documentElement.dataset.ready === "true"');
  assert.equal(await js('getComputedStyle(document.querySelector(".filter-domain")).display'), 'grid');
  await enterValue('select[name="category"]', 'network');
  assert.equal(await js('document.querySelectorAll("#project-results [data-project]").length'), byCategory.network.length);
  await screenshotAt('#catalog', 'catalog-en-mobile');
  await activate('#project-results [data-project="linux-permissions"] a');
  await waitFor('document.documentElement.dataset.ready === "true" && new URL(location.href).searchParams.get("id") === "linux-permissions"');
  await activate('.back-link a');
  await waitFor('document.documentElement.dataset.ready === "true" && location.hash === "#catalog"');
  assert.equal(await js('document.querySelector("select[name=category]").value'), 'network');

  const destinations = new Set();
  for (const id of keys) {
    await navigate(`${portfolio}project/?id=${id}&lang=en`);
    await waitFor('document.documentElement.dataset.ready === "true"');
    await checkStructure();
    assert.equal(await js('document.querySelector("h1").textContent'), source.projects[id].name.en, id);
    assert.equal(await js('document.querySelector(".detail-heading p").textContent'), source.projects[id].summary.en, id);
    assert.equal(await js('document.querySelector("link[rel=canonical]").href'),
      new URL(`${portfolio}project/?id=${id}`, base).href, id);
    const urls = await js('[...document.querySelectorAll(".detail-section a")].map(item => item.href)');
    urls.forEach(url => destinations.add(url));
    assert.ok(urls.some(url => url.includes('github.com/kenobix/Claude_practice/')), id);
  }
  await navigate(`${portfolio}project/?lang=en&id=sql-executor`);
  await waitFor('document.documentElement.dataset.ready === "true"');
  const sources = () => js('[...document.querySelectorAll(".detail-section a")].map(item => item.href)');
  const englishSources = await sources();
  await activate('#language');
  assert.equal(await js('document.documentElement.lang'), 'ja');
  assert.equal(await js('new URL(location.href).searchParams.get("id")'), 'sql-executor');
  assert.equal(await js('document.querySelector("h1").textContent'), source.projects['sql-executor'].name.ja);
  assert.deepEqual(await sources(), englishSources);
  await navigate(`${portfolio}project/?id=unknown`);
  await waitFor('document.documentElement.dataset.ready === "true"');
  assert.equal(await js('document.querySelector("h1").textContent'), 'プロジェクトが見つかりません');
  const newPath = new URL(`${portfolio}?lang=en#selected`, base).href;
  await navigate(`${legacy}?lang=en#projects`, `location.href === ${JSON.stringify(newPath)}
    && document.documentElement.dataset.ready === 'true'`);
  assert.equal(await js('document.documentElement.lang'), 'en');
  assert.equal(await js('document.querySelectorAll("[data-case]").length'), 8);
  await checkStructure();
  await capture('portfolio-redirect-en-mobile');
  await cdp('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await navigate(portfolio);
  await waitFor('document.documentElement.dataset.ready === "true"');
  const timelineSources = await js('[...document.querySelectorAll(".timeline-source a")].map(item => item.href)');
  timelineSources.forEach(url => destinations.add(url));
  await screenshotAt('#selected', 'portfolio-selected-desktop');
  await screenshotAt('#history', 'portfolio-history-desktop');
  return { projects: keys.length, publicResources: groups.length, contrast, detailLinks: [...destinations].sort(), legacy: newPath };
}

try {
  await mkdir(output, { recursive: true });
  const { product, userAgent } = await cdp('Browser.getVersion');
  const { targetId } = await cdp('Target.createTarget', { url: 'about:blank' });
  ({ sessionId: session } = await cdp('Target.attachToTarget', { targetId, flatten: true }));
  for (const method of ['Page.enable', 'Runtime.enable', 'Log.enable']) await cdp(method);
  await cdp('Fetch.enable', { patterns: [{ urlPattern: 'http*' }] });
  await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  const screens = [];
  for (const [device, width, height] of inputs.slice(0, stage === 'before' ? 2 : 3)) {
    const mobile = device === 'mobile';
    await cdp('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile });
    await cdp('Emulation.setTouchEmulationEnabled', { enabled: mobile });
    const paths = [['home', ''], ['portfolio', stage === 'before' ? legacy : portfolio]];
    if (stage === 'after') paths.push(['sql', portfolio + 'project/?id=sql-executor']);
    for (const [name, path] of paths) {
      const ready = stage === 'after' ? `document.documentElement.dataset.ready === 'true' && location.href === ${JSON.stringify(new URL(path, base).href)}` : '';
      await navigate(path, ready);
      if (stage === 'before' && name === 'portfolio') await waitFor('document.querySelector("#root")?.childElementCount > 0');
      await capture(`${name}-${device}`);
      if (device === 'desktop' && (name === 'portfolio' || name === 'sql')) {
        await capture(`${name}-full`, true);
      }
      const report = await diagnostics();
      const observed = events.filter(event => event.method === 'Runtime.exceptionThrown'
        || ['error', 'warning'].includes(event.params.type ?? event.params.entry?.level));
      screens.push({ device, name, ...report, events: observed.map(event => event.params) });
      if (stage === 'after') {
        assert.equal(report.viewport, width, `${name} changed the viewport at ${width}px`);
        assert.ok(report.content <= report.client, `${name} overflows at ${width}px`);
        assert.equal(report.placeholderLinks, 0);
        assert.equal(report.headings.filter((heading) => !!heading).length, report.headings.length);
        assert.equal(observed.filter(event => event.method === 'Runtime.exceptionThrown'
          || (event.params.type ?? event.params.entry?.level) === 'error').length, 0, JSON.stringify(observed));
      }
    }
  }
  const checks = stage === 'after' ? await acceptance() : undefined;
  await writeFile(resolve(output, `${stage}-browser.json`), JSON.stringify({ product, userAgent, screens, checks }, null, 2));
} finally {
  if (chrome.exitCode === null && chrome.signalCode === null) {
    const exited = new Promise(resolveExit => chrome.once('exit', resolveExit));
    chrome.kill();
    await exited;
  }
  await rm(profile, { recursive: true, force: true });
}
