'use strict';

// Only link to files within this publication's docs/ tree.
function documentLink(href, markdown) {
  if (!href?.startsWith('docs/') || /[?#\\]/.test(href)) return null;
  let parts;
  try {
    parts = href.slice(5).split('/').map(decodeURIComponent);
  } catch {
    return null;
  }
  if (parts.some(part => !part || part === '.' || part === '..' || /[\/\\\x00-\x1f]/.test(part))) return null;
  const path = parts.join('/');
  if (!/\.html?$/i.test(path)) return null;
  return {href, path: markdown ? path.replace(/\.html$/i, '') : path};
}

function parsePage(text) {
  // Keep the fetched page inert: never mount prototype markup in the catalog.
  const template = document.createElement('template');
  template.innerHTML = text;
  const root = template.content;
  const title = root.querySelector('title')?.textContent.trim() || '未命名';
  const legacy = title.endsWith(' · 文档目录') &&
    /^文档目录 · \d+ 篇$/.test(root.querySelector('main > header')?.textContent.trim());
  const docs = legacy || root.querySelector('meta[name="publication-kind"][content="docs"]');
  if (!docs) return {kind:'prototypes', title, files:[]};
  const files = [];
  for (const a of root.querySelectorAll('main > section li > a[href]')) {
    const link = documentLink(a.getAttribute('href'), a.querySelector('small')?.textContent === 'Markdown');
    if (link) files.push(link);
  }
  return {kind:'docs', title:title.replace(/ · 文档目录$/, ''), files};
}

async function readCatalog(fetcher, parse = parsePage) {
  const response = await fetcher('catalog/', {cache:'no-store', signal:AbortSignal.timeout(15000)});
  if (!response.ok) throw new Error('目录接口读取失败（' + response.status + '）');
  const listing = await response.json();
  if (!Array.isArray(listing)) throw new Error('目录接口返回格式不正确');
  const candidates = listing.filter(item => item.type === 'directory' && /^[a-f0-9]{32}$/.test(item.name));
  const entries = [];
  let failures = 0, next = 0;
  async function worker() {
    while (next < candidates.length) {
      const item = candidates[next++];
      try {
        const url = item.name + '/index.html';
        let page = await fetcher(url, {
          cache:'no-store', headers:{Range:'bytes=0-65535'}, signal:AbortSignal.timeout(15000)
        });
        if (page.status === 404) continue;
        if (!page.ok) throw new Error('首页读取失败');
        let info = parse(await page.text());
        // The title fits in the first range, but a document list might not.
        const range = page.headers.get('Content-Range')?.match(/^bytes 0-(\d+)\/(\d+)$/);
        if (info.kind === 'docs' && page.status === 206 && (!range || Number(range[1]) + 1 < Number(range[2]))) {
          page = await fetcher(url, {cache:'no-store', signal:AbortSignal.timeout(15000)});
          if (page.status === 404) continue;
          if (page.status !== 200) throw new Error('文档目录读取不完整');
          info = parse(await page.text());
        }
        entries.push({...info, id:item.name, updated:page.headers.get('Last-Modified') || item.mtime});
      } catch (_) { failures++; }
    }
  }
  await Promise.all(Array.from({length:Math.min(4, candidates.length)}, worker));
  entries.sort((a, b) => (Date.parse(b.updated) || 0) - (Date.parse(a.updated) || 0) || a.id.localeCompare(b.id));
  return {entries, failures};
}

function searchCatalog(entries, query) {
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const groups = {docs:[], prototypes:[]};
  for (const item of entries) {
    const label = (item.title + ' ' + item.id).toLowerCase();
    const remaining = words.filter(word => !label.includes(word));
    const matches = words.length ? item.files.filter(file => {
      const path = file.path.toLowerCase();
      return (remaining.length ? remaining : words).every(word => path.includes(word));
    }) : [];
    if (!remaining.length || matches.length) groups[item.kind].push({...item, matches});
  }
  return groups;
}

if (typeof module !== 'undefined') module.exports = {readCatalog, searchCatalog, documentLink};
if (typeof document !== 'undefined') {
  const refresh = document.getElementById('refresh');
  const status = document.getElementById('status');
  const results = document.getElementById('entries');
  const search = document.getElementById('query');
  const clear = document.getElementById('clear');
  const filters = document.querySelectorAll('[data-filter]');
  const labels = {docs:'开发文档', prototypes:'产品原型'};
  const dates = new Intl.DateTimeFormat('zh-CN', {timeZone:'Asia/Shanghai', hour12:false,
    year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit'});
  let data = null;

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function card(item) {
    const article = element('article');
    const meta = element('div', '', 'meta');
    const kind = item.kind === 'docs' ? '文档目录 · ' + item.files.length + ' 篇' : '产品原型';
    const id = element('code', item.id.slice(0, 8));
    id.title = item.id;
    meta.append(element('span', kind, 'kind'), id);
    const link = element('a', item.title, 'title');
    link.href = item.id + '/';
    const arrow = element('span', '→');
    arrow.setAttribute('aria-hidden', 'true');
    link.append(arrow);
    article.append(meta, link);
    if (item.matches.length) {
      const list = element('ul', '', 'files');
      for (const file of item.matches) {
        const row = element('li');
        const direct = element('a', file.path);
        direct.href = item.id + '/' + file.href;
        row.append(direct);
        list.append(row);
      }
      article.append(list);
    }
    const stamp = Date.parse(item.updated);
    article.append(element('time', '更新于 ' + (Number.isFinite(stamp) ? dates.format(stamp) : '未知')));
    return article;
  }

  function render() {
    const scope = Object.hasOwn(labels, location.hash.slice(1)) ? location.hash.slice(1) : 'all';
    clear.hidden = !search.value;
    for (const button of filters) button.setAttribute('aria-pressed', button.dataset.filter === scope);
    if (!data) return;
    const groups = searchCatalog(data.entries, search.value);
    const total = groups.docs.length + groups.prototypes.length;
    for (const button of filters) {
      const key = button.dataset.filter;
      button.querySelector('span').textContent = key === 'all' ? total : groups[key].length;
    }
    results.replaceChildren();
    const count = scope === 'all' ? total : groups[scope].length;
    status.classList.toggle('warning', Boolean(data.failures));
    status.textContent = '显示 ' + count + ' 项' +
      (data.failures ? '，另有 ' + data.failures + ' 项读取失败，请刷新重试。' : '');
    for (const [key, entries] of Object.entries(groups)) {
      if (!entries.length || (scope !== 'all' && scope !== key)) continue;
      const section = element('section');
      section.dataset.kind = key;
      const grid = element('div', '', 'grid');
      for (const item of entries) grid.append(card(item));
      section.append(element('h2', labels[key]), grid);
      results.append(section);
    }
    if (!count) {
      const empty = element('div', '', 'empty');
      const message = search.value.trim() ? '没有匹配的资源' :
        scope === 'all' ? '暂无已发布的资源' : '暂无已发布的' + labels[scope];
      empty.append(element('strong', data.failures ? '部分资源读取失败' : message));
      if (data.failures) empty.append('请刷新列表重试。');
      else if (search.value.trim()) empty.append('请尝试其他关键词或切换分类。');
      else if (scope === 'docs') empty.append('使用 Docs 模式发布文档文件夹后，目录会显示在这里。');
      results.append(empty);
    }
  }

  function select(scope) {
    history.replaceState(null, '', location.pathname + location.search + (scope === 'all' ? '' : '#' + scope));
    render();
  }

  async function load() {
    refresh.disabled = true;
    status.textContent = '正在加载…';
    try {
      data = await readCatalog(window.fetch.bind(window));
      render();
    } catch (error) {
      data = null;
      results.replaceChildren();
      for (const button of filters) button.querySelector('span').textContent = '–';
      status.classList.add('warning');
      status.textContent = '加载失败：' + error.message + '。请刷新重试。';
    } finally { refresh.disabled = false; }
  }

  for (const button of filters) button.addEventListener('click', () => select(button.dataset.filter));
  window.addEventListener('hashchange', render);
  search.addEventListener('input', () => select('all'));
  clear.addEventListener('click', () => { search.value = ''; select('all'); search.focus(); });
  refresh.addEventListener('click', load);
  render();
  load();
}
