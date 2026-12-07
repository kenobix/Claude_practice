import { cases, milestones } from './cases.mjs';
import { categoriesEn, statusesEn, pageCategoriesEn, technologiesEn, labels } from './labels.mjs';

const root = new URL('../../', import.meta.url);
const repository = 'https://github.com/kenobix/Claude_practice';
const profile = 'https://github.com/kenobix';
const view = document.body.dataset.view;
const main = document.getElementById('main');
const filterKeys = ['q', 'category', 'tech'];
const mark = '<svg viewBox="0 0 30 30" width="30" height="30" aria-hidden="true"><path d="M7 5v20m1-9L20 5m-8 7 11 13M22 5h3M23 25h3" fill="none" stroke="currentColor" stroke-width="2.5"/></svg>';
let catalog;
let language;
let t;
let portfolioPath;
let projects;
let products;
let studies;
let resources;
let technologies;

const esc = (value) => String(value).replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);

const href = (url) => esc(url.href ?? url);
const text = (value) => esc(value[language]);
const title = (item) => esc(language === 'en' ? item.title_en : item.title);
const description = (item) => esc(language === 'en' ? item.description_en : item.description);
const label = (key) => esc(t[key]);
const localized = (params) => params.get('lang') === 'en' ? 'en' : 'ja';
const category = (id) => esc(language === 'en' ? categoriesEn[id] ?? catalog.categories[id] : catalog.categories[id]);
const pageCategory = (id) => esc(language === 'en' ? pageCategoriesEn[id] ?? catalog.page_categories[id] : catalog.page_categories[id]);
const status = (id) => esc(language === 'en' ? statusesEn[id] ?? catalog.statuses[id] : catalog.statuses[id]);
const technology = (key) => language === 'en' ? technologiesEn[key] ?? key : key;
const format = (number) => new Intl.NumberFormat(language, { maximumFractionDigits: 6 }).format(number);

function pageURL(path = '', fragment = '') {
  const url = new URL(path, root);
  if (language === 'en') url.searchParams.set('lang', 'en');
  if (fragment) url.hash = fragment;
  return url;
}

function detailURL(id, from = '') {
  const url = pageURL(portfolioPath + 'project/');
  url.searchParams.set('id', id);
  if (from) url.searchParams.set('from', from);
  if (from === 'catalog') copyFilters(new URL(location.href), url);
  return url;
}

function copyFilters(source, target) {
  for (const key of filterKeys) {
    const value = source.searchParams.get(key);
    if (value) target.searchParams.set(key, value);
  }
}

function repoURL(path) {
  if (path.startsWith('https://')) return new URL(path);
  const route = path.split('#')[0].endsWith('/') ? 'tree' : 'blob';
  return new URL(`${repository}/${route}/main/${path}`);
}

function link(url, content, className = '') {
  return `<a href="${href(url)}"${className ? ` class="${className}"` : ''}>${content}</a>`;
}

function sourceLink(path, key) {
  return link(repoURL(path), label(key));
}

function renderChrome() {
  const home = pageURL();
  const portfolio = pageURL(portfolioPath);
  const alternate = languageLink(location.href);
  const switchText = language === 'en' ? '日本語' : 'English';
  const switchLang = language === 'en' ? 'ja' : 'en';

  document.querySelector('.skip').textContent = t.skip;
  document.querySelector('.site-header').innerHTML = `<div class="page-width header-inner">
    <a class="brand" href="${href(home)}">${mark}<span>kenobix</span></a>
    <nav class="site-nav" aria-label="${label('navigation')}">
      ${link(pageURL('', 'catalog'), label('home'))}
      ${link(pageURL('', 'demos'), label('demos'))}
      <a href="${href(portfolio)}"${view === 'portfolio' ? ' aria-current="page"' : ''}>${label('portfolio')}</a>
    </nav>
    <div class="site-actions">${link(profile, label('github'), 'profile-link')}
      <a id="language" href="${href(alternate)}" lang="${switchLang}" hreflang="${switchLang}">${switchText}</a>
    </div>
  </div>`;
  document.querySelector('.site-footer').innerHTML = `<div class="page-width footer-inner">
    <a class="brand" href="${href(home)}">${mark}<span>kenobix</span></a>
    <div class="footer-links">
      ${link(profile, label('github'))}
      ${link(repository, label('repository'))}
      ${link(new URL('docs/engineering/glossary.html', root), label('glossary'))}
      ${sourceLink('docs/project-catalog.md', 'methods')}
    </div>
  </div>`;
}

function updateMetadata(pageTitle, summary) {
  const fullTitle = `${pageTitle} | kenobix`;
  document.title = fullTitle;
  document.querySelector('meta[name="description"]').content = summary;
  document.querySelector('meta[property="og:title"]').content = fullTitle;
  document.querySelector('meta[property="og:description"]').content = summary;
  const canonical = new URL(location.href);
  canonical.search = '';
  canonical.hash = '';
  if (view === 'detail' && currentProject()) canonical.searchParams.set('id', currentProject());
  document.querySelector('link[rel="canonical"]').href = canonical;
  document.querySelector('meta[property="og:url"]').content = canonical.href;
}

function measure(data, dark = false) {
  const max = Math.max(...data.rows.map((item) => item.value));
  return `<figure class="measurement${dark ? ' measurement-dark' : ''}">
    <figcaption>
      <span class="figure-title">${text(data.title)}</span>
      <span class="figure-context">${text(data.context)}</span>
    </figcaption>
    <ul class="measurements" role="list">
      ${data.rows.map((item) => `<li>
        <span>${text(item.label)}</span><strong>${format(item.value)} <small>${esc(data.unit)}</small></strong>
        <span class="bar-track" aria-hidden="true"><span style="--value:${item.value / max * 100}%"></span></span>
      </li>`).join('')}
    </ul>
    <div class="figure-source">${sourceLink(data.source, 'figures')}</div>
  </figure>`;
}

function flow(study) {
  return `<ol class="flow" role="list">
    ${study.steps.map((item) => `<li><strong>${text(item.title)}</strong><span>${text(item.detail)}</span></li>`).join('')}
  </ol>`;
}

function stats() {
  const counts = new Set(products.map(([, project]) => project.category)).size;
  return `<section class="summary-strip" aria-label="${label('stats')}">
    <div class="page-width summary-grid">
      <dl>
        <div><dd>${products.length}</dd><dt>${label('products')}</dt></div>
        <div><dd>${counts}</dd><dt>${label('domains')}</dt></div>
        <div><dd>${resources.length}</dd><dt>${label('publicResources')}</dt></div>
      </dl>
      <p>${link('#catalog-basis', label('catalogSource'))}</p>
    </div>
  </section>`;
}

function projectRow(id, project) {
  const from = project.category === 'learning' ? 'studies' : 'catalog';
  return `<li data-project="${esc(id)}">
    <a class="project-link" href="${href(detailURL(id, from))}">${text(project.name)}</a>
    <p>${text(project.summary)}</p>
    <div class="row-meta"><span>${status(project.status)}</span><span>${project.technologies.map((key) => esc(technology(key))).join(' / ')}</span></div>
  </li>`;
}

function option(value, content) {
  return `<option value="${esc(value)}">${content}</option>`;
}

function renderCatalog() {
  const domains = Object.keys(catalog.categories).filter((key) => key !== 'learning');
  const domainOptions = domains.filter((key) => products.some(([, item]) => item.category === key));
  return `<section id="catalog" class="page-width section">
    <div class="section-heading"><h2>${label('catalog')}</h2>
      <p>${label('catalogIntro')} ${link('#studies', label('studies'))}</p>
    </div>
    <div class="catalog-grid">
      <aside class="catalog-domains" aria-label="${label('domain')}">
        <h3>${label('domain')}</h3>
        <ul>
          <li><button type="button" data-category="" aria-pressed="true">${label('all')} <span>${products.length}</span></button></li>
          ${domainOptions.map((id) => `<li><button type="button" data-category="${esc(id)}" aria-pressed="false">${category(id)} <span>${products.filter(([, item]) => item.category === id).length}</span></button></li>`).join('')}
        </ul>
      </aside>
      <div class="catalog-results">
        <form id="filters" class="filters" role="search" aria-label="${label('filters')}">
          <label class="filter-search">${label('search')}<input type="search" name="q" placeholder="${label('searchHint')}" maxlength="120"></label>
          <label class="filter-domain">${label('domain')}<select name="category">
            ${option('', label('all'))}${domainOptions.map((key) => option(key, category(key))).join('')}
          </select></label>
          <label>${label('technology')}<select name="tech">
            ${option('', label('all'))}${technologies.map((key) => option(key, esc(technology(key)))).join('')}
          </select></label>
          <button type="reset">${label('reset')}</button>
        </form>
        <p class="results-count" id="results-count" role="status"></p>
        <div id="project-results"></div>
      </div>
    </div>
  </section>`;
}

function pageLinks(item) {
  const links = item.links ?? [];
  return `<li>
    ${link(new URL(item.path, root), title(item), 'project-link')}
    <p>${description(item)}</p>
    ${links.length ? `<ul class="related-links">${links.map((subpage) => `<li>${link(new URL(subpage.path, root), title(subpage))}</li>`).join('')}</ul>` : ''}
  </li>`;
}

function resourceSection() {
  return `<section id="demos" class="section resources"><div class="page-width">
    <div class="section-heading"><h2>${label('demos')}</h2><p>${label('pagesIntro')}</p></div>
    <div class="resource-list">
      ${Object.keys(catalog.page_categories).filter((id) => id !== 'entry').map((id) => {
        const pages = resources.filter((item) => item.category === id);
        return `<details id="resources-${esc(id)}"${id === 'demo' ? ' open' : ''}>
          <summary><span>${pageCategory(id)}</span><span class="group-count">${pages.length}</span></summary>
          <ul class="resource-items">${pages.map(pageLinks).join('')}</ul>
        </details>`;
      }).join('')}
    </div>
  </div></section>`;
}

function studySection() {
  const version = catalog.reviewed_main_sha;
  const date = esc(catalog.reviewed_main_date);
  const holds = studies.filter(([, item]) => item.status === 'on-hold').length;
  return `<section id="studies" class="section page-width">
    <div class="section-heading"><h2>${label('studies')}</h2><p>${label('studyIntro')}</p></div>
    <ul class="study-grid">${studies.map(([id, project]) => projectRow(id, project)).join('')}</ul>
    <p>${sourceLink('README.md#過去の開発学習ログ', 'archive')}</p>
    <div id="catalog-basis" class="catalog-note"><p>${esc(t.statsBasis(studies.length, holds))}</p>
      <p>${label('basedOn')} <time datetime="${date}">${date}</time>
      ${link(`${repository}/commit/${version}`, `<code>${esc(version.slice(0, 7))}</code>`)}
      <span>${sourceLink('docs/project-catalog.json', 'fallback')}</span></p>
    </div>
  </section>`;
}

function renderHome() {
  updateMetadata(t.homeTitle, t.homeIntro);
  return `<div class="page-width hero home-hero">
    <div class="hero-copy">
      <h1>${label('homeTitle')}</h1>
      <p>${label('homeIntro')}</p>
      <div class="hero-links">
        ${link('#catalog', label('seeCatalog'), 'button primary')}
        ${link(pageURL(portfolioPath), label('seePortfolio'), 'button secondary')}
      </div>
    </div>
    ${measure(cases.minilm.measurement, true)}
  </div>
  ${stats()}
  ${renderCatalog()}
  ${resourceSection()}
  ${studySection()}`;
}

function renderPortfolio() {
  updateMetadata(t.portfolioTitle, t.portfolioIntro);
  const lead = projects['kv-engine'];
  return `<div class="page-width hero portfolio-hero">
    <div class="hero-copy">
      <h1>${label('portfolioTitle')}</h1>
      <p>${label('portfolioIntro')}</p>
      <div class="hero-links">
        ${link('#selected', label('featured'), 'button primary')}
        ${link('#history', label('history'), 'button secondary')}
      </div>
    </div>
    <section class="lead-flow" aria-labelledby="lead-title">
      <h2 id="lead-title">${text(lead.name)}</h2>
      <p>${label('portfolioLead')}</p>
      ${flow(cases['kv-engine'])}
      ${link(detailURL('kv-engine'), label('seeCase'))}
    </section>
  </div>
  <section id="selected" class="section featured">
    <div class="page-width">
      <div class="section-heading"><h2>${label('featured')}</h2><p>${label('featuredIntro')}</p></div>
      <ul class="case-grid">
        ${Object.entries(cases).map(([id, study]) => {
          const project = projects[id];
          return `<li data-case="${esc(id)}">
            <span class="domain-label">${category(project.category)}</span>
            <h3>${link(detailURL(id), text(project.name))}</h3>
            <p>${text(study.note)}</p>
          </li>`;
        }).join('')}
      </ul>
      <p>${link(pageURL('', 'catalog'), label('seeAll'), 'button secondary')}</p>
    </div>
  </section>
  <section id="history" class="section page-width">
    <div class="section-heading"><h2>${label('development')}</h2><p>${label('timelineIntro')}</p></div>
    <ol class="timeline">
      ${milestones.map((milestone) => `<li>
        <time datetime="${milestone.date}">${milestone.date}</time>
        <div><p>${text(milestone.note)}</p><ul class="related-links">${milestone.projects.map((id) =>
          `<li>${link(detailURL(id), text(projects[id].name))}</li>`).join('')}</ul>
        <div class="timeline-source">${sourceLink(milestone.source, 'record')}</div></div>
      </li>`).join('')}
    </ol>
  </section>`;
}

function currentProject() {
  const id = new URL(location.href).searchParams.get('id');
  return Object.hasOwn(projects, id) ? id : '';
}

function detailBack(project, study) {
  const current = new URL(location.href);
  const from = current.searchParams.get('from');
  if (from === 'studies' || project?.category === 'learning') {
    return link(pageURL('', 'studies'), label('backStudies'));
  }
  if (from === 'catalog' || !study) {
    const target = pageURL('', 'catalog');
    copyFilters(current, target);
    return link(target, label('backCatalog'));
  }
  return link(pageURL(portfolioPath, 'selected'), label('backPortfolio'));
}

function renderDetail() {
  const id = currentProject();
  const project = projects[id];
  const study = cases[id];
  const back = detailBack(project, study);
  if (!project) {
    updateMetadata(t.missing, t.catalogIntro);
    return `<div class="page-width section"><h1>${label('missing')}</h1><p>${back}</p></div>`;
  }

  const sources = [
    [project.implementation, 'source'], [project.documentation, 'documentation'],
    [project.evidence, 'evidence'], [study?.designSource, 'designNotes'],
  ].filter(([path], index, all) => path && all.findIndex(([other]) => other === path) === index);
  const projectResources = resources.filter((item) => item.project === id);
  updateMetadata(project.name[language], project.summary[language]);
  return `<article class="page-width detail">
    <div class="detail-hero">
      <div class="back-link">${back}</div>
      <div class="detail-heading">
        <div><h1>${text(project.name)}</h1><p>${text(project.summary)}</p></div>
        <dl class="detail-meta">
          <div><dt>${label('domain')}</dt><dd>${category(project.category)}</dd></div>
          <div><dt>${label('technology')}</dt><dd>${project.technologies.map((key) => esc(technology(key))).join(' / ')}</dd></div>
        </dl>
      </div>
    </div>
    ${study ? `<section class="detail-section"><h2>${label('design')}</h2>
      ${flow(study)}<p>${text(study.design)}</p></section>` : ''}
    ${project.validation ? `<section class="detail-section"><h2>${label('scope')}</h2>
      <p>${esc(language === 'en' ? project.validation_en : project.validation)}</p>
      ${study ? `<p>${text(study.scope)}</p>` : ''}
    </section>` : ''}
    ${study?.measurement ? `<section class="detail-section"><h2>${label('performance')}</h2>
      ${measure(study.measurement)}</section>` : ''}
    <section class="detail-section"><h2>${label('reading')}</h2>
      <ul class="source-links">${sources.map(([path, key]) => `<li>${sourceLink(path, key)}</li>`).join('')}</ul>
      ${projectResources.length ? `<ul class="resource-items">${projectResources.map(pageLinks).join('')}</ul>` : ''}
    </section>
  </article>`;
}

function filterProjects(params) {
  const form = document.getElementById('filters');
  if (!form) return;
  const selectDomain = form.elements.category;
  const selectTechnology = form.elements.tech;
  const input = form.elements.q;
  for (const select of [selectDomain, selectTechnology]) {
    const value = params.get(select.name);
    select.value = [...select.options].some((option) => option.value === value) ? value : '';
  }
  const selectedDomain = selectDomain.value;
  const selectedTechnology = selectTechnology.value;
  const q = (params.get('q') ?? '').slice(0, 120);
  if (input.value !== q) input.value = q;
  const normalize = (value) => value.normalize('NFKC').toLowerCase();
  const tokens = normalize(q).trim().split(/\s+/).filter(Boolean);

  const found = products.filter(([id, project]) => {
    if (selectedDomain && project.category !== selectedDomain) return false;
    if (selectedTechnology && !project.technologies.includes(selectedTechnology)) return false;
    const searchable = normalize([
      id, ...Object.values(project.name), ...Object.values(project.summary),
      catalog.categories[project.category], categoriesEn[project.category],
      ...project.technologies, ...project.technologies.map((key) => technologiesEn[key] ?? key),
    ].join(' '));
    return tokens.every((token) => searchable.includes(token));
  });
  document.querySelectorAll('[data-category]').forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.category === selectedDomain));
  });

  const count = document.getElementById('results-count');
  const resultText = t.results(found.length, products.length);
  if (count.textContent !== resultText) count.textContent = resultText;
  const list = document.getElementById('project-results');
  list.innerHTML = found.length ? Object.keys(catalog.categories).map((id) => {
    const group = found.filter(([, project]) => project.category === id);
    return group.length ? `<section class="project-group">
      <h3>${category(id)}</h3><ul class="project-list">${group.map(([key, project]) => projectRow(key, project)).join('')}</ul>
    </section>` : '';
  }).join('') : `<p class="empty">${label('none')}</p>`;
}

function setFilters(values, method = 'replaceState') {
  const url = new URL(location.href);
  for (const [name, value] of Object.entries(values)) {
    if (value) url.searchParams.set(name, value);
    else url.searchParams.delete(name);
  }
  if (location.href !== url.href) history[method](null, '', url);
  filterProjects(url.searchParams);
  document.getElementById('language').href = languageLink(url).href;
}

function languageLink(url) {
  const target = new URL(url);
  if (language === 'en') target.searchParams.delete('lang');
  else target.searchParams.set('lang', 'en');
  return target;
}

function bindCatalog() {
  const form = document.getElementById('filters');
  if (!form) return;
  form.addEventListener('submit', (event) => event.preventDefault());
  form.addEventListener('input', (event) => {
    if (event.target.name === 'q' && !event.isComposing) setFilters({ q: event.target.value });
  });
  form.elements.q.addEventListener('compositionend', () => setFilters({ q: form.elements.q.value }));
  form.addEventListener('change', (event) => {
    if (event.target instanceof HTMLSelectElement) setFilters({ [event.target.name]: event.target.value }, 'pushState');
  });
  form.addEventListener('reset', (event) => {
    event.preventDefault();
    setFilters({ q: '', category: '', tech: '' }, 'pushState');
  });
  document.querySelector('.catalog-domains').addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (button) setFilters({ category: button.dataset.category }, 'pushState');
  });
  filterProjects(new URL(location.href).searchParams);
}

function render() {
  language = localized(new URL(location.href).searchParams);
  t = labels[language];
  document.documentElement.lang = language;
  const wasOpen = [...main.querySelectorAll('details')].map((item) => [item.id, item.open]);
  renderChrome();
  main.innerHTML = { home: renderHome, portfolio: renderPortfolio, detail: renderDetail }[view]();
  wasOpen.forEach(([id, open]) => { document.getElementById(id).open = open; });
  document.getElementById('language').addEventListener('click', (event) => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    history.pushState(null, '', languageLink(location.href));
    render();
    document.getElementById('language').focus({ preventScroll: true });
  });
  bindCatalog();
  document.documentElement.dataset.ready = 'true';
}

function restoreHash() {
  const hash = location.hash.substring(1);
  if (hash) requestAnimationFrame(() => document.getElementById(hash)?.scrollIntoView());
}

try {
  const response = await fetch(new URL('docs/project-catalog.json', root));
  if (!response.ok) throw Error(`Catalog HTTP ${response.status}`);
  catalog = await response.json();
  ({ projects } = catalog);
  portfolioPath = catalog.pages.portfolio.path;
  const entries = Object.entries(projects);
  products = entries.filter(([, project]) => project.category !== 'learning');
  studies = entries.filter(([, project]) => project.category === 'learning');
  resources = Object.values(catalog.pages).filter((item) => item.category !== 'entry');
  technologies = [...new Set(products.flatMap(([, project]) => project.technologies))].sort(Intl.Collator().compare);
  render();
  restoreHash();
  window.addEventListener('popstate', () => {
    const url = new URL(location.href);
    if (localized(url.searchParams) !== language) render();
    else filterProjects(url.searchParams);
    document.getElementById('language').href = languageLink(url).href;
  });
  window.addEventListener('hashchange', () => {
    document.getElementById('language').href = languageLink(location.href).href;
  });
} catch (error) {
  console.error(error);
  language = localized(new URL(location.href).searchParams);
  t = labels[language];
  const notice = document.querySelector('[data-loading]');
  if (notice) notice.textContent = t.unavailable;
}
