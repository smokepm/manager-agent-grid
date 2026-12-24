/* spawn's page: plain JavaScript, no libraries. Everything that comes from folders, files, or
   Claude is added as text, never as HTML. */
'use strict';
{
const $ = id => document.getElementById(id);
const main = $('main');

/* h('p.note', {onclick}, 'text', node, ...) builds an element */
function h(tag, props, ...kids) {
  const [name, ...cls] = tag.split('.');
  const el = document.createElement(name || 'div');
  if (cls.length) el.className = cls.join(' ');
  if (props && (typeof props !== 'object' || props instanceof Node || Array.isArray(props))) { kids.unshift(props); props = null; }
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k in el && k !== 'list' && !k.startsWith('aria')) el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(9).filter(x => x != null && x !== false));
  return el;
}

const fill = (el, ...kids) => el.replaceChildren(...kids.flat(9).filter(x => x != null && x !== false && x !== ''));

/* ---- Talking to spawn ---- */
async function get(path) {
  const r = await fetch('/api/' + path);
  if (r.status === 401) { location.reload(); throw new Error('signed out'); }
  const d = await r.json();
  if (!r.ok) throw Object.assign(new Error(d.error), { told: true });
  return d;
}
async function post(path, body) {
  let r;
  try {
    r = await fetch('/api/' + path, { method: 'POST', headers: { 'X-Spawn': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  } catch { throw new Error("Can't reach spawn. Is it still running?"); }
  const d = await r.json();
  if (!r.ok) throw new Error(d.error);
  return d;
}
/* Run an action from a button: it's off meanwhile, and problems show as a message */
async function doing(button, work) {
  const all = button ? [button].flat() : [];
  all.forEach(b => { b.disabled = true; });
  try {
    const d = await work();
    if (d?.said) toast(d.said);
    soon();
    return d || true;
  } catch (e) { toast(e.message, true); soon(); return null; }
  finally { all.forEach(b => { b.disabled = false; }); }
}
function toast(text, bad) {
  const t = h(bad ? 'div.toast.bad' : 'div.toast', text);
  $('toasts').append(t);
  setTimeout(() => t.remove(), bad ? 7000 : 3200);
}
function confirmed(title, text, yes) {
  const d = $('dialog');
  return new Promise(done => {
    const end = v => { d.close(); done(v); };
    fill(d, h('h2', title), h('p', text), h('div.row', h('button.btn', { onclick: () => end(false) }, 'Cancel'), h('button.btn.main', { onclick: () => end(true) }, yes)));
    d.oncancel = () => done(false);
    d.showModal();
  });
}

/* Close agents, after asking. If one has gone back to work since the question was asked, it's left open */
const busy = a => a.group === 'work' || a.group === 'test';
const finished = () => agents.filter(a => a.group === 'done' && !a.tasks);
async function closing(list, button) {
  const one = list.length === 1, told = new Set(list.filter(busy).map(a => a.id));
  const warn = !one ? list.map(a => a.name).join(', ') + '. ' : told.size ? 'Claude is still working and will stop. ' : list[0].group === 'you' ? 'It is waiting for your answer. ' : list[0].tasks ? 'It still has tasks on its list. ' : '';
  if (!await confirmed(one ? `Close ${list[0].name}?` : `Close ${list.length} agents?`,
    warn + `The files and the conversation${one ? '' : 's'} are saved. You can start ${one ? 'it' : 'them'} again later.`, one ? 'Close it' : 'Close them')) return false;
  return doing(button, async () => {
    const now = (await get('state')).agents, kept = [];
    let shut = 0;
    for (const a of list) {
      const b = now.find(x => x.id === a.id && x.dir === a.dir);
      if (!b) continue;
      if (busy(b) && !told.has(a.id)) { kept.push(a.name); continue; }
      try { await post('act', { id: a.id, what: 'close', idle: !told.has(a.id) }); shut++; } catch (e) { if (one || !/back to work/.test(e.message)) throw e; kept.push(a.name); }
    }
    if (kept.length) throw new Error(`Left open because ${kept.length === 1 ? 'it' : 'they'} went back to work: ${kept.join(', ')}.`);
    return { said: shut > 1 ? `Closed ${shut} agents. The conversations are saved.` : 'Closed. The conversation is saved.' };
  });
}

/* ---- Small pieces ---- */
const initials = name => {
  const w = name.replace(/[^\p{L}\p{N}]+/gu, ' ').trim().split(' ').filter(Boolean);
  return ((w[0]?.[0] || '?') + (w.length > 1 ? w[1][0] : w[0]?.[1] || '')).toUpperCase();
};
const sig = g => h('span.sig.' + g, { 'aria-hidden': 'true' }, g === 'work' || g === 'test' ? [h('i'), h('i'), h('i')] : null);
// The green tick is only for work something checked
const mark = a => a.group === 'done' && !a.checked ? 'said' : a.group;
const tile = a => h('span.tile' + (a.group === 'you' ? '.you' : ''), { 'aria-hidden': 'true' }, initials(a.name));
const link = a => '#/a/' + a.id.slice(1);
const plain = s => s.replace(/```[\s\S]*?```/g, ' ').replace(/^\s*(#{1,6}|>|[-*+])\s+/gm, '').replace(/\*\*|`/g, '').replace(/\s+/g, ' ').trim();
const many = (n, one, more) => n + ' ' + (n === 1 ? one : more || one + 's');
const breaking = path => path.split(/(?<=[\\/])/).flatMap(x => [x, h('wbr')]);
const clock = iso => { const d = new Date(iso); return isNaN(d) ? '' : d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); };
const lasting = iso => {
  const m = Math.floor((Date.now() - new Date(iso)) / 60000);
  return isNaN(m) || m < 1 ? '' : m < 60 ? ` for ${m} min` : ` for ${Math.floor(m / 60)} hr ${m % 60} min`;
};
const taskBar = t => t && h('div.steps', { title: many(t.total, 'task') },
  Array.from({ length: Math.min(t.total, 12) }, (_, i) => h('i' + (i < t.done ? '.on' : ''))), h('span', `${t.done} of ${t.total} tasks` + (t.paused ? ', paused' : '')));

/* Keep a list of nodes in step with data, replacing only what changed, so typing and
   scrolling in the rest aren't disturbed */
function keep(box, rows) {
  const old = box._kept || new Map(), now = new Map();
  let changed = old.size !== rows.length;
  rows.forEach((r, i) => {
    const was = old.get(r.key);
    if (was && was.sig === r.sig) { now.set(r.key, was); if (was.i !== i) changed = true; was.i = i; return; }
    const node = r.make(was?.node);
    if (was) was.node.replaceWith(node); else changed = true;
    now.set(r.key, { sig: r.sig, node, i });
  });
  for (const [k, v] of old) if (!now.has(k)) { v.node.remove(); changed = true; }
  if (changed) {
    let at = box.firstChild;
    for (const r of rows) {
      const n = now.get(r.key).node;
      if (n === at) at = at.nextSibling; else box.insertBefore(n, at);
    }
  }
  box._kept = now;
}

/* ---- Markdown, as nodes ---- */
function inline(text) {
  const out = [], re = /(`+)([\s\S]+?)\1|\*\*([\s\S]+?)\*\*|(?<![\w*])\*(?!\s)([^*\n]+?)\*(?!\w)|(?<!\w)_(?!\s)([^_\n]+?)_(?!\w)|~~(.+?)~~|\[([^\]\n]+)\]\(([^)\s]+)\)|(https?:\/\/[^\s<>)"'`]+[^\s<>)"'`.,;:!?])/g;
  let at = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > at) out.push(text.slice(at, m.index));
    if (m[2] != null) out.push(h('code', m[2]));
    else if (m[3] != null) out.push(h('strong', inline(m[3])));
    else if (m[4] != null || m[5] != null) out.push(h('em', inline(m[4] ?? m[5])));
    else if (m[6] != null) out.push(h('s', m[6]));
    else if (m[7] != null) out.push(/^https?:\/\//.test(m[8]) ? h('a', { href: m[8], target: '_blank', rel: 'noopener noreferrer' }, m[7]) : h('span', { title: m[8] }, m[7]));
    else out.push(h('a', { href: m[9], target: '_blank', rel: 'noopener noreferrer' }, m[9]));
    at = re.lastIndex;
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}
function markdown(src) {
  const root = h('div.md'), lines = src.replace(/\r/g, '').split('\n');
  const item = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/, cells = r => r.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, '|'));
  let i = 0;
  const list = indent => {
    const first = lines[i].match(item), ol = /\d/.test(first[2]);
    const box = h(ol ? 'ol' : 'ul', ol ? { start: parseInt(first[2], 10) } : null);
    let li = null;
    while (i < lines.length) {
      const m = lines[i].match(item);
      if (m && m[1].length > indent + 1 && li) { li.append(list(m[1].length)); continue; }
      if (m && m[1].length >= indent - 1 && /\d/.test(m[2]) === ol) {
        const box2 = m[3].match(/^\[([ xX])\]\s+(.*)$/);
        li = h('li', box2 ? [(box2[1] === ' ' ? '☐ ' : '☑ '), ...inline(box2[2])] : inline(m[3])); box.append(li); i++; continue;
      }
      if (!m && lines[i].trim() && /^\s{2,}/.test(lines[i]) && li) { li.append(' ', ...inline(lines[i].trim())); i++; continue; }
      if (!lines[i].trim() && lines[i + 1] && item.test(lines[i + 1]) && lines[i + 1].match(item)[1].length >= indent) { i++; continue; }
      break;
    }
    return box;
  };
  while (i < lines.length) {
    const l = lines[i];
    let m;
    if (!l.trim()) { i++; continue; }
    if ((m = l.match(/^\s*(```+|~~~+)/))) {
      const body = [];
      for (i++; i < lines.length && !lines[i].trim().startsWith(m[1]); i++) body.push(lines[i]);
      i++; root.append(h('pre', h('code', body.join('\n')))); continue;
    }
    if ((m = l.match(/^(#{1,6})\s+(.*)$/))) { root.append(h('h' + Math.min(m[1].length, 4), inline(m[2]))); i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { root.append(h('hr')); i++; continue; }
    if (l.includes('|') && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[i + 1] || '') && lines[i + 1].includes('-')) {
      const head = cells(l), rows = [];
      for (i += 2; i < lines.length && lines[i].includes('|'); i++) rows.push(cells(lines[i]));
      root.append(h('div.wide', h('table', h('thead', h('tr', head.map(c => h('th', inline(c))))), h('tbody', rows.map(r => h('tr', r.map(c => h('td', inline(c)))))))));
      continue;
    }
    if (/^\s*>/.test(l)) {
      const body = [];
      for (; i < lines.length && /^\s*>/.test(lines[i]); i++) body.push(lines[i].replace(/^\s*>\s?/, ''));
      const q = h('blockquote'); q.append(...markdown(body.join('\n')).childNodes); root.append(q); continue;
    }
    if (item.test(l)) { root.append(list(l.match(item)[1].length)); continue; }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^\s*(```|~~~|#{1,6}\s|>)/.test(lines[i]) && (!item.test(lines[i]) || !para.length)) para.push(lines[i++].trim());
    root.append(h('p', para.flatMap((p, n) => [n ? h('br') : null, ...inline(p)])));
  }
  return root;
}

/* ---- The raw screen: terminal colors as nodes ---- */
const BASE16 = ['#3b3d42', '#ff8a80', '#8fd6a0', '#ffc56b', '#8fabff', '#d3a6ff', '#7fd4e0', '#e6e4df', '#7e8188', '#ffa79f', '#aee6bb', '#ffd998', '#b3c6ff', '#e2c5ff', '#a5e6ef', '#ffffff'];
const color = n => {
  if (n < 16) return BASE16[n];
  if (n > 231) { const v = 8 + (n - 232) * 10; return `rgb(${v},${v},${v})`; }
  n -= 16; const c = v => (v ? 55 + v * 40 : 0);
  return `rgb(${c(Math.floor(n / 36))},${c(Math.floor(n / 6) % 6)},${c(n % 6)})`;
};
function terminal(text) {
  const out = document.createDocumentFragment();
  let s = {};
  const put = t => {
    if (!t) return;
    for (const part of t.split(/(https?:\/\/[^\s│]+)/)) {
      if (!part) continue;
      const isLink = /^https?:\/\//.test(part);
      const el = isLink ? h('a', { href: part, target: '_blank', rel: 'noopener noreferrer' }, part) : h('span', part);
      let fg = s.fg, bg = s.bg;
      if (s.inv) [fg, bg] = [bg || '#1b1c1f', fg || '#e6e4df'];
      if (fg && !isLink) el.style.color = fg;
      if (bg) el.style.background = bg;
      if (s.bold) el.style.fontWeight = '700';
      if (s.dim) el.style.opacity = '.65';
      if (s.italic) el.style.fontStyle = 'italic';
      out.append(el);
    }
  };
  // eslint-disable-next-line no-control-regex
  for (const bit of text.replace(/\x1b\]8;[^\x1b\x07]*(\x1b\\|\x07)/g, '').split(/(\x1b\[[0-9;:]*m)/)) {
    if (!bit.startsWith('\x1b[')) { put(bit); continue; }
    const p = bit.slice(2, -1).split(/[;:]/).map(Number);
    for (let i = 0; i < p.length; i++) {
      const c = p[i];
      if (!c) s = {};
      else if (c === 1) s.bold = 1; else if (c === 2) s.dim = 1; else if (c === 3) s.italic = 1; else if (c === 7) s.inv = 1;
      else if (c === 22) s.bold = s.dim = 0; else if (c === 23) s.italic = 0; else if (c === 27) s.inv = 0;
      else if (c === 39) s.fg = null; else if (c === 49) s.bg = null;
      else if (c === 38 || c === 48) {
        const v = p[i + 1] === 5 ? color(p[i + 2]) : `rgb(${p[i + 2]},${p[i + 3]},${p[i + 4]})`;
        s[c === 38 ? 'fg' : 'bg'] = v; i += p[i + 1] === 5 ? 2 : 4;
      } else if (c >= 30 && c <= 37) s.fg = BASE16[c - 30]; else if (c >= 90 && c <= 97) s.fg = BASE16[c - 82];
      else if (c >= 40 && c <= 47) s.bg = BASE16[c - 40]; else if (c >= 100 && c <= 107) s.bg = BASE16[c - 92];
    }
  }
  return out;
}

/* ---- A question from Claude, with its answers as buttons ---- */
function question(a) {
  const q = a.menu, box = h('div.ask', { role: 'group', 'aria-label': a.name + ' is asking' });
  const buttons = () => [...box.querySelectorAll('button,input')];
  const send = (index, extra) => doing(buttons(), () => post('answer', { id: a.id, question: q.id, index, ...extra }));
  // In a short pane the question scrolls and the answers stay in view, so No is never out of sight
  const asked = h('div.asked', { tabIndex: -1 }), answers = h('div.answers');
  if (q.tabs.length) asked.append(h('div.tabs', q.tabs.map(t => h('span' + (t.done ? '.done' : ''), t.name))));
  for (const b of q.body) asked.append(b.code ? h('pre', b.text) : h('div.say', b.text));
  const opts = h('div.opts'), typed = q.options.findIndex(o => o.type), firstYes = q.options.findIndex(o => /^yes\b/i.test(o.label) || /^submit/i.test(o.label));
  const ticks = [];
  q.options.forEach((o, i) => {
    const note = o.note && o.note !== o.label ? h('small', o.note) : null;
    if (o.type) return;
    if (o.check !== null) {
      const c = h('input', { type: 'checkbox', checked: o.check });
      ticks[i] = c;
      opts.append(h('label.opt.tick', c, h('span', o.label.replace(/ \((shift\+tab|esc)\)$/, '')), note));
    } else {
      opts.append(h('button.opt' + (o.act || i === firstYes ? '.yes' : ''), { onclick: () => send(i, { checks: q.options.map((_, n) => (ticks[n] ? ticks[n].checked : null)) }) }, h('span', o.label.replace(/ \((shift\+tab|esc)\)$/, '')), note));
    }
  });
  if (asked.childNodes.length) box.append(asked);
  answers.append(opts); box.append(answers);
  if (typed >= 0 && !q.multi) {
    const t = h('input', { type: 'text', placeholder: 'Or type your own answer', 'aria-label': 'Your own answer', autocomplete: 'off' });
    answers.append(h('form', { onsubmit: e => { e.preventDefault(); if (t.value.trim()) send(typed, { text: t.value }); } }, t, h('button.opt', { style: 'width:auto' }, 'Answer')));
  }
  // Esc on the folder trust question would quit Claude, so it only has its own answers
  if (!q.options.some(o => /, exit$/.test(o.label))) answers.append(h('button.out', { onclick: () => doing(buttons(), () => post('key', { id: a.id, keys: [{ key: 'Escape' }] })) }, 'Skip this and tell Claude something else'));
  return box;
}

/* Claude is waiting on a question this page can't read, so it can't offer buttons for it */
const unread = open => h('div.ask', { role: 'group' }, h('div.asked', h('div.say', "Claude is waiting for your answer.\nThis page can't read the question, so answer it on Claude's own screen.")), h('div.answers', h('div.opts', open)));

/* ---- State ---- */
let agents = [], about = { manager: false, version: '', wsl: false }, view = null, timer = 0, lost = null, asking = false;
const find = id => agents.find(a => a.id === id);
const drafts = new Map();

async function tick() {
  clearTimeout(timer);
  if (asking) { timer = setTimeout(tick, 200); return; }
  asking = true;
  try {
    const got = await Promise.all((view?.queries?.() || [view?.query?.() || '']).map(q => get('state' + q)));
    agents = got[0].agents;
    if (lost) { lost.remove(); lost = null; }
    paint();
    view?.update?.(got[0], got);
  } catch (e) {
    if (!lost && !e.told) { lost = h('div.lost', { role: 'alert' }, "spawn isn't running, so this page is out of date. Open it again from the spawn icon or with spawn --web. Your agents keep going."); document.body.append(lost); }
  } finally { asking = false; }
  timer = setTimeout(tick, document.hidden ? 5000 : view?.fast?.() ? 700 : 1300);
}
const soon = () => { clearTimeout(timer); timer = setTimeout(tick, 60); };
document.addEventListener('visibilitychange', () => { if (!document.hidden) soon(); });

const HEAD = { you: 'Needs you', done: 'Replied', test: 'Being checked', work: 'Working', idle: 'Ready', off: 'Not running' };
function paint() {
  const need = agents.filter(a => a.group === 'you').length;
  document.title = (need ? `(${need}) ` : '') + (view?.title?.() || 'spawn');
  $('mark').classList.toggle('on', need > 0);
  $('side').hidden = agents.length < 2 && !view?.together;
  const icon = need ? '/icon-on.svg' : '/icon.svg';
  if ($('icon').getAttribute('href') !== icon) $('icon').setAttribute('href', icon);
  const rows = [];
  let g = '';
  for (const a of agents) {
    if (a.group !== g) { g = a.group; const done = g === 'done' ? finished() : []; rows.push({ key: 'h' + g, sig: g + done.length, make: () => h('h2', HEAD[a.group], done.length ? h('button', { title: 'Close the agents that have replied and have no tasks left. Files and conversations are saved.', onclick: e => { const now = finished(); if (now.length) closing(now, e.target); } }, done.length > 1 ? `Close all ${done.length}` : 'Close') : null) }); }
    const here = view?.id === a.id;
    rows.push({ key: a.id, sig: [a.name, a.group, a.words, a.doing, here].join('|'), make: () =>
      h('a.who', { href: link(a), 'aria-current': here ? 'page' : null, title: a.full }, tile(a), h('div', h('b', a.name), h('span', a.group === 'work' && a.doing ? a.doing : a.words)), a.group === 'you' ? null : sig(mark(a))) });
  }
  if (!rows.length) rows.push({ key: 'none', sig: '', make: () => h('p', 'Agents you start show up here.') });
  keep($('list'), rows);
}

/* ---- All agents ---- */
function Board() {
  const title = h('h1'), sub = h('p.sub'), calls = h('div.calls'), tiles = h('div.tiles');
  fill(main, h('div.board', title, sub, calls, tiles));
  let first = true;
  return {
    title: () => 'spawn',
    update() {
      if (!agents.length) { if (first) location.replace('#/new'); else go(); return; }
      first = false;
      const n = g => agents.filter(a => g.includes(a.group)).length, need = n(['you']), busy = n(['work', 'test']), done = n(['done']);
      title.textContent = need ? `${need === 1 ? agents.find(a => a.group === 'you').name + ' needs' : need + ' agents need'} you` : busy ? `${many(busy, 'agent')} working` : done ? 'Every agent has replied' : 'Ready when you are';
      sub.textContent = [need && busy ? `${busy} still working` : '', done && (need || busy) ? `${done} replied` : '', !need && busy ? "Nothing needs you right now, and you'll get a notification when that changes" : '', !need && !busy ? 'Open one to give it more to do, or start another' : ''].filter(Boolean).join('. ');
      keep(calls, agents.filter(a => a.group === 'you').map(a => ({ key: a.id, sig: JSON.stringify([a.name, a.words, a.menu, a.unread, a.menu ? '' : a.said]), make: () =>
        h('article.call', h('header', h('a', { href: link(a) }, a.name), h('span', a.words)),
          a.menu ? question(a) : a.unread ? unread(h('a.opt.yes', { href: link(a), style: 'text-decoration:none' }, 'Open it to answer')) : h('div.ask', h('div.say', plain(a.said).slice(0, 320) || 'Open it to see what it needs.'), h('a.opt.yes', { href: link(a), style: 'width:auto;justify-self:start;text-decoration:none' }, 'Read and reply'))) })));
      keep(tiles, agents.filter(a => a.group !== 'you').map(a => ({ key: a.id, sig: JSON.stringify([a.name, a.words, a.group, a.doing, a.said, a.asked, a.tasks, lasting(a.since)]), make: () =>
        h('a.card', { href: link(a), title: a.full }, h('div.state.' + mark(a), sig(mark(a)), a.words + (a.group === 'work' ? lasting(a.since) : '')), h('h2', a.name),
          h('p', (a.group === 'work' ? a.doing || plain(a.asked) : plain(a.said) || plain(a.asked)) || 'Open it to give it a task.'), taskBar(a.tasks)) })));
    },
  };
}

/* ---- One agent: the whole page, or one pane of the side by side view ---- */
function Agent(id, pane) {
  let mode = 'chat', ver = '', open = null, stick = true, last = null, typing = false;
  const name = pane ? h('a', { href: link({ id }) }) : h('h1'), state = h('div.state'), flow = h('div.flow'), body = h('div.scroll', flow), term = h('div.term', { tabIndex: 0, role: 'textbox', 'aria-label': "Claude's screen. Typing here goes straight to it." });
  const dock = h('div.dock'), side = h('aside.side', { 'aria-label': 'Details' });
  const seg = h('div.seg', { role: 'group', 'aria-label': 'View' });
  const box = pane
    ? h('section.talk.pane', h('header.top', h('div', h('h2', name), state), seg, h('button.quiet', { title: 'Hide from this view. The agent keeps going.', 'aria-label': 'Hide from this view', onclick: pane.hide }, '–'), h('a.quiet', { href: link({ id }), title: 'Open full size', 'aria-label': 'Open full size' }, '⤢'), h('button.quiet', { title: 'Close this agent', 'aria-label': 'Close this agent', onclick: e => closing([find(id)], e.target) }, '×')), body, dock)
    : h('div.agent', h('section.talk', h('header.top', h('div', name, state), seg, h('button.btn.only-narrow', { onclick: () => box.classList.add('details') }, 'Details')), body, dock), side);
  if (!pane) fill(main, box);

  const setMode = m => { mode = m; ver = ''; fill(seg, ...[['chat', pane ? 'Chat' : 'Conversation'], ['screen', 'Screen']].map(([k, t]) => h('button', { 'aria-pressed': String(mode === k), onclick: () => setMode(k) }, t)));
    (m === 'chat' ? term : body).replaceWith(m === 'chat' ? body : term); dockSig = ''; soon(); if (m === 'screen') setTimeout(() => term.focus(), 50); };

  body.addEventListener('scroll', () => { stick = body.scrollHeight - body.scrollTop - body.clientHeight < 90; });

  /* The message box. It's kept as one node, so what you're typing survives updates */
  const text = h('textarea', { rows: 1, 'aria-label': 'Message', value: drafts.get(id) || '' });
  const grow = () => { text.style.height = 'auto'; text.style.height = Math.min(text.scrollHeight, 220) + 'px'; };
  const stop = h('button.btn', { type: 'button', onclick: () => doing(stop, () => post('act', { id, what: 'stop' })) }, 'Stop');
  const sendB = h('button.btn.main', 'Send');
  const sendIt = async e => {
    e?.preventDefault();
    if (!text.value.trim() || typing) return;
    typing = true;
    // The box clears right away, so the next message can be written while this one goes
    const said = text.value;
    text.value = ''; drafts.delete(id); grow(); stick = true; text.focus();
    const ok = await doing(sendB, () => post('send', { id, text: said }));
    typing = false;
    if (!ok) { text.value = said + (text.value ? '\n' + text.value : ''); drafts.set(id, text.value); grow(); }
  };
  text.addEventListener('input', () => { drafts.set(id, text.value); grow(); });
  text.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) sendIt(e); });
  const write = h('form.write', { onsubmit: sendIt }, text, stop, sendB);

  /* The screen view passes keys through, a few at a time and in order */
  let keys = [], sending = false;
  const flush = async () => {
    if (sending || !keys.length) return;
    sending = true; const now = keys; keys = [];
    try { await post('key', { id, keys: now }); } catch (e) { toast(e.message, true); }
    sending = false; soon(); if (keys.length) flush();
  };
  const press = k => { const l = keys[keys.length - 1]; if (k.text && l?.text) l.text += k.text; else keys.push(k); setTimeout(flush, 30); };
  const NAMES = { Enter: 'Enter', Escape: 'Escape', ArrowUp: 'Up', ArrowDown: 'Down', ArrowLeft: 'Left', ArrowRight: 'Right', Tab: 'Tab', Backspace: 'BSpace', Delete: 'DC', Home: 'Home', End: 'End', PageUp: 'PPage', PageDown: 'NPage' };
  term.addEventListener('keydown', e => {
    if (e.metaKey || e.altKey || e.key === 'F5') return;
    if (e.ctrlKey) {
      if (e.key === 'c' && String(getSelection())) return;
      const k = 'C-' + e.key.toLowerCase();
      if (['C-c', 'C-d', 'C-o', 'C-r', 'C-u'].includes(k)) { e.preventDefault(); press({ key: k }); }
      return;
    }
    if (NAMES[e.key]) { e.preventDefault(); press({ key: e.shiftKey && e.key === 'Tab' ? 'BTab' : NAMES[e.key] }); } else if (e.key.length === 1) { e.preventDefault(); press({ text: e.key }); }
  });
  term.addEventListener('paste', e => { e.preventDefault(); press({ text: e.clipboardData.getData('text').replace(/\r?\n/g, ' ') }); });
  const keyRow = () => h('div', h('div.keys', [['Escape', 'Esc'], ['Up', '↑'], ['Down', '↓'], ['Left', '←'], ['Right', '→'], ['Space', 'Space'], ['Tab', 'Tab'], ['Enter', 'Enter']].map(([k, t]) => h('button.btn', { onclick: () => { press({ key: k }); term.focus(); } }, t))),
    h('p.hint', "This is Claude's own screen. Click it and type to use it directly."));

  let dockSig = '';
  function drawDock(a) {
    const kind = mode === 'screen' ? 'screen' : a.menu ? 'ask' + JSON.stringify(a.menu) : a.unread ? 'unread' : a.status === 'closed' ? 'closed' : a.status === 'setup-ready' ? 'setup' : 'write';
    stop.hidden = a.group !== 'work' || a.status === 'starting';
    text.placeholder = a.status === 'starting' ? 'Claude is starting…' : a.group === 'work' ? 'Add something while it works' : a.group === 'test' ? 'The manager is testing. You can wait, or add something' : 'Tell Claude what to do';
    if (kind === dockSig) return;
    dockSig = kind;
    if (kind === 'screen') fill(dock, keyRow());
    else if (kind.startsWith('ask')) fill(dock, question(a));
    else if (kind === 'unread') fill(dock, unread(h('button.opt.yes', { onclick: () => setMode('screen') }, 'Open the screen')));
    else if (kind === 'closed') fill(dock, h('div.write', h('p', { style: 'flex:1;padding:8px 10px' }, 'Claude has stopped in this folder. The conversation is saved.'), h('button.btn.main', { onclick: e => doing(e.target, () => post('act', { id, what: 'restart' })) }, 'Start it again')));
    else if (kind === 'setup') fill(dock, h('div', h('p.hint', { style: 'margin:0 0 8px' }, 'Claude has set up your checks. Answer its questions, then press Finish setup to start work.'), h('div.row', { style: 'margin:0 0 8px' }, h('button.btn', { onclick: e => doing(e.target, () => post('act', { id, what: 'exit' })) }, 'Finish setup')), write));
    else fill(dock, write);
    if (kind === 'write' || kind === 'setup') { grow(); if (!pane && innerWidth > 860) text.focus({ preventScroll: true }); }
    if (stick) body.scrollTop = body.scrollHeight;
  }

  const step = s => h('li' + (s.ok === false && !s.no ? '.bad' : ''), s.t + (s.no ? ' (you said no)' : ''), s.d ? h('code', s.d) : null, s.err ? h('code', s.err) : null);
  function drawFlow(a, items, cut) {
    const rows = [];
    if (cut) rows.push({ key: 'cut', sig: '', make: () => h('p.note', 'Earlier messages are in the saved conversation.') });
    for (let i = 0; i < items.length; i++) {
      const x = items[i];
      if (x.k === 'step') {
        const run = [];
        while (items[i]?.k === 'step') run.push(items[i++]);
        i--;
        const bad = run.filter(s => s.ok === false && !s.no).length, end = run[run.length - 1];
        rows.push({ key: 's' + run[0].n, sig: run.length + '|' + end.ok + '|' + bad + '|' + run.filter(s => s.ok === null).length, make: was =>
          h('details.did', { open: !!was?.open }, h('summary', h('span', run.length === 1 ? end.t + (end.no ? ' (you said no)' : '') : `${run.length} steps, last: ${end.t}`), bad ? h('b.badly', bad === run.length && bad === 1 ? 'failed' : `${bad} failed`) : null), h('ol', run.map(step))) });
        continue;
      }
      rows.push({ key: x.k + x.n, sig: x.k, make: () =>
        x.k === 'you' ? h('div.you-said', { title: clock(x.at) }, x.label || x.pasted ? h('b', [x.label, x.pasted ? 'Sent as pasted text' : ''].filter(Boolean).join(', ')) : null, x.t)
          : x.k === 'claude' ? h('div', { title: clock(x.at) }, x.t ? markdown(x.t) : null, x.over ? h('span.over', sig('said'), 'Claude says this task is finished') : null)
            : x.k === 'manager' ? h('div.boss', h('b', 'The manager sent this back'), markdown(x.t))
              : x.k === 'answer' ? h('div.qa', x.qa.map(([q, r]) => [h('b', q), h('p', r)]))
                : h('p.note', x.t) });
    }
    if (!items.length) rows.push({ key: 'empty', sig: a.status + a.menu?.id, make: () => h('div.empty', h('h2', a.status === 'starting' ? 'Starting Claude' : a.menu ? 'One question first' : 'What should Claude do?'), h('p', a.status === 'starting' ? 'This takes a few seconds.' : a.menu ? 'Answer below and it gets going.' : `It can read and change the files in ${a.name}. Describe the task in your own words.`)) });
    if (a.group === 'work' || a.group === 'test') { if (items.length) rows.push({ key: 'now', sig: a.words + a.doing + lasting(a.since), make: () => h('div.now.' + a.group, sig(a.group), a.words + (a.group === 'work' ? lasting(a.since) : '')) }); }
    keep(flow, rows);
    if (stick) body.scrollTop = body.scrollHeight;
  }

  /* The side panel: the to-do list, the manager, and the folder */
  const addText = h('textarea', { rows: 2, placeholder: 'Add a task for later', 'aria-label': 'Add a task' });
  const addTask = async e => {
    e.preventDefault();
    const task = addText.value;
    if (!task.trim()) return;
    addText.value = '';
    if (!await doing(null, () => post('queue', { id, action: 'add', text: task }))) addText.value = task + (addText.value ? '\n' + addText.value : '');
  };
  addText.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) e.target.form.requestSubmit(); });
  const addForm = h('form', { onsubmit: addTask }, addText, h('button.btn', { style: 'justify-self:start;min-height:34px;padding:5px 12px;font-size:14px' }, 'Add task'));
  const tasksBox = h('div'), bossBox = h('section'), folderBox = h('section');
  side.append(h('button.btn.only-narrow', { style: 'align-self:start', onclick: () => box.classList.remove('details') }, 'Back to the conversation'), h('section', tasksBox, addForm), bossBox, folderBox);
  let sideSig = '';
  function drawSide(a, d) {
    const s = JSON.stringify([d.queue, d.findings, d.results, d.checks, a.manager, a.tokens, a.ctx, a.group, a.push]);
    if (s === sideSig) return;
    sideSig = s;
    const q = d.queue, left = q.tasks.filter(t => !t.done).length, act = (what, label, cls) => h('button.btn' + (cls || ''), { onclick: e => doing(e.target, () => post('queue', { id, action: what })) }, label);
    const on = q.tasks.some(t => t.now);
    fill(tasksBox, h('h2', 'Task list'),
      q.tasks.length ? h('ul.todo', q.tasks.map((t, i) => h('li' + (t.done ? '.is-done' : t.now ? '.is-now' : ''), sig(t.done ? 'done' : t.now ? 'work' : 'idle'), h('span', t.text),
        t.done || t.now ? h('span') : h('button', { title: 'Remove', 'aria-label': 'Remove: ' + t.text, onclick: e => doing(e.target, () => post('queue', { id, action: 'remove', index: i, text: t.text })) }, '×'))))
        : h('p', 'Line up more work here. Claude does one task at a time, each in a fresh conversation.'),
      left ? h('div.row', q.paused ? act('resume', 'Resume') : on ? act('pause', 'Pause after this one') : act('resume', 'Start the next task'), on && a.group !== 'work' && a.group !== 'test' ? act('next', 'Mark done, go on') : null) : '');
    fill(bossBox, h('h2', 'Manager'),
      h('p', a.manager ? 'On. When Claude says a task is finished, the manager tests the work and sends problems back.' : 'Off for this agent. To have finished work tested, close it and start it again with the manager on.'),
      a.manager && !d.checks ? h('p.warn', { style: 'margin-top:6px' }, 'This folder has no checks of its own yet, so the manager relies on its own review.') : '',
      a.manager && a.group !== 'work' && a.group !== 'test' ? h('div.row', h('button.btn', { onclick: e => doing(e.target, () => post('act', { id, what: 'handoff' })) }, 'Test the work now')) : '',
      d.findings ? h('div.found', { tabIndex: 0 }, markdown(d.findings)) : '',
      d.results.length ? h('ul.log', d.results.slice(0, 4).map(r => h('li', h('time', r.at.slice(5, 16).replace('-', '/')), r.t.slice(0, 260)))) : '');
    fill(folderBox, h('h2', 'Folder'), h('p', breaking(a.full)), a.push ? h('p', 'Code changes are pushed to GitHub after each turn.') : '',
      a.tokens ? h('p', `${a.tokens} tokens used today`) : '',
      a.ctx ? h('p.warn', `This conversation is getting long (${a.ctx}k tokens). A new one is faster for the next task.`) : '',
      h('div.row', h('button.btn', { onclick: e => doing(e.target, () => post('act', { id, what: 'folder' })) }, 'Open folder'),
        h('button.btn', { onclick: async e => { const b = e.target; if (await confirmed('Start a new conversation?', 'Claude forgets this conversation, but the files it made stay. The old conversation is saved.', 'Start new')) doing(b, () => post('act', { id, what: 'clear' })); } }, 'New conversation'),
        h('button.btn.danger', { onclick: async e => { if (await closing([find(id)], e.target)) location.hash = '#/'; } }, 'Close')));
  }

  setMode('chat');
  return {
    id, el: box, onScreen: () => mode === 'screen', title: () => find(id)?.name || 'spawn', fast: () => mode === 'screen' || ['work', 'you'].includes(find(id)?.group),
    query: () => `?open=${encodeURIComponent(id)}&v=${ver}&view=${mode}`,
    update(s) {
      const a = find(id), d = s.open?.id === id ? s.open : null;
      if (pane && (!a || d?.gone)) return;
      if (!a || d?.gone) { if (!open) { toast("That agent isn't open any more.", true); } location.replace('#/'); return; }
      if (d && d.id === id && !d.same) {
        if (last && last.session !== d.session) { flow._kept = null; flow.replaceChildren(); stick = true; }
        last = d; ver = d.v;
      }
      if (!last) return;
      open = a;
      name.textContent = a.name; name.title = a.full;
      if (pane) { box.classList.toggle('needs', a.group === 'you'); box.setAttribute('aria-label', a.name); text.setAttribute('aria-label', 'Message ' + a.name); }
      const line = a.words + (a.tasks ? `, ${a.tasks.done} of ${a.tasks.total} tasks done` : '');
      if (state.textContent !== line || state.dataset.g !== a.group) { state.dataset.g = a.group; state.className = 'state ' + a.group; fill(state, sig(mark(a)), line); }
      if (mode === 'screen' && last.screen != null) { if (d && !d.same && !String(getSelection())) { const low = term.scrollHeight - term.scrollTop - term.clientHeight < 60; term.replaceChildren(terminal(last.screen)); if (low) term.scrollTop = term.scrollHeight; } }
      if (mode === 'chat') drawFlow(a, last.items, last.cut);
      drawDock(a);
      if (!pane) drawSide(a, last);
    },
  };
}

/* ---- Side by side: several agents at once, tiled like tmux ---- */
/* Agents left out of the view, remembered in this browser. Pane numbers are reused after a
   restart, so the folder is part of the name */
const hidden = {
  key: a => a.id + ' ' + a.dir,
  all: (() => { try { return new Set(JSON.parse(localStorage.getItem('spawn-hidden')) || []); } catch { return new Set(); } })(),
  has(a) { return this.all.has(this.key(a)); },
  flip(a) {
    if (!this.all.delete(this.key(a))) this.all.add(this.key(a));
    const now = new Set(agents.map(this.key));
    this.all = new Set([...this.all].filter(k => now.has(k)));
    try { localStorage.setItem('spawn-hidden', JSON.stringify([...this.all])); } catch { /* it just isn't remembered */ }
  },
};
/* How many columns give n panes the best shape in this much room */
function columns(n, wide, high) {
  let best = 1, top = 0;
  for (let c = 1; c <= Math.min(n, Math.max(1, Math.floor(wide / 340))); c++) {
    const fit = Math.min(wide / c / 520, high / Math.ceil(n / c) / 560);
    if (fit > top) { top = fit; best = c; }
  }
  return best;
}
function Together() {
  const chips = h('div.tabs-row', { role: 'group', 'aria-label': 'Agents to show' }), panes = h('div.panes'), none = h('p.blank', 'Everything is hidden. Pick an agent above to show it.');
  const open = new Map(), chip = new Map();
  fill(main, h('div.together', h('header', h('h1', 'Side by side'), chips), none, panes));
  const flip = id => { const a = find(id); if (a) { hidden.flip(a); sync(); soon(); } };
  function layout() {
    const n = open.size, wide = panes.clientWidth, c = columns(n, wide, panes.clientHeight);
    if (!n || !wide) return;
    panes.style.gridTemplateColumns = `repeat(${c},minmax(0,1fr))`;
    // The last pane fills what's left of its row
    [...panes.children].forEach((p, i) => { p.style.gridColumn = i === n - 1 && n % c ? `span ${c - n % c + 1}` : ''; });
  }
  function sync() {
    // In the order they were opened, so panes stay put when an agent's status changes
    const all = [...agents].sort((a, b) => a.id.slice(1) - b.id.slice(1)), shown = all.filter(a => !hidden.has(a));
    for (const a of all) {
      if (!chip.has(a.id)) chip.set(a.id, h('button.chip', { onclick: () => flip(a.id) }));
      const c = chip.get(a.id), on = String(!hidden.has(a));
      if (c.textContent !== a.name) c.textContent = a.name;
      if (c.getAttribute('aria-pressed') !== on) c.setAttribute('aria-pressed', on);
      c.title = (on === 'true' ? 'Hide ' : 'Show ') + a.full;
      c.classList.toggle('needs', a.group === 'you');
    }
    keep(chips, all.map(a => ({ key: a.id, sig: '', make: () => chip.get(a.id) })));
    let fresh = false;
    for (const id of open.keys()) if (!shown.some(a => a.id === id)) open.delete(id);
    for (const a of shown) if (!open.has(a.id)) { open.set(a.id, Agent(a.id, { hide: () => flip(a.id) })); fresh = true; }
    keep(panes, shown.map(a => ({ key: a.id, sig: '', make: () => open.get(a.id).el })));
    none.hidden = shown.length > 0; panes.hidden = !shown.length;
    layout();
    return fresh;
  }
  sync();
  new ResizeObserver(layout).observe(panes);
  return {
    together: true, title: () => 'Side by side', fast: () => [...open.values()].some(v => v.onScreen()),
    queries: () => (open.size ? [...open.values()].map(v => v.query()) : ['']),
    update(s, got) {
      if (!agents.length) { location.replace('#/'); return; }
      const fresh = sync();
      for (const [id, v] of open) v.update(got.find(g => g.open?.id === id) || {});
      if (fresh) soon();
    },
  };
}

/* ---- Start an agent ---- */
const plan = { picked: new Map(), task: '', then: [], own: false, each: new Map(), manager: null, resume: false, setup: true };
function Start() {
  let data = null, tab = 'recent', path = '', search = '', n = 0;
  if (plan.manager === null) plan.manager = about.manager;
  const find1 = h('input', { type: 'search', placeholder: 'Search, or paste a folder path', 'aria-label': 'Find a folder', autocomplete: 'off', spellcheck: false });
  const tabs = h('div.tabs-row'), crumbs = h('div.crumbs'), dirs = h('div.dirs'), planBody = h('div.body'), goB = h('button.btn.main'), goNote = h('p');
  fill(main, h('div.start', h('section.pick', h('h1', 'Where should Claude work?'), find1, tabs, crumbs, dirs), h('section.plan', planBody, h('div.go', goB, goNote))));

  async function load() {
    const me = ++n;
    dirs.setAttribute('aria-busy', 'true');
    try {
      const d = await get(`folders?path=${encodeURIComponent(path)}&search=${encodeURIComponent(search)}`);
      if (me !== n) return;
      data = d; path = d.path;
      if (tab === 'recent' && !d.recent.length && !search) tab = 'browse';
      draw();
    } catch (e) { if (me === n) fill(dirs, h('p.blank', e.message)); }
    dirs.removeAttribute('aria-busy');
  }
  const goTo = p => { path = p; search = ''; find1.value = ''; tab = 'browse'; load(); };
  let wait = 0;
  find1.addEventListener('input', () => {
    clearTimeout(wait);
    wait = setTimeout(() => {
      const v = find1.value.trim();
      if (/^("?[a-z]:[\\/]|~|\/|\\\\)/i.test(v)) { path = v; search = ''; tab = 'browse'; } else { search = v; if (v) tab = 'browse'; }
      load();
    }, 260);
  });

  const pickRow = f => {
    if (f.open) return h('div.dir.is-open', h('label', sig(find(f.open) ? mark(find(f.open)) : 'idle'), h('span', h('b', f.name), h('small', 'Already open'))), h('a', { href: '#/a/' + f.open.slice(1) }, 'Go to it'));
    const c = h('input', { type: 'checkbox', checked: plan.picked.has(f.path), onchange: () => { if (c.checked) plan.picked.set(f.path, f); else plan.picked.delete(f.path); drawPlan(); } });
    return h('div.dir', h('label', { title: f.full }, c, h('span', h('b', f.name), h('small', [f.todo ? many(f.todo, 'task') + ' waiting' : '', tab === 'recent' || search ? f.where : ''].filter(Boolean).join(' · ')))), h('button.in', { onclick: () => goTo(f.path), 'aria-label': 'Look inside ' + f.name }, 'Look inside'));
  };
  function draw() {
    fill(tabs, data.recent.length || search ? h('button.chip', { 'aria-pressed': String(tab === 'recent'), onclick: () => { tab = 'recent'; search = ''; find1.value = ''; load(); } }, 'Recent') : '',
      ...data.places.map(p => h('button.chip', { 'aria-pressed': String(tab === 'browse' && !search && data.path === p.path), onclick: () => goTo(p.path) }, p.name)));
    crumbs.hidden = tab === 'recent';
    fill(crumbs, ...(search ? [h('span', { style: 'padding:3px 6px' }, `Folders under ${data.full} matching "${search}"`)] : data.crumbs.flatMap((c, i) => [i ? '›' : '', h('button', { onclick: () => goTo(c.path) }, c.name)])));
    const rows = tab === 'recent' ? data.recent : data.folders;
    const here = tab === 'browse' && !search && !data.places.some(p => p.path === data.path) ? [pickRow({ ...data.here, name: `This folder: ${data.here.name}` })] : [];
    if (here.length) here[0].querySelector('.in')?.remove();
    fill(dirs, ...here, ...rows.map(pickRow), rows.length ? '' : h('p.blank', search ? 'No folders match. Search looks inside the folder you were in, so open a bigger one first.' : here.length ? 'No folders inside this one.' : 'No folders here.'));
    dirs.scrollTop = 0;
  }

  const area = (value, set, ph, rows) => { const t = h('textarea', { rows, placeholder: ph, value }); t.addEventListener('input', () => { set(t.value); t.style.height = 'auto'; t.style.height = Math.max(t.scrollHeight + 2, 0) + 'px'; drawGo(); }); return t; };
  const toggle = (key, title, note) => { const c = h('input', { type: 'checkbox', role: 'switch', checked: plan[key], onchange: () => { plan[key] = c.checked; drawPlan(); } }); return h('label.switch', h('span', h('b', title), h('small', note)), c); };
  function drawPlan() {
    const list = [...plan.picked.values()], bare = list.filter(f => !f.checks);
    const top = planBody.scrollTop;
    fill(planBody, 
      h('h2.big', 'What should it do?'),
      list.length ? h('div.chosen', list.map(f => h('button', { title: 'Remove ' + f.full, onclick: () => { plan.picked.delete(f.path); drawPlan(); if (data) draw(); } }, f.name))) : h('p', { style: 'color:var(--soft)' }, 'Tick one or more folders. Each gets its own agent.'),
      plan.own && list.length > 1
        ? list.map(f => h('div.field', h('b', f.name), area(plan.each.get(f.path) || '', v => plan.each.set(f.path, v), 'Its task', 2)))
        : [h('div.field', (() => { const t = area(plan.task, v => { plan.task = v; }, 'Describe the task in your own words, or leave this empty and start talking once it opens.', 5); t.setAttribute('aria-label', 'Task'); return t; })()),
          plan.then.map((v, i) => h('div.field', h('b', i ? 'After that' : 'Then'), h('div.then', area(v, x => { plan.then[i] = x; }, 'The next task. It starts when the one before is finished.', 2), h('button.quiet', { 'aria-label': 'Remove this task', onclick: () => { plan.then.splice(i, 1); drawPlan(); } }, '×')))),
          plan.task.trim() || plan.then.length ? h('button.more.another', { onclick: () => { plan.then.push(''); drawPlan(); planBody.querySelectorAll('textarea')[plan.then.length].focus(); } }, 'Add another task after this one') : null],
      list.length > 1 ? h('button.more', { onclick: () => { plan.own = !plan.own; drawPlan(); } }, plan.own ? 'Use one task for all of them' : 'Give each folder its own task') : '',
      h('div.switches',
        toggle('manager', 'Have a manager check the work', 'A second Claude tests finished work and sends problems back. Slower, and it uses more of your plan.'),
        plan.manager && bare.length ? toggle('setup', 'Set up checks first', `${bare.length === 1 ? bare[0].name + ' has' : many(bare.length, 'folder') + ' have'} no checks yet. Claude works out what "right" means there and asks you to confirm.`) : null,
        toggle('resume', 'Continue the last conversation', 'Pick up where Claude left off in each folder, instead of starting fresh.')));
    planBody.scrollTop = top;
    drawGo();
  }
  function drawGo() {
    const list = [...plan.picked.values()];
    goB.disabled = !list.length;
    goB.textContent = list.length > 1 ? `Start ${list.length} agents` : list.length ? `Start in ${list[0].name}` : 'Start';
    const wait = list.reduce((s, f) => s + f.todo, 0);
    goNote.textContent = wait ? `${many(wait, 'task')} already on the list ${wait === 1 ? 'is' : 'are'} there from before.` : '';
    goNote.hidden = !wait;
    const more = planBody.querySelector('.another');
    if (!more && plan.task.trim() && !plan.own) { const ta = document.activeElement, at = ta?.selectionStart; drawPlan(); const t = planBody.querySelector('textarea'); if (ta?.tagName === 'TEXTAREA') { t.focus(); t.setSelectionRange(at, at); } }
  }
  goB.addEventListener('click', async () => {
    const list = [...plan.picked.values()], own = plan.own && list.length > 1;
    goB.textContent = 'Starting…';
    const d = await doing(goB, () => post('start', { manager: plan.manager, resume: plan.resume, setup: plan.manager && plan.setup,
      folders: list.map(f => ({ path: f.path, tasks: own ? [plan.each.get(f.path) || ''] : [plan.task, ...plan.then] })) }));
    if (!d) { drawGo(); return; }
    if (d.note) toast(d.note);
    Object.assign(plan, { task: '', then: [], own: false }); plan.picked.clear(); plan.each.clear();
    location.hash = d.opened.length === 1 ? '#/a/' + d.opened[0].slice(1) : '#/';
  });
  load(); drawPlan();
  return { title: () => 'Start an agent', start: true };
}

/* ---- Setup check, closing, and getting around ---- */
$('doctor').addEventListener('click', async e => {
  const d = await doing(e.target, () => get('doctor'));
  if (!d) return;
  // eslint-disable-next-line no-control-regex
  const rows = d.text.replace(/\x1b\[[0-9;]*m/g, '').split('\n').map(l => l.match(/^\s*(ok|FIX|note)\s+(.*)$/)).filter(Boolean);
  const order = { FIX: 0, note: 1, ok: 2 }, fix = rows.filter(r => r[1] === 'FIX').length;
  rows.sort((a, b) => order[a[1]] - order[b[1]]);
  $('dialog').replaceChildren(h('h2', fix ? many(fix, 'thing') + ' to fix' : 'Everything is set up'), h('ul.checks', rows.map(r => h('li.' + r[1], h('b', { FIX: 'Fix', note: 'Note', ok: 'OK' }[r[1]]), h('span', r[2])))),
    h('div.row', h('button.btn.main', { onclick: () => $('dialog').close() }, 'Done')));
  $('dialog').showModal();
  $('dialog').scrollTop = 0;
});
$('quit').addEventListener('click', async () => {
  if (!await confirmed('Close spawn?', agents.length ? 'This page stops, but your agents keep going. Open spawn again to get back to them.' : 'Open it again from the spawn icon or with spawn --web.', 'Close spawn')) return;
  try { await post('quit', {}); } catch { /* it may be gone before it answers */ }
  clearTimeout(timer); asking = true;
  document.title = 'spawn';
  document.body.replaceChildren(h('div.empty', h('h2', 'spawn is closed'), h('p', 'You can close this tab.')));
});

function go() {
  const m = location.hash.match(/^#\/a\/(\d+)$/);
  view = null;
  $('dialog').close();
  view = m ? Agent('%' + m[1]) : location.hash === '#/new' ? Start() : location.hash === '#/side' ? Together() : Board();
  $('new').hidden = !!view.start;
  if (view.together) $('side').setAttribute('aria-current', 'page'); else $('side').removeAttribute('aria-current');
  main.scrollTop = 0;
  paint();
  soon();
}
addEventListener('hashchange', go);
get('about').then(a => { about = a; }).catch(() => {}).finally(go);
}
