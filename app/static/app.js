// 홍수량 · 통수능 검토 웹앱 화면
const $ = s => document.querySelector(s);
const COLORS = ['#7D8FA6', '#4F7CAC', '#5E9C76', '#9B6BB0', '#C9A227', '#D9782B'];
const FONT = {family: 'Noto Sans KR, sans-serif', size: 11, color: '#5B6B7F'};

const S = {case: null, section: null, result: null, resultCase: null, resultSection: null,
           view: {k: 0, T: null}, scenarios: [], busy: false, mapA: null, mapKind: null, mapEngine: 'kakao', kakaoKey: '', gis: null, gisUse: {},
           lc: {}, cnTable: [], regional: null};

const color = k => k === S.case.points.length - 1 && k > 0 ? COLORS[5] : COLORS[Math.min(k, 4)];
const fmt = (v, d = 2) => v == null || isNaN(v) ? '-' : Number(v).toFixed(d);
const pct = (a, b) => b ? ((a / b - 1) * 100) : null;
const sgn = v => v == null ? '-' : (v >= 0 ? '+' : '') + v.toFixed(1) + '%';
const clone = o => JSON.parse(JSON.stringify(o));
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

// ---------------------------------------------------------------- 상태 표시
function status(kind, text) {
  $('#status').className = 'status ' + kind;
  $('#statusText').textContent = text;
}

// ---------------------------------------------------------------- 입력 패널
document.querySelectorAll('.tabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('.tabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.id === 'tab-' + b.dataset.tab));
});

function seg(el, items, on, cb) {
  el.innerHTML = '';
  items.forEach(([v, label]) => {
    const b = document.createElement('button');
    b.textContent = label;
    b.classList.toggle('on', v === on);
    b.onclick = () => cb(v);
    el.appendChild(b);
  });
}

function numInput(val, onset, cls = '') {
  const i = document.createElement('input');
  i.value = val ?? '';
  i.className = cls;
  i.oninput = () => {
    const v = cls.includes('nm') ? i.value : Number(i.value);
    const bad = !cls.includes('nm') && (i.value.trim() === '' || isNaN(v));
    i.classList.toggle('bad', bad);
    if (!bad) onset(v);
    dirty();
  };
  return i;
}

function renderRain() {
  const c = S.case;
  const all = Object.keys(c.idf.rows).map(Number).sort((a, b) => a - b);
  const chips = $('#freqChips');
  chips.innerHTML = '';
  all.forEach(T => {
    const b = document.createElement('button');
    b.className = 'chip' + (c.freqs.includes(T) ? ' on' : '');
    b.textContent = T;
    b.onclick = () => {
      if (c.freqs.includes(T)) { if (c.freqs.length > 1) c.freqs = c.freqs.filter(x => x !== T); }
      else c.freqs = [...c.freqs, T].sort((a, b) => a - b);
      if (!c.freqs.includes(c.base)) c.base = c.freqs.includes(50) ? 50 : c.freqs[c.freqs.length - 1];
      renderRain(); dirty();
    };
    chips.appendChild(b);
  });
  $('#baseFreq').innerHTML = c.freqs.map(T => `<option value="${T}" ${T === c.base ? 'selected' : ''}>${T}년</option>`).join('');
  $('#baseFreq').onchange = e => { c.base = Number(e.target.value); dirty(); };
  seg($('#huffSeg'), [1, 2, 3, 4].map(q => [q, q + '분위']), c.huff.quartile, q => { c.huff.quartile = q; renderRain(); dirty(); });
  const poly = c.idf.kind === 'poly';
  $('#idfLabel').textContent = poly ? '강우강도식 (전대수다항식 ln I = Σ cᵢ (ln t)ⁱ, t 시간)' : '강우강도식 (General형 I = a / (tⁿ + b), t 분)';
  $('#idfSplitRow').hidden = poly;
  $('#idfSplit').value = c.idf.split || '';
  $('#idfSplit').oninput = e => { c.idf.split = e.target.value ? Number(e.target.value) : null; renderRain(); dirty(); };
  const split = !poly && !!c.idf.split;
  const t = $('#idfTable');
  const cols = poly ? [0, 1, 2, 3, 4, 5, 6].map(i => ['short', i])
    : [['short', 0], ['short', 1], ['short', 2], ...(split ? [['long', 0], ['long', 1], ['long', 2]] : [])];
  t.innerHTML = '<tr><th>T</th>' + (poly ? [0, 1, 2, 3, 4, 5, 6].map(i => `<th>c${i}</th>`).join('')
    : `<th>a</th><th>b</th><th>n</th>${split ? '<th>장기 a</th><th>장기 b</th><th>장기 n</th>' : ''}`) + '</tr>';
  all.forEach(T => {
    const r = c.idf.rows[T];
    const tr = document.createElement('tr');
    tr.innerHTML = `<td style="padding-left:8px;font:12px var(--num)">${T}</td>`;
    if (poly) while (r.short.length < 7) r.short.push(0);
    cols.forEach(([p, i]) => {
      const td = document.createElement('td');
      if (!r[p]) r[p] = [...r.short];
      td.appendChild(numInput(r[p][i], v => r[p][i] = v));
      tr.appendChild(td);
    });
    t.appendChild(tr);
  });
  const h = $('#huffTable');
  h.innerHTML = '<tr><th>분위</th>' + [0, 1, 2, 3, 4, 5, 6].map(i => `<th>c${i}</th>`).join('') + '</tr>';
  c.huff.coeffs.forEach((row, q) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td style="padding-left:8px">${q + 1}</td>`;
    row.forEach((v, i) => { const td = document.createElement('td'); td.appendChild(numInput(v, x => row[i] = x)); tr.appendChild(td); });
    h.appendChild(tr);
  });
}

// 엔진 normalize() 와 같은 범위 검사 (화면에서 미리 알려 줌)
const FIELDS = [['area', 'A', '㎢', 1e-5, 9999], ['length', 'L', 'km', 0.001, 999], ['slope', 'S', '', 1e-5, 10], ['cn', 'CN', '', 30, 100]];
function fieldError(key, raw) {
  const f = FIELDS.find(x => x[0] === key);
  const v = Number(raw);
  if (String(raw).trim() === '' || isNaN(v)) return `${f[1]} 에 숫자를 넣으세요`;
  if (v < f[3] || v > f[4]) return `${f[1]} 은 ${f[3]}~${f[4]} 사이여야 합니다 (입력 ${raw})`;
  return '';
}
function caseErrors() {
  const errs = [];
  S.case.points.forEach(p => FIELDS.forEach(([k]) => { const e = fieldError(k, p[k]); if (e) errs.push(`${p.name}: ${e}`); }));
  return errs;
}

function renderBasin() {
  const c = S.case;
  const box = $('#ptCards');
  box.innerHTML = '';
  c.points.forEach((p, k) => {
    const card = document.createElement('div');
    card.className = 'pcard';
    card.innerHTML = `<div class="ph"><div class="nm"><i style="background:${color(k)}"></i><input value="${esc(p.name)}" aria-label="지점 이름"></div>
      <div class="acts">${c.points.length > 1 ? '<button class="del" title="지점 삭제">×</button>' : ''}</div></div>
      <div class="pf">${FIELDS.map(([key, lb, u]) => `<label>${lb}${u ? ' (' + u + ')' : ''}<input data-k="${key}" value="${p[key]}" inputmode="decimal"></label>`).join('')}</div>
      <div class="perr"></div>`;
    const nm = card.querySelector('.nm input');
    nm.oninput = () => { p.name = nm.value; dirty(); };
    const check = () => {
      const errs = [...card.querySelectorAll('.pf input')].map(i => {
        const e = fieldError(i.dataset.k, i.value);
        i.classList.toggle('bad', !!e);
        return e;
      }).filter(Boolean);
      card.querySelector('.perr').textContent = errs.join(' · ');
      card.classList.toggle('bad', errs.length > 0);
    };
    card.querySelectorAll('.pf input').forEach(i => i.oninput = () => {
      const v = Number(i.value);
      p[i.dataset.k] = fieldError(i.dataset.k, i.value) ? i.value : v;
      check(); dirty();
    });
    const del = card.querySelector('.del');
    if (del) del.onclick = () => { c.points.splice(k, 1); renderBasin(); dirty(); };
    check();
    card.appendChild(lcSection(p, k));
    box.appendChild(card);
  });
  $('#btnAddPt').disabled = c.points.length >= 6;
  $('#btnAddPt').onclick = () => {
    if (c.points.length >= 6) return;
    const last = clone(c.points[c.points.length - 1]);
    last.name = '지점' + (c.points.length + 1);
    c.points.push(last); renderBasin(); dirty();
  };
  const p0 = c.points[0];
  $('#tcSel').value = p0.tc; $('#rmSel').value = p0.rm; $('#clarkSel').value = c.clark || 'auto';
  $('#tcSel').onchange = e => { c.points.forEach(p => p.tc = Number(e.target.value)); dirty(); };
  $('#rmSel').onchange = e => { c.points.forEach(p => p.rm = Number(e.target.value)); dirty(); };
  $('#clarkSel').onchange = e => { c.clark = e.target.value; dirty(); };
  $('#dtSel').value = String(c.dt || 10);
  $('#dtSel').onchange = e => { c.dt = Number(e.target.value); dirty(); };
  $('#ttacChk').checked = !!c.ttac;
  $('#ttacChk').onchange = e => { c.ttac = e.target.checked; dirty(); };
  if (S.gis) renderGis();
}

// ---------------------------------------------------------------- 토지피복·토양군 → CN (지점 카드 안)
// S.lc[k] = {rows: [{l2, A, B, C, D}], soil: {A..D: %}, source: 'wamis'|'manual', cover, file, area, shared: 다른 단계 경계 사용 여부}
const SOILS = ['A', 'B', 'C', 'D'];
const lcName = l2 => (S.cnTable.find(r => r.l2 === l2) || {name: String(l2)}).name;
const lcTotal = r => SOILS.reduce((s, g) => s + (Number(r[g]) || 0), 0);

function soilRatio(lc) {
  if (lc.source === 'manual') {
    const t = SOILS.reduce((s, g) => s + (Number(lc.soil[g]) || 0), 0) || 1;
    return Object.fromEntries(SOILS.map(g => [g, (Number(lc.soil[g]) || 0) / t]));
  }
  return Object.fromEntries(SOILS.map(g => [g, (lc.soil[g] || 0) / 100]));
}

function lcSection(p, k) {
  const div = document.createElement('div');
  div.className = 'lc';
  const lc = S.lc[k];
  if (!lc) {
    div.innerHTML = `<div class="lch"><span>토지피복·토양군</span><span><button class="link" data-a="manual">직접 입력</button>${planLink(k)}</span></div>
      <div class="hint">도면 탭에서 'WAMIS 중첩'을 하면 자동으로 채워집니다.</div>`;
    bindPlan(div, k);
    div.querySelector('[data-a=manual]').onclick = () => {
      S.lc[k] = {rows: [], soil: {A: 0, B: 0, C: 0, D: 100}, source: 'manual', cover: null, file: null, area: null, shared: false};
      renderBasin();
    };
    return div;
  }
  const notes = [];
  if (lc.source === 'wamis' && lc.cover != null) notes.push(`WAMIS ${esc(lc.file || '')} · 덮음 ${lc.cover.toFixed(1)} %`);
  if (lc.source === 'plan') notes.push(`과업 토지이용계획 × WAMIS 토양군 비율 (${esc(lc.file || '')} · 덮음 ${lc.cover.toFixed(1)} %)`);
  if (lc.source === 'manual') notes.push(lc.cover != null && lc.cover < 95
    ? '<b>WAMIS 자료 범위 밖</b> — 토양군 비율과 개발전 피복을 직접 입력하세요' : '직접 입력');
  if (lc.shared) notes.push('전후 동일 가정 (다른 단계 경계의 토양군 비율 사용)');
  const ratio = soilRatio(lc);
  const maxSoil = Math.max(...SOILS.map(g => ratio[g])) * 100;
  const areas = Object.values(S.lc).filter(x => x.area).map(x => Math.round(x.area));
  const warn = new Set(areas).size > 1 && maxSoil < 90
    ? `단계별 유역 경계가 다르고 최대 토양군 비율이 ${maxSoil.toFixed(0)} % (< 90 %) — 단계마다 토양군 비율이 달라질 수 있으니 확인하세요` : '';
  div.innerHTML = `<div class="lch"><span>토지피복·토양군</span><span>
      <button class="link" data-a="cn">CN 계산 → 이 지점 CN</button> · <button class="link" data-a="clear">지우기</button>${planLink(k)}</span></div>
    <div class="hint">${notes.join(' · ')}</div>${warn ? `<div class="lcwarn">${warn}</div>` : ''}
    <div class="soil">토양군 비율 (%) ${SOILS.map(g => lc.source === 'manual'
      ? `${g} <input data-g="${g}" value="${lc.soil[g]}">` : `${g} ${(ratio[g] * 100).toFixed(1)}`).join(' ')}</div>
    <div class="tbl-wrap"><table class="tbl"><colgroup><col style="width:30%">${SOILS.map(() => '<col style="width:13%">').join('')}<col style="width:15%"><col style="width:7%"></colgroup>
      <tr><th>피복</th>${SOILS.map(g => `<th>${g}</th>`).join('')}<th>합계</th><th></th></tr></table></div>
    <div class="hint">면적 ㎡ · 합계 칸을 고치면 토양군 비율로 균등 배분</div>
    <div class="row"><button class="link" data-a="add">＋ 피복 추가</button></div>
    <div class="hint" data-cn></div>`;
  const tb = div.querySelector('table');
  lc.rows.forEach((r, i) => {
    const tr = document.createElement('tr');
    const sel = `<select>${S.cnTable.map(t => `<option value="${t.l2}" ${t.l2 === r.l2 ? 'selected' : ''} title="${t.l2}">${esc(t.name)}</option>`).join('')}</select>`;
    tr.innerHTML = `<td style="padding-left:6px">${sel}</td>`;
    SOILS.forEach(g => { const td = document.createElement('td'); td.appendChild(numInput(Math.round(r[g]), v => { r[g] = v; }, '')); tr.appendChild(td); });
    const tdSum = document.createElement('td');
    tdSum.appendChild(numInput(Math.round(lcTotal(r)), v => { SOILS.forEach(g => r[g] = v * ratio[g]); renderBasin(); }, ''));
    tr.appendChild(tdSum);
    const td = document.createElement('td');
    td.innerHTML = '<button class="del" title="행 삭제">×</button>';
    td.querySelector('button').onclick = () => { lc.rows.splice(i, 1); renderBasin(); };
    tr.appendChild(td);
    tr.querySelector('select').onchange = e => { r.l2 = Number(e.target.value); };
    tb.appendChild(tr);
  });
  div.querySelectorAll('.soil input').forEach(inp => inp.oninput = () => { lc.soil[inp.dataset.g] = Number(inp.value) || 0; });
  div.querySelector('[data-a=add]').onclick = () => { lc.rows.push({l2: 420, A: 0, B: 0, C: 0, D: 0}); renderBasin(); };
  div.querySelector('[data-a=clear]').onclick = () => { delete S.lc[k]; renderBasin(); };
  bindPlan(div, k);
  div.querySelector('[data-a=cn]').onclick = async () => {
    const rows = lc.rows.flatMap(r => SOILS.map(g => ({l2: r.l2, hg: g, area: Number(r[g]) || 0})));
    try {
      const j = await api('/api/cn', {rows});
      p.cn = j.cn;
      renderBasin(); dirty();
      status('ok', `${p.name} CN ${j.cn} (합성 CNⅡ→CNⅢ, 논은 CNⅡ 79 그대로) — HEC-1 을 다시 실행하세요`);
    } catch (e) { div.querySelector('[data-cn]').textContent = e.message; }
  };
  return div;
}

function renderChan() {
  const s = S.section;
  seg($('#shapeSeg'), [['rect', '직사각형'], ['trap', '사다리꼴'], ['circ', '원형관']], s.shape, v => { s.shape = v; renderChan(); chanChanged(); });
  const dims = s.shape === 'circ' ? [['diameter', '관경 D (m)'], ['depth_ratio', '허용 수심비 (h/D)']]
    : s.shape === 'trap' ? [['width', '바닥폭 b (m)'], ['height', '높이 H (m)'], ['side', '측벽경사 1:m']]
    : [['width', '폭 b (m)'], ['height', '높이 H (m)']];
  const box = $('#chanDims');
  box.innerHTML = '';
  dims.forEach(([k, label]) => {
    const d = document.createElement('div');
    d.innerHTML = `<label>${label}</label>`;
    const i = numInput(s[k], v => s[k] = v, 'num');
    i.type = 'number'; i.step = '0.05';
    i.addEventListener('input', chanChanged);
    d.appendChild(i); box.appendChild(d);
  });
  for (const [id, k] of [['#chN', 'n'], ['#chS', 'slope']]) {
    $(id).value = s[k];
    $(id).oninput = e => { s[k] = Number(e.target.value); chanChanged(); };
  }
  $('#fbBox').style.display = s.shape === 'circ' ? 'none' : '';
  $('#fbMode').value = s.freeboard_mode;
  $('#fbMode').onchange = e => { s.freeboard_mode = e.target.value; renderChan(); chanChanged(); };
  $('#fbVal').value = s.freeboard;
  $('#fbVal').disabled = s.freeboard_mode !== 'manual';
  $('#fbVal').oninput = e => { s.freeboard = Number(e.target.value); chanChanged(); };
}

// HEC-1 입력이 바뀌면 실행 버튼 강조 (수로만 바뀌면 통수능만 즉시 재계산)
function dirty() {
  if (!S.result) return;
  const same = JSON.stringify(S.case) === JSON.stringify(S.resultCase);
  $('#btnRun').textContent = same ? '▶ HEC-1 실행' : '▶ HEC-1 다시 실행 (입력 변경됨)';
}

let chanTimer = null;
function chanChanged() {
  if (!S.result) return;
  clearTimeout(chanTimer);
  chanTimer = setTimeout(async () => {
    try {
      const r = await api('/api/run', {case: S.resultCase, section: S.section});
      S.result.channel = r.channel; S.result.rating = r.rating; S.resultSection = clone(S.section);
      renderDash();
    } catch (e) { $('#formErr').textContent = e.message; }
  }, 350);
}

// ---------------------------------------------------------------- 서버 호출
async function api(url, body) {
  const r = await fetch(url, body ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)} : {});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || ('서버 오류 ' + r.status));
  return j;
}

async function loadExample() {
  const ex = await api('/api/example');
  S.case = ex.case; S.section = ex.section;
  S.case.ttac = !!S.case.ttac;                 // 켰다 끈 뒤에도 같은 입력으로 보아 저장된 결과를 다시 씀
  S.result = null; S.lc = {}; S.demo = null;
  if (S.valOn) showValidation(false);
  $('#demoSel').value = '';
  $('#empty h2').textContent = '예제 유역이 준비되어 있습니다';
  $('#stationSel').value = ''; $('#stationNote').hidden = true;
  $('#dash').hidden = true; $('#empty').hidden = false;
  placeMap();
  renderRain(); renderBasin(); renderChan();
  $('#btnSave').disabled = true;
  status('idle', '예제 입력 준비됨 · HEC-1 실행을 누르세요');
}

async function run() {
  if (S.busy) return;
  const errs = caseErrors();
  if (errs.length) { $('#formErr').textContent = '입력값을 확인하세요\n' + errs.join('\n'); status('err', '입력값 오류'); return; }
  S.busy = true;
  $('#formErr').textContent = '';
  $('#dash').classList.add('busy');
  const note = document.createElement('div'); note.className = 'busy-note'; note.id = 'busyNote';
  note.textContent = 'HEC-1 실행 중 — 아래 결과는 이전 실행 결과입니다';
  if (S.result) document.body.appendChild(note);
  $('#btnRun').disabled = true;
  const t0 = Date.now();
  const tick = setInterval(() => status('busy', `HEC-1 실행 중 · ${((Date.now() - t0) / 1000).toFixed(0)}초 (빈도 ${S.case.freqs.length} × 24시간 파일)`), 500);
  try {
    const r = await api('/api/run', {case: S.case, section: S.section});
    S.result = r; S.resultCase = clone(S.case); S.resultSection = clone(S.section); S.resultDemo = S.demo;
    if (!r.freqs.includes(S.view.T)) S.view.T = r.base;
    if (S.view.k >= r.points.length) S.view.k = r.points.length - 1;
    if (S.view.k === 0 && r.points.length > 1 && !S.viewTouched) S.view.k = r.points.length - 1;
    const runs = r.freqs.length * 24;
    status('ok', r.cached ? `저장된 결과 사용 (같은 입력) · HEC-1 ${runs}회분` : `HEC-1 실행 완료 · ${runs}회 · ${r.elapsed}초`);
    $('#empty').hidden = true; $('#dash').hidden = false;
    placeMap();
    $('#btnSave').disabled = false;
    $('#btnRun').textContent = '▶ HEC-1 실행';
    renderDash();
  } catch (e) {
    status('err', '실행 오류');
    $('#formErr').textContent = e.message;
  } finally {
    clearInterval(tick);
    $('#dash').classList.remove('busy');
    $('#busyNote')?.remove();
    S.busy = false;
    $('#btnRun').disabled = false;
  }
}

// ---------------------------------------------------------------- 대시보드
function renderDash() {
  const r = S.result, {k} = S.view, T = S.view.T, Ts = String(T);
  const pts = r.points, p = pts[k], b = pts[0], v = p.byT[Ts], v0 = b.byT[Ts];
  const ch = r.channel ? r.channel[p.name][Ts] : null;
  seg($('#ptSeg'), pts.map((x, i) => [i, x.name]), k, i => { S.view.k = i; S.viewTouched = true; renderDash(); });
  seg($('#tSeg'), r.freqs.map(x => [x, x + '년']), T, x => { S.view.T = x; renderDash(); });
  $('#viewHead').textContent = `${p.name} · ${T}년 빈도`;
  $('#viewCap').textContent = k ? `${b.name} 대비 증감 · clark-scs ${r.clark}` : `비교 기준 지점 · clark-scs ${r.clark}`;

  const [lo, hi] = r.range;
  const inRange = v.specific >= lo && v.specific <= hi;
  const kp = [
    ['첨두홍수량', fmt(v.peak), '㎥/s', k ? `${b.name} ${fmt(v0.peak)} · ${sgn(pct(v.peak, v0.peak))}` : '비교 기준 지점', k && v.peak > v0.peak ? 'up' : ''],
    ['임계지속기간', v.dur, '분', k ? `${b.name} ${v0.dur}분` : `${r.dt}분 간격 검토`, ''],
    ['첨두 발생', v.tpeak, '분', k ? `${b.name} ${v0.tpeak}분` + (v.tpeak < v0.tpeak ? ` · ${v0.tpeak - v.tpeak}분 빨라짐` : '') : '임계지속기간 강우 시작 기준', k && v.tpeak < v0.tpeak ? 'up' : ''],
    ['비홍수량', fmt(v.specific, 1), '㎥/s/㎢', `적정범위 ${lo}~${hi} ${inRange ? '이내' : '밖'}`, inRange ? '' : 'ng', inRange ? '' : 'ng'],
    ['통수능 수심', ch ? fmt(ch.depth, 3) : '-', 'm', ch ? `허용 ${fmt(ch.allow_depth)} m` + (ch.freeboard != null ? ` (여유고 ${fmt(ch.freeboard)})` : ` (${ch.criterion})`) : '', ''],
    ['통수능 판정', ch ? (ch.ok ? 'O.K' : 'N.G') : '-', '', ch ? (ch.depth == null ? ch.note : `Q/Qa = ${fmt(ch.ratio)} · ${ch.regime} Fr ${fmt(ch.froude)}`) : '', ch && !ch.ok ? 'ng' : '', ch ? (ch.ok ? 'ok' : 'ng') : ''],
  ];
  // 실무지침 p.146 Clark 제한조건 미충족은 계산을 멈추지 않고 경고로 보여 준다
  const w = r.warnings || [];
  $('#warnBox').hidden = !w.length;
  $('#warnBox').innerHTML = w.length ? `<b>⚠ 경고 ${w.length}건 (계산은 진행됨)</b><ul>${w.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
  $('#critCap').textContent = `지속기간 ${r.durations[0]}~1440분, ${r.dt}분 간격 · 첨두홍수량이 최대인 지속기간`;
  $('#kpis').innerHTML = kp.map(([lb, val, u, s, sc, vc]) =>
    `<div class="kpi"><span class="lb">${lb}</span><span class="v ${vc || ''}">${val}<small>${u}</small></span><span class="s ${sc}">${esc(s)}</span></div>`).join('');

  plotHydro(r, T, k);
  plotCrit(r, T, k);
  renderSection(ch);
  renderFreqTable(r, k);
  renderScenarios();
  renderCompare();
  if (S.gis) renderMap();
}

const LAYOUT = (o) => Object.assign({margin: {l: 48, r: 16, t: 8, b: 40}, font: FONT, paper_bgcolor: '#fff', plot_bgcolor: '#fff',
  showlegend: true, legend: {orientation: 'h', x: 1, xanchor: 'right', y: 1.12}, hovermode: 'x unified'}, o);
const AX = (title, o) => Object.assign({title: {text: title, font: {size: 11}}, gridcolor: '#EEF1F5', zeroline: false, linecolor: '#DDE3EA'}, o);

function plotHydro(r, T, k) {
  const Ts = String(T), h = r.hydro[Ts];
  let tmax = 0;
  h.q.forEach(q => { const m = Math.max(...q); q.forEach((x, i) => { if (x > m * 0.01) tmax = Math.max(tmax, h.t[i]); }); });
  tmax = Math.ceil((tmax + 60) / 60) * 60;
  const tr = r.points.map((p, i) => ({x: h.t, y: h.q[i], name: `${p.name} (${p.byT[Ts].dur}분)`, mode: 'lines',
    line: {color: color(i), width: i === k ? 3 : 1.8}, hovertemplate: '%{y:.3f} ㎥/s'}));
  const rain = r.rain[Ts][k];
  tr.push({x: rain.map((_, i) => (i + 1.5) * r.dt), y: rain, type: 'bar', name: `강우 (${r.points[k].name})`, yaxis: 'y2',
    marker: {color: 'rgba(141,179,226,.55)'}, width: r.dt * 0.8, hovertemplate: `%{y:.2f} mm/${r.dt}분`});
  const qmax = Math.max(...h.q.flat()), rmax = Math.max(...rain);
  Plotly.react('hydroPlot', tr, LAYOUT({
    xaxis: AX('시간 (분)', {range: [0, tmax]}),
    yaxis: AX('유량 (㎥/s)', {range: [0, qmax * 1.4]}),
    yaxis2: AX(`강우 (mm/${r.dt}분)`, {overlaying: 'y', side: 'right', range: [rmax * 4.2, 0], showgrid: false, nticks: 3}),
    margin: {l: 52, r: 52, t: 8, b: 40}, bargap: 0,
  }), {displayModeBar: false, responsive: true});
  $('#hydroCap').textContent = `지점별 임계지속기간 강우 · 총우량 ${fmt(r.points[k].byT[Ts].rain_total, 1)} mm`;
}

function plotCrit(r, T, k) {
  const Ts = String(T);
  const tr = [];
  r.points.forEach((p, i) => {
    tr.push({x: r.durations, y: p.crit_curve[Ts], name: p.name, mode: 'lines', line: {color: color(i), width: i === k ? 2.5 : 1.5},
      hovertemplate: '%{x}분 %{y:.2f} ㎥/s'});
    tr.push({x: [p.byT[Ts].dur], y: [p.byT[Ts].peak], mode: 'markers+text', showlegend: false, text: [p.byT[Ts].dur + '분'],
      textposition: 'top center', textfont: {color: color(i), size: 11}, marker: {color: color(i), size: 8}, hoverinfo: 'skip'});
  });
  Plotly.react('critPlot', tr, LAYOUT({xaxis: AX('지속기간 (분)', {range: [0, 720]}), yaxis: AX('첨두홍수량 (㎥/s)', {rangemode: 'tozero'})}),
    {displayModeBar: false, responsive: true});
  $('#critHead').textContent = `임계지속기간 검토 (${T}년)`;
  const p = r.points[k];
  const tc = p.tc_hr * 60, kk = p.k_hr * 60, tc0 = p.tc_raw_hr * 60;
  $('#clarkChecks').innerHTML = [
    [`Tc ≥ 1.03Δt (${fmt(1.03 * r.dt, 1)}분)`, r.ttac ? `T_tac = Tc ${fmt(tc0, 1)} + 10 = ${fmt(tc, 1)}분` : `Tc ${fmt(tc, 1)}분`, p.checks.tc],
    [`K ≥ 0.52Δt (${fmt(0.52 * r.dt, 1)}분)`, `K ${fmt(kk, 1)}분`, p.checks.k],
  ].map(([c, v, ok]) => `<div class="check"><span>${esc(p.name)} · 실무지침 Clark 제한조건 ${c}</span><span><b>${v}</b><span class="badge ${ok ? 'ok' : 'ng'}">${ok ? 'O.K' : 'N.G'}</span></span></div>`).join('')
    + `<div class="check"><span>유속 L/Tc</span><span><b>${fmt(p.velocity, 2)} m/s</b></span></div>`
    + (!p.checks.tc && !r.ttac ? `<div class="check" style="color:var(--primary)">→ 유역 탭의 '조정 도달시간 T_tac 적용'(실무지침 Ⅲ-4.2.2 다. 해설 (10)·(11))을 켜거나 계산간격을 줄이는 방법(해설 (3))이 지침의 대응입니다.</div>` : '')
    + (r.ttac ? `<div class="check"><span>조정 도달시간 T_tac = Tc + 10분 적용 (실무지침 Ⅲ-4.2.2 다. 해설 (10)·(11))</span></div>` : '');
}

function renderSection(ch) {
  const s = S.resultSection || S.section;
  const shape = {rect: '직사각형', trap: '사다리꼴', circ: '원형관'}[s.shape];
  $('#secSpec').textContent = s.shape === 'circ' ? `${shape} D ${s.diameter} m · n ${s.n} · S ${s.slope}`
    : `${shape} ${s.width} × ${s.height} m${s.shape === 'trap' ? ' · 1:' + s.side : ''} · n ${s.n} · S ${s.slope}`;
  if (!ch) { $('#secSvg').innerHTML = ''; $('#secStats').innerHTML = ''; return; }
  const H = s.shape === 'circ' ? s.diameter : s.height;
  const halfTop = s.shape === 'circ' ? s.diameter / 2 : s.width / 2 + (s.shape === 'trap' ? s.side * H : 0);
  const W = 240, Hp = 200, pad = 20;
  const sc = Math.min((W - 2 * pad) / (2 * halfTop), (Hp - 2 * pad) / H);
  const X = x => W / 2 + x * sc, Y = y => Hp - pad - y * sc;
  const halfAt = y => s.shape === 'circ' ? Math.sqrt(Math.max(0, (s.diameter / 2) ** 2 - (y - s.diameter / 2) ** 2))
    : s.width / 2 + (s.shape === 'trap' ? s.side * y : 0);
  let wall, water = '';
  if (s.shape === 'circ') {
    wall = `<circle cx="${X(0)}" cy="${Y(H / 2)}" r="${H / 2 * sc}" fill="none" stroke="#0F1B2D" stroke-width="3"/>`;
  } else {
    wall = `<polyline points="${X(-halfAt(H))},${Y(H)} ${X(-s.width / 2)},${Y(0)} ${X(s.width / 2)},${Y(0)} ${X(halfAt(H))},${Y(H)}" fill="none" stroke="#0F1B2D" stroke-width="3"/>`;
  }
  if (ch.depth) {
    const n = 40, pts = [];
    for (let i = 0; i <= n; i++) { const y = ch.depth * i / n; pts.push([X(halfAt(y)), Y(y)]); }
    const poly = [...pts, ...pts.slice().reverse().map(([x, y]) => [W - x, y])].map(p => p.join(',')).join(' ');
    water = `<polygon points="${poly}" fill="rgba(141,179,226,.45)"/>
      <line x1="${X(-halfAt(ch.depth))}" x2="${X(halfAt(ch.depth))}" y1="${Y(ch.depth)}" y2="${Y(ch.depth)}" stroke="#1F5FAE" stroke-width="2"/>
      <text x="${W / 2}" y="${Y(ch.depth) - 6}" text-anchor="middle" font-family="IBM Plex Mono" font-size="11" fill="#1F5FAE">h = ${fmt(ch.depth, 3)} m</text>`;
  }
  const ay = Y(ch.allow_depth);
  const allow = `<line x1="${pad / 2}" x2="${W - pad / 2}" y1="${ay}" y2="${ay}" stroke="#C0392B" stroke-dasharray="4 3"/>
    <text x="${pad / 2 + 2}" y="${ay - 5}" font-size="10" fill="#C0392B">허용 ${fmt(ch.allow_depth)} m</text>`;
  $('#secSvg').innerHTML = `<svg viewBox="0 0 ${W} ${Hp}" width="100%">${water}${wall}${allow}</svg>`;
  const rows = [
    ['설계홍수량 Q', `${fmt(ch.Q)} ㎥/s`], ['등류수심 h', ch.depth == null ? '월류' : `${fmt(ch.depth, 3)} m`],
    ['유속 V', `${fmt(ch.velocity)} m/s`], ['Froude 수', ch.froude == null ? '-' : `${fmt(ch.froude)} (${ch.regime})`],
    [ch.freeboard != null ? `여유고 (${ch.criterion})` : '허용 수심', ch.freeboard != null ? `${fmt(ch.freeboard)} m` : ch.criterion],
    ['허용수심 통수능 Qa', `${fmt(ch.capacity)} ㎥/s`], ['만수 통수능', `${fmt(ch.capacity_full)} ㎥/s`], ['Q / Qa', fmt(ch.ratio)],
  ];
  $('#secStats').innerHTML = rows.map(([a, b]) => `<div><span>${esc(a)}</span><b>${b}</b></div>`).join('');
}

function renderFreqTable(r, k) {
  const p = r.points[k], b = r.points[0];
  $('#freqCap').textContent = `${p.name} · 비홍수량 적정범위 ${r.range[0]}~${r.range[1]} ㎥/s/㎢ (실무지침 Ⅲ-4.2.2, 30·50년 빈도 기준)`;
  const head = '<tr><th>재현기간</th><th>첨두홍수량 (㎥/s)</th>' + (k ? `<th>${esc(b.name)} 대비</th>` : '') +
    '<th>임계지속기간</th><th>첨두 발생</th><th>유출총량 (㎥)</th><th>비홍수량</th><th>수심 (m)</th><th>판정</th></tr>';
  $('#freqTable').innerHTML = head + r.freqs.map(T => {
    const v = p.byT[T], ch = r.channel ? r.channel[p.name][T] : null;
    return `<tr class="${T === S.view.T ? 'sel' : ''}"><td>${T}년</td><td>${fmt(v.peak)}</td>` +
      (k ? `<td>${sgn(pct(v.peak, b.byT[T].peak))}</td>` : '') +
      `<td>${v.dur}분</td><td>${v.tpeak}분</td><td>${Math.round(v.volume).toLocaleString()}</td><td>${fmt(v.specific, 1)}</td>` +
      `<td>${ch ? fmt(ch.depth, 3) : '-'}</td><td>${ch ? `<span class="badge ${ch.ok ? 'ok' : 'ng'}">${ch.ok ? 'O.K' : 'N.G'}</span>` : '-'}</td></tr>`;
  }).join('');
}

// ---------------------------------------------------------------- 시나리오
function scRow(name, r, T, del) {
  const Ts = String(T), n = r.points.length, a = r.points[0].byT[Ts], z = r.points[n - 1].byT[Ts];
  if (!a) return `<tr><td>${esc(name)}</td><td colspan="7" style="text-align:left">${T}년 빈도 결과 없음</td><td>${del}</td></tr>`;
  const ch = r.channel ? r.channel[r.points[n - 1].name][Ts] : null;
  return `<tr><td>${esc(name)}</td><td>${fmt(a.peak)}</td><td>${fmt(z.peak)}</td><td>${n > 1 ? sgn(pct(z.peak, a.peak)) : '-'}</td>` +
    `<td>${z.dur}분</td><td>${ch ? fmt(ch.depth, 3) : '-'}</td><td>${ch ? fmt(ch.allow_depth) : '-'}</td>` +
    `<td>${ch ? `<span class="badge ${ch.ok ? 'ok' : 'ng'}">${ch.ok ? 'O.K' : 'N.G'}</span>` : '-'}</td><td>${del}</td></tr>`;
}

function renderScenarios() {
  const T = S.view.T;
  $('#scHead').textContent = `시나리오 비교 · ${T}년 빈도`;
  const head = '<tr><th>시나리오</th><th>Qp 첫 지점</th><th>Qp 마지막 지점</th><th>증가율</th><th>임계지속</th><th>수심 h</th><th>허용수심</th><th>판정</th><th></th></tr>';
  const rows = [scRow('현재 결과', S.result, T, '')].concat(S.scenarios.map((s, i) =>
    scRow(s.name, s.result, T, `<button class="del" data-i="${i}" title="시나리오 삭제">×</button>`)));
  $('#scTable').innerHTML = head + rows.join('');
  $('#scTable').querySelectorAll('.del').forEach(b => b.onclick = () => { S.scenarios.splice(Number(b.dataset.i), 1); renderScenarios(); });
  const all = [{name: '현재 결과', result: S.result}, ...S.scenarios].filter(s => s.result.points[0].byT[String(T)]);
  const names = all.map(s => s.name), Ts = String(T);
  Plotly.react('scPlot', [
    {x: names, y: all.map(s => s.result.points[0].byT[Ts].peak), type: 'bar', name: '첫 지점 (개발전)', marker: {color: COLORS[0]}, width: 0.28},
    {x: names, y: all.map(s => { const p = s.result.points; return p[p.length - 1].byT[Ts].peak; }), type: 'bar', name: '마지막 지점 (개발후)', marker: {color: COLORS[5]}, width: 0.28},
  ], LAYOUT({barmode: 'group', bargap: 0.4, yaxis: AX('첨두홍수량 (㎥/s)', {}), xaxis: AX('', {range: [-0.6, Math.max(names.length, 3) - 0.4]}),
    hovermode: 'closest', margin: {l: 52, r: 16, t: 28, b: 32}}), {displayModeBar: false, responsive: true});
  const SC = ['#D9782B', '#1F5FAE', '#2E7D46', '#9B6BB0', '#C9A227', '#7D8FA6', '#C0392B'];
  Plotly.react('scHydro', all.map((s, i) => {
    const pts = s.result.points, h = s.result.hydro[Ts], n = pts.length - 1;
    return {x: h.t, y: h.q[n], mode: 'lines', name: `${s.name} (${pts[n].byT[Ts].peak})`,
      line: {color: SC[i % SC.length], width: i ? 1.8 : 3, dash: i ? 'solid' : 'solid'}, hovertemplate: '%{y:.3f}'};
  }), LAYOUT({xaxis: AX('시간 (분) · 마지막 지점 수문곡선', {range: [0, 360]}), yaxis: AX('유량 (㎥/s)', {rangemode: 'tozero'}),
    margin: {l: 52, r: 16, t: 28, b: 40}}), {displayModeBar: false, responsive: true});
}

// ---------------------------------------------------------------- 지도
// 두 가지 지도: 카카오맵(JavaScript 키 + 사이트 도메인 등록 필요, 스카이뷰 위성) / 오픈 지도(Leaflet, 키 없음)
// 같은 그리기 함수(polygon·bubble·fit)를 지도마다 따로 구현한 '어댑터'로 쓴다.

function leafletBases() {
  return {
    'OpenStreetMap': L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> 기여자'}),
    '밝은 지도 (CARTO)': L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png', {maxZoom: 20, subdomains: 'abcd',
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> 기여자 &copy; <a href="https://carto.com/attributions" target="_blank">CARTO</a>'}),
    // EOX Sentinel-2 cloudless 2025: 해상도 10 m, 비상업(교육) 사용 CC BY-NC-SA 4.0, 출처 표시 필수 (cloudless.eox.at/documentation/license)
    '위성 (Sentinel-2, 10 m)': L.tileLayer('https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/g/{z}/{y}/{x}.jpg',
      {maxZoom: 19, maxNativeZoom: 16, attribution: '<a href="https://cloudless.eox.at" target="_blank">EOxCloudless</a> by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2025)'}),
  };
}

function leafletAdapter(el) {
  const map = L.map(el, {scrollWheelZoom: false}).setView([36.3, 127.8], 7);
  const group = L.layerGroup().addTo(map);
  const bases = leafletBases();
  Object.values(bases)[0].addTo(map);
  L.control.layers(bases, null, {position: 'topright'}).addTo(map);
  return {
    clear: () => group.clearLayers(),
    polygon: (coords, st, tip) => L.polygon(coords, st.dash
      ? {color: st.color, weight: st.weight, dashArray: '6 4', fill: false}
      : {color: st.color, weight: st.weight, fillColor: st.color, fillOpacity: st.fill})
      .bindTooltip(tip, {sticky: true}).addTo(group),
    bubble: (ll, rings, html) => {
      rings.forEach(([r, c]) => L.circleMarker(ll, {radius: r, color: c, weight: 2, fillColor: c, fillOpacity: 0.18}).addTo(group));
      L.marker(ll, {opacity: 0, interactive: false}).bindTooltip(html, {permanent: true, direction: 'right', offset: [24, 0]}).addTo(group);
    },
    fit: pts => map.fitBounds(pts, {padding: [30, 30], maxZoom: 18}),
    relayout: () => map.invalidateSize(),
  };
}

function kakaoAdapter(el) {
  const k = kakao.maps;
  const map = new k.Map(el, {center: new k.LatLng(36.3, 127.8), level: 12});
  map.setMapTypeId(k.MapTypeId.HYBRID);                         // 스카이뷰 + 지명·도로
  map.addControl(new k.MapTypeControl(), k.ControlPosition.TOPRIGHT);
  map.addControl(new k.ZoomControl(), k.ControlPosition.RIGHT);
  let objs = [];
  const LL = c => new k.LatLng(c[0], c[1]);
  return {
    clear: () => { objs.forEach(o => o.setMap(null)); objs = []; },
    polygon: (coords, st, tip) => {
      const pg = new k.Polygon({map, path: coords.map(LL), strokeWeight: st.weight + 0.5, strokeColor: st.dash ? '#FFFFFF' : st.color,
        strokeOpacity: 1, strokeStyle: st.dash ? 'dash' : 'solid', fillColor: st.color, fillOpacity: st.dash ? 0 : st.fill + 0.08});
      objs.push(pg);
    },
    bubble: (ll, rings, html) => {
      const box = document.createElement('div');
      box.className = 'kbub';
      box.innerHTML = rings.map(([r, c]) =>
        `<i style="width:${2 * r}px;height:${2 * r}px;left:${-r}px;top:${-r}px;border-color:${c};background:${c}2e"></i>`).join('')
        + `<div class="map-tag" style="left:${(rings[0] ? rings[0][0] : 10) + 8}px">${html.replace(/^<div class="map-tag">|<\/div>$/g, '')}</div>`;
      objs.push(new k.CustomOverlay({map, position: LL(ll), content: box, xAnchor: 0, yAnchor: 0, zIndex: 3}));
    },
    fit: pts => { const b = new k.LatLngBounds(); pts.forEach(p => b.extend(LL(p))); map.setBounds(b, 30, 30, 30, 30); },
    relayout: () => map.relayout(),
  };
}

// 카카오 SDK 를 키로 한 번만 불러온다 (autoload=false + kakao.maps.load)
let kakaoLoading = null;
function loadKakao(key) {
  if (window.kakao && kakao.maps && kakao.maps.Map) return Promise.resolve();
  if (kakaoLoading) return kakaoLoading;
  kakaoLoading = new Promise((ok, fail) => {
    const s = document.createElement('script');
    s.src = `https://dapi.kakao.com/v2/maps/sdk.js?appkey=${encodeURIComponent(key)}&autoload=false`;
    const t = setTimeout(() => fail(new Error('응답 없음')), 10000);
    s.onload = () => {
      if (!(window.kakao && kakao.maps && kakao.maps.load)) { clearTimeout(t); fail(new Error('SDK 를 받지 못함')); return; }
      kakao.maps.load(() => { clearTimeout(t); ok(); });
    };
    s.onerror = () => { clearTimeout(t); fail(new Error('SDK 요청 실패')); };
    document.head.appendChild(s);
  }).catch(e => { kakaoLoading = null; throw e; });
  return kakaoLoading;
}

const useKakao = () => S.mapEngine === 'kakao' && !!S.kakaoKey;

async function renderMap(fit = false) {
  const want = useKakao() ? 'kakao' : 'leaflet';
  $('#map').hidden = want !== 'leaflet';
  $('#kmap').hidden = want !== 'kakao';
  if (S.mapKind !== want || !S.mapA) {
    try {
      if (want === 'kakao') {
        await loadKakao(S.kakaoKey);
        S.kmapA = S.kmapA || kakaoAdapter($('#kmap'));
        S.mapA = S.kmapA;
      } else {
        if (typeof L === 'undefined') { $('#map').textContent = '지도 라이브러리를 불러오지 못했습니다.'; return; }
        S.lmapA = S.lmapA || leafletAdapter($('#map'));
        S.mapA = S.lmapA;
      }
      S.mapKind = want;
    } catch (e) {
      $('#mapCap').innerHTML = `<span style="color:var(--ng)">카카오맵을 불러오지 못했습니다 (${esc(e.message)}) - JavaScript 키와 사이트 도메인 등록(${esc(location.origin)})을 확인하세요. 오픈 지도로 표시합니다.</span>`;
      S.mapEngine = 'open'; $('#mapEngine').value = 'open';
      return renderMap(true);
    }
  }
  setTimeout(() => { S.mapA.relayout(); drawMarkers(); if (S.gis && (fit || S.mapKind !== S.fitKind)) { fitGis(); S.fitKind = S.mapKind; } }, 0);
}

// 지점 위치 = 그 지점에 연결한 유역 경계(가장 큰 폴리곤)의 중심
function pointLoc(k) {
  const polys = basinPolys(k);
  if (!polys.length) return null;
  return polys.reduce((a, p) => p.area_m2 > a.area_m2 ? p : a).center;
}

function drawMarkers() {
  if (!S.mapA) return;
  const r = S.result, Ts = String(S.view.T);
  $('#mapHead').textContent = r ? `사업·유역 경계 · ${S.view.T}년 첨두홍수량` : '사업·유역 경계';
  S.mapA.clear();
  drawGis();
  if (!r) return;
  const qmax = Math.max(...r.points.map(p => p.byT[Ts].peak), 1e-9);
  const groups = {};
  r.points.forEach((p, k) => {
    const ll = pointLoc(k);
    if (!ll) return;
    const key = ll.join(',');
    (groups[key] = groups[key] || {ll, items: []}).items.push([p, k]);
  });
  Object.values(groups).forEach(({ll, items}) => {
    const rings = items.slice().sort((a, b) => b[0].byT[Ts].peak - a[0].byT[Ts].peak)
      .map(([p, k]) => [Math.round(10 + 18 * Math.sqrt(p.byT[Ts].peak / qmax)), color(k)]);
    const lines = items.map(([p]) => {
      const v = p.byT[Ts], ch = r.channel ? r.channel[p.name][Ts] : null;
      return `<b>${esc(p.name)}</b><span>${fmt(p.area, 4)} ㎢ · ${fmt(v.peak)} ㎥/s · ${v.dur}분${ch ? ' · 수로 ' + (ch.ok ? 'O.K' : 'N.G') : ''}</span>`;
    }).join('');
    S.mapA.bubble(ll, rings, `<div class="map-tag">${lines}</div>`);
  });
}

// 지도 카드 위치: 결과가 있으면 결과 화면 안, 없고 도면만 있으면 빈 화면 아래
function placeMap() {
  const card = $('#mapCard');
  if (S.result) $('#mapSlot').after(card);
  else $('#preMapSlot').appendChild(card);
  card.hidden = !S.gis;                                   // 지도는 도면을 올렸을 때만
  if (S.gis) $('#mapCap').textContent = `${S.gis.crs} → WGS84 · 원 = 첨두홍수량 (유역 경계 중심) · `
    + (useKakao() ? '카카오맵 (오른쪽 위에서 지도·스카이뷰 전환)' : '배경 지도는 오른쪽 위에서 바꿀 수 있음');
  if (!card.hidden) renderMap(true);
}

// ---------------------------------------------------------------- 도면 (DXF·SHP)
const USE_LABEL = {none: '사용 안 함', project: '사업경계', all: '유역 → 모든 지점'};

function basinPolys(k) {
  if (!S.gis) return [];
  return S.gis.layers.filter(l => S.gisUse[l.name] === 'all' || S.gisUse[l.name] === 'pt:' + k).flatMap(l => l.polygons);
}

function drawGis() {
  if (!S.gis || !S.mapA) return;
  S.gis.layers.forEach(l => {
    const use = S.gisUse[l.name] || 'none';
    if (use === 'none') return;
    const k = use.startsWith('pt:') ? Number(use.slice(3)) : S.case.points.length - 1;
    const st = use === 'project' ? {color: '#0F1B2D', weight: 2.5, dash: true} : {color: color(k), weight: 2, fill: 0.12};
    l.polygons.forEach(p => S.mapA.polygon(p.coords, st,
      `${esc(l.name)} · ${p.area_m2.toLocaleString(undefined, {maximumFractionDigits: 1})} ㎡`));
  });
}

function fitGis() {
  const pts = S.gis.layers.filter(l => (S.gisUse[l.name] || 'none') !== 'none').flatMap(l => l.polygons.flatMap(p => p.coords));
  if (pts.length && S.mapA) S.mapA.fit(pts);
}

// 레이어 이름으로 용도 추정 (사용자가 바꿀 수 있음): '사업'·'구역'·'bound' -> 사업경계,
// '개발전'·'개발중'·'개발후' -> 그 이름의 지점, 그 밖의 닫힌 폴리곤 -> 유역(모든 지점)
function guessUse(layers) {
  const use = {};
  const pts = S.case.points;
  layers.forEach(l => {
    const stage = ['개발전', '개발중', '개발후'].find(s => l.name.includes(s));
    const k = stage ? pts.findIndex(p => p.name.includes(stage)) : -1;
    if (!l.polygons.length) use[l.name] = 'none';
    else if (/사업|구역|bound/i.test(l.name)) use[l.name] = 'project';
    else if (k >= 0) use[l.name] = 'pt:' + k;
    else use[l.name] = 'all';
  });
  return use;
}

// 지점의 유역 경계: 그 지점에 연결된 폴리곤, 없으면 가까운 다음(없으면 이전) 지점 경계를 쓰고 shared 표시
function stagePolys(k) {
  const own = basinPolys(k);
  if (own.length) return {polys: own, shared: false};
  const n = S.case.points.length;
  for (const j of [...Array(n).keys()].filter(j => j > k).concat([...Array(k).keys()].reverse())) {
    const p = basinPolys(j);
    if (p.length) return {polys: p, shared: true};
  }
  return {polys: [], shared: false};
}

async function runWamis() {
  const msg = $('#wamisMsg');
  const pts = S.case.points;
  msg.textContent = 'WAMIS 중첩 중…';
  const done = [];
  try {
    for (const [k, p] of pts.entries()) {
      const {polys, shared} = stagePolys(k);
      if (!polys.length) continue;
      if (S.lc[k] && S.lc[k].source === 'plan') { done.push(`${p.name} 개발 계획 토지이용 유지`); continue; }
      const j = await api('/api/wamis/overlay', {polygons: polys.map(q => q.coords)});
      const byL2 = {};
      j.rows.forEach(r => { (byL2[r.l2] = byL2[r.l2] || {l2: r.l2, A: 0, B: 0, C: 0, D: 0})[r.hg] += r.area; });
      const tot = j.rows.reduce((s, r) => s + r.area, 0) || 1;
      const soil = Object.fromEntries(SOILS.map(g => [g, j.rows.filter(r => r.hg === g).reduce((s, r) => s + r.area, 0) / tot * 100]));
      S.lc[k] = j.in_range
        ? {rows: Object.values(byL2), soil, source: 'wamis', cover: j.cover, file: j.file, area: j.area, shared}
        : {rows: [], soil: {A: 0, B: 0, C: 0, D: 100}, source: 'manual', cover: j.cover, file: j.file, area: j.area, shared};
      done.push(`${p.name} ${j.in_range ? '덮음 ' + j.cover.toFixed(1) + ' %' : 'WAMIS 자료 범위 밖(' + j.cover.toFixed(1) + ' %) → 직접 입력'}${shared ? ' (다른 단계 경계)' : ''}`);
    }
    msg.textContent = done.length ? done.join(' · ') + ' — 유역 탭 지점 카드에서 표를 확인·수정하고 CN 계산을 누르세요' : '유역 경계가 연결된 지점이 없습니다.';
    renderBasin();
  } catch (e) { msg.innerHTML = `<span style="color:var(--ng)">${esc(e.message)}</span>`; }
}

function renderGis() {
  const g = S.gis;
  $('#gisLayersBox').hidden = $('#gisFillBox').hidden = !g;
  if (!g) return;
  const pts = S.case.points;
  const opts = [['none', USE_LABEL.none], ['project', USE_LABEL.project], ['all', USE_LABEL.all],
    ...pts.map((p, k) => ['pt:' + k, '유역 → ' + p.name])];
  $('#gisLayers').innerHTML = g.layers.map((l, i) => {
    const a = l.polygons.reduce((s, p) => s + p.area_m2, 0);
    const info = l.polygons.length ? `폴리곤 ${l.polygons.length} · ${a.toLocaleString(undefined, {maximumFractionDigits: 1})} ㎡` : '닫힌 폴리라인 없음';
    return `<div class="glayer"><div><b title="${esc(l.name)}">${esc(l.name)}</b><span>${info}${l.open ? ` · 열린 선 ${l.open}` : ''}</span></div>
      <select data-i="${i}" ${l.polygons.length ? '' : 'disabled'}>${opts.map(([v, t]) =>
        `<option value="${v}" ${S.gisUse[l.name] === v ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></div>`;
  }).join('');
  $('#gisLayers').querySelectorAll('select').forEach(sel => sel.onchange = () => {
    S.gisUse[g.layers[Number(sel.dataset.i)].name] = sel.value;
    renderGis();
    drawMarkers();
  });
  $('#gisFillList').textContent = pts.map((p, k) => {
    const a = stagePolys(k).polys.reduce((s, q) => s + q.area_m2, 0);
    return a ? `${p.name}: ${(a / 1e6).toFixed(6)} ㎢ (현재 입력 ${p.area})` : `${p.name}: 연결된 유역 없음`;
  }).join('\n');
  $('#btnGisFill').disabled = $('#btnWamis').disabled = !pts.some((_, k) => stagePolys(k).polys.length);
}

async function loadGis(file) {
  $('#gisName').textContent = file.name;
  $('#gisMsg').textContent = '읽는 중…';
  const fd = new FormData();
  fd.append('file', file);
  fd.append('epsg', $('#gisCrs').value);
  try {
    const r = await fetch('/api/gis', {method: 'POST', body: fd});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || '서버 오류 ' + r.status);
    S.gis = j; S.gisUse = guessUse(j.layers); S.gisFile = file;
    if (!S.result) $('#empty h2').textContent = '도면을 올렸습니다 · 면적·피복·CN·강우를 확인하고 HEC-1 을 실행하세요';
    $('#gisMsg').innerHTML = `${esc(j.crs)} → 지도 좌표(WGS84)` + (j.warn ? `<br><span style="color:var(--ng)">${esc(j.warn)}</span>` : '');
    renderGis(); placeMap(); fitGis();
  } catch (e) {
    $('#gisMsg').innerHTML = `<span style="color:var(--ng)">${esc(e.message)}</span>`;
  }
}

async function initGis() {
  const cfg = await api('/api/config');
  let saved = '';
  try { saved = localStorage.getItem('kakaoKey') || ''; } catch (e) { /* 저장소 막힘 */ }
  S.kakaoKey = cfg.kakao_js_key || saved;
  $('#kakaoKey').value = cfg.kakao_js_key ? '' : saved;
  $('#kakaoKey').placeholder = cfg.kakao_js_key ? '서버에 설정된 키 사용 중' : '카카오 JavaScript 키 (없으면 오픈 지도)';
  const syncEngine = () => {
    $('#mapEngine').querySelector('[value=kakao]').disabled = !S.kakaoKey;
    if (!S.kakaoKey) S.mapEngine = 'open';
    $('#mapEngine').value = S.mapEngine;
  };
  syncEngine();
  $('#kakaoKey').onchange = e => {
    const v = e.target.value.trim();
    try { localStorage.setItem('kakaoKey', v); } catch (er) { /* 저장소 막힘 */ }
    S.kakaoKey = v || cfg.kakao_js_key || '';
    if (S.kakaoKey) S.mapEngine = 'kakao';
    syncEngine(); placeMap();
  };
  $('#mapEngine').onchange = e => { S.mapEngine = e.target.value; placeMap(); };
  const crs = await api('/api/gis/crs');
  let savedCrs = '5187';                         // 기본 = 동부원점 (시연 도면), 마지막 선택을 기억
  try { savedCrs = localStorage.getItem('gisCrs') || '5187'; } catch (er) { /* 저장소 막힘 */ }
  if (!crs[savedCrs]) savedCrs = '5187';
  $('#gisCrs').innerHTML = Object.entries(crs).map(([k, v]) => `<option value="${k}" ${k === savedCrs ? 'selected' : ''}>${v}</option>`).join('');
  $('#gisCrs').onchange = () => {
    try { localStorage.setItem('gisCrs', $('#gisCrs').value); } catch (er) { /* 저장소 막힘 */ } if (S.gisFile && S.gisFile.name.toLowerCase().endsWith('.dxf')) loadGis(S.gisFile); };
  $('#gisFile').onchange = e => e.target.files[0] && loadGis(e.target.files[0]);
  const drop = $('#gisDrop');
  drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
  drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); e.dataTransfer.files[0] && loadGis(e.dataTransfer.files[0]); };
  $('#btnWamis').onclick = runWamis;
  const st = await api('/api/wamis/status');
  if (!st.available) $('#wamisMsg').textContent = 'WAMIS 자료 폴더가 없습니다 (wamis_dir.txt) — 지점 카드에서 토양군·피복을 직접 입력할 수 있습니다.';
  $('#btnDemoGis').onclick = async () => {
    const b = await fetch('/api/demo/boundary').then(r => r.blob());
    $('#gisCrs').value = '5187';
    loadGis(new File([b], 'demo_daegu.dxf'));
  };
  $('#btnGisFill').onclick = () => {
    const done = [];
    S.case.points.forEach((p, k) => {
      const a = stagePolys(k).polys.reduce((s, q) => s + q.area_m2, 0);
      if (a) { p.area = Number((a / 1e6).toFixed(6)); done.push(`${p.name} ${p.area}`); }
    });
    renderBasin(); renderGis(); dirty();
    $('#gisMsg').textContent = `면적을 넣었습니다: ${done.join(', ')} ㎢ — HEC-1 을 다시 실행하세요`;
  };
}

$('#btnSave').onclick = () => {
  if (!S.result) return;
  const name = $('#scName').value.trim() || `시나리오 ${S.scenarios.length + 1}`;
  S.scenarios.push({name, case: clone(S.resultCase), section: clone(S.resultSection), result: clone(S.result)});
  $('#scName').value = '';
  renderScenarios();
  status('ok', `"${name}" 저장 · 입력을 바꿔 다시 실행하면 비교 표에 나란히 표시됩니다`);
};

$('#btnRun').onclick = run;
$('#btnVal').onclick = () => showValidation(!S.valOn);
initDemo().catch(() => {});
$('#btnExample').onclick = loadExample;
loadExample().catch(e => status('err', '예제를 불러오지 못했습니다: ' + e.message)).then(initAuto);
initGis().catch(e => { $('#gisMsg').textContent = '좌표계 목록을 불러오지 못했습니다: ' + e.message; });

// ---------------------------------------------------------------- 강우 자동 입력 (지역빈도 강우강도식·Huff)
const STATION_EXTRA = {'포항': '포항은 과업(금회 산정) 확률강우량 대비 10~15 % 작게 나타납니다 (50년, 10~1440분 비교).'};

function applyStation(name) {
  const st = S.regional[name];
  const c = S.case;
  const periods = Object.keys(st['계수']).map(Number);
  const rows = {};
  periods.forEach(T => {
    const k = st['계수'][T];
    rows[T] = k.poly ? {short: [...k.poly]} : k.short ? {short: [...k.short], long: [...k.long]} : {short: [...k.abn]};
  });
  c.idf = {kind: st['채택'].startsWith('poly') ? 'poly' : 'general', split: st['구분기간'] || null, rows};
  c.freqs = c.freqs.filter(T => periods.includes(T));
  if (!c.freqs.length) c.freqs = periods;
  if (!c.freqs.includes(c.base)) c.base = c.freqs.includes(50) ? 50 : c.freqs[c.freqs.length - 1];
  c.huff = {quartile: S.regional._설명['Huff 기본 분위'] || 3, coeffs: [1, 2, 3, 4].map(q => [...st.Huff[q]])};
  const note = $('#stationNote');
  note.innerHTML = `<b>${esc(name)}</b> 지역빈도 (지역구분 ${st['지역구분']}) · 강우강도식 자동 선택: ${esc(st['채택 이름'])} · Huff ${c.huff.quartile}분위<br>`
    + esc(S.regional._설명['안내']) + (STATION_EXTRA[name] ? '<br>' + esc(STATION_EXTRA[name]) : '');
  note.hidden = false;
  renderRain(); dirty();
  status('ok', `${name} 지역빈도 강우를 넣었습니다 — HEC-1 을 실행하세요`);
}

async function initAuto() {
  [S.regional, S.cnTable] = await Promise.all([api('/api/regional'), api('/api/cn/table')]);
  const sel = $('#stationSel');
  Object.keys(S.regional).filter(k => !k.startsWith('_')).forEach(n => {
    const o = document.createElement('option');
    o.value = n;
    o.textContent = `${n} (지역빈도 · ${S.regional[n]['채택 이름']})`;
    sel.appendChild(o);
  });
  sel.onchange = () => {
    if (sel.value) applyStation(sel.value);
    else { $('#stationNote').hidden = true; status('idle', '직접 입력: 강우강도식 계수와 Huff 계수를 금회 산정값으로 넣으세요'); taskRainOption(); }
  };
  renderBasin();
}

// ---------------------------------------------------------------- 시연 사례 (실제 과업 자료, 로컬 설정 파일) · 과업 비교
// 서버의 demo_dir.txt 가 가리키는 시연사례.json 이 있을 때만 메뉴가 보인다. 과업명·발주처·지번은 파일에도 화면에도 없다.
async function initDemo() {
  const st = await api('/api/demo/status');
  if (!st.available) return;
  const sel = $('#demoSel');
  st.basins.forEach(b => { const o = document.createElement('option'); o.value = b; o.textContent = `${st.title} · ${b}`; sel.appendChild(o); });
  sel.hidden = false;
  S.demoInfo = st;
  if (S.case) renderBasin();
  sel.onchange = () => sel.value && loadDemo(sel.value).catch(e => status('err', '시연 사례를 불러오지 못했습니다: ' + e.message));
}

async function loadDemo(basin) {
  const d = await api('/api/demo/case?basin=' + encodeURIComponent(basin));
  if (!S.section) S.section = (await api('/api/example')).section;
  if (S.valOn) await showValidation(false);
  S.case = d.case; S.lc = d.lc; S.result = null; S.scenarios = [];
  S.gis = d.gis; S.gisUse = guessUse(d.gis.layers); S.gisFile = null;
  S.demo = {title: d.title, basin, ref: d.reference, note: d.note};
  $('#gisName').textContent = `${d.title} · ${basin} 경계`;
  $('#gisMsg').textContent = `${d.gis.crs} → 지도 좌표(WGS84)`;
  $('#stationSel').value = d.station;
  applyStation(d.station);
  $('#dash').hidden = true; $('#empty').hidden = false;
  $('#empty h2').textContent = `${d.title} · ${basin}이 준비되어 있습니다`;
  renderBasin(); renderChan(); renderGis(); placeMap();
  $('#btnSave').disabled = true;
  status('ok', `${d.title} · ${basin} 준비됨 (대구 지역빈도 · WAMIS 피복·토양 · 과업 토지이용계획) — HEC-1 실행을 누르세요`);
}

function renderCompare() {
  const card = $('#cmpCard');
  const dm = S.resultDemo, r = S.result;
  card.hidden = !dm;
  if (!dm) return;
  const T = S.view.T, Ts = String(T), ref = dm.ref.by_freq[Ts];
  $('#cmpHead').textContent = `과업 비교 · ${dm.title} · ${dm.basin} · ${T}년`;
  if (!ref) { $('#cmpTable').innerHTML = `<tr><td>과업 결과에 ${T}년 빈도가 없습니다</td></tr>`; return; }
  $('#cmpCap').textContent = `과업 = 보고서 결과 (금회 산정 강우·과업 CN) · 앱 = 대구 지역빈도 강우·WAMIS 토양군 · Δt ${dm.ref.dt}분`;
  const err = (a, b) => b ? (a - b) / b * 100 : null;
  const rows = r.points.map((p, k) => {
    const v = p.byT[Ts], q0 = ref.peak[k], [lo, hi] = ref.tie[k];
    const e = err(v.peak, q0), okDur = v.dur >= lo && v.dur <= hi;
    return `<tr><td>${esc(p.name)}</td><td>${fmt(dm.ref.cn[k])}</td><td>${fmt(S.resultCase.points[k].cn)}</td>
      <td>${fmt(q0)}</td><td>${fmt(v.peak)}</td><td class="${e != null && Math.abs(e) > 20 ? 'ng' : ''}">${sgn(e)}</td>
      <td>${lo === hi ? lo : lo + '~' + hi}분</td><td>${v.dur}분</td><td>${okDur ? '<span class="badge ok">안</span>' : '<span class="badge ng">밖</span>'}</td></tr>`;
  });
  const n = r.points.length - 1;
  const incRef = err(ref.peak[n], ref.peak[0]), incApp = err(r.points[n].byT[Ts].peak, r.points[0].byT[Ts].peak);
  const dir = Math.abs(incRef) < 5 ? '변화 미미 (방향 판정 제외)' : ((incRef > 0) === (incApp > 0) ? '방향 일치' : '방향 반대');
  const dif = incRef != null && incApp != null ? (incApp - incRef >= 0 ? '+' : '') + (incApp - incRef).toFixed(1) + '%p' : '-';
  $('#cmpTable').innerHTML = '<tr><th>지점</th><th>과업 CN</th><th>앱 CN</th><th>과업 첨두 (㎥/s)</th><th>앱 첨두 (㎥/s)</th><th>차이</th>'
    + '<th>과업 임계지속기간</th><th>앱 임계지속기간</th><th>동률 범위</th></tr>' + rows.join('')
    + `<tr class="sub"><td>증가율 (${esc(r.points[n].name)} / ${esc(r.points[0].name)})</td><td></td><td></td><td>${sgn(incRef)}</td><td>${sgn(incApp)}</td>`
    + `<td>${dif}</td><td colspan="3" class="l">${dir}</td></tr>`;
  $('#cmpFoot').textContent = '과업 값은 로컬 설정 파일(시연사례.json)에서 읽음 · 첨두는 소수 2자리 보고서 값끼리 비교 · '
    + '참고 기준: 개발후 첨두 ±20 %, 증가율 방향 일치 · 시험·규칙에 쓰지 않은 추가 시연 1건 (검증 통계 제외)'
    + (JSON.stringify(S.case) === JSON.stringify(S.resultCase) ? '' : ' · 입력을 바꾼 뒤 아직 실행하지 않았습니다');
}

// ---------------------------------------------------------------- 검증 결과 (validation/summary_anon.csv)
async function showValidation(on) {
  S.valOn = on;
  $('#btnVal').textContent = on ? '← 계산 화면' : '검증 결과';
  $('#valView').hidden = !on;
  if (!on) {
    $('#dash').hidden = !S.result; $('#empty').hidden = !!S.result;
    placeMap();
    return;
  }
  $('#dash').hidden = $('#empty').hidden = $('#mapCard').hidden = true;
  if (!S.val) S.val = await api('/api/validation').catch(e => ({error: e.message}));
  if (S.val.error) { $('#valCards').innerHTML = `<div class="kpi"><span class="s ng">${esc(S.val.error)}</span></div>`; return; }
  renderValidation(S.val);
}

function renderValidation(V) {
  const num = x => x === '' || x == null ? null : Number(x);
  const rows = V.rows.map(r => Object.assign({}, r, {err: num(r.after_peak_err_pct), lab: `${r.case}-${r.basin_no}`}));
  const test = rows.filter(r => r.group === '시험'), out = rows.filter(r => r.group !== '시험');
  const caseJudge = rs => {
    const by = {};
    rs.forEach(r => (by[r.case] = by[r.case] || []).push(r.judge));
    return Object.fromEntries(Object.entries(by).map(([c, js]) => [c, js.every(j => j === '제외') ? '제외'
      : js.every(j => j === '합격' || j === '제외') ? '합격' : '불합격']));
  };
  const median = a => { const b = a.slice().sort((x, y) => x - y); return b.length ? (b.length % 2 ? b[(b.length - 1) / 2] : (b[b.length / 2 - 1] + b[b.length / 2]) / 2) : null; };
  const cnt = (a, f) => a.filter(f).length;
  const card = stage => {
    const rs = test.filter(r => r.stage === stage), run = rs.filter(r => r.judge !== '제외');
    const cj = Object.values(caseJudge(rs)), errs = run.map(r => Math.abs(r.err));
    return `<div class="kpi"><span class="lb">${stage} · ${stage === '1단계' ? '과업 강우 + 앱 규칙 (Tc·R·CN)' : '지역빈도 강우 + WAMIS 토양·피복'}</span>
      <span class="v">${cnt(run, r => r.judge === '합격')}<small>/ ${run.length} 유역 합격</small></span>
      <span class="s">사례 단위 <b>${cnt(cj, j => j === '합격')} / ${cnt(cj, j => j !== '제외')}</b> 합격 · 제외 ${rs.length - run.length} 유역</span>
      <span class="s">|개발후 첨두 오차| 중앙값 <b>${fmt(median(errs), 1)} %</b> · 최대 ${fmt(Math.max(...errs), 1)} %</span>
      <span class="s">증가율 방향 일치 ${cnt(run, r => r.direction === '일치')} · 반대 ${cnt(run, r => r.direction === '반대')} · 변화 미미 ${cnt(run, r => r.direction.startsWith('변화'))}
        · 임계지속기간 동률 범위 안 ${cnt(run, r => r.crit_dur_in_tie_range === 'Y')} / ${run.length}</span></div>`;
  };
  const xs = out.filter(r => r.judge !== '제외');
  $('#valCards').innerHTML = card('1단계') + card('2단계') +
    `<div class="kpi"><span class="lb">범위 밖 시험 (통계 제외)</span>
      <span class="v">${new Set(xs.filter(r => r.judge === '합격').map(r => r.lab)).size}<small>/ ${new Set(xs.map(r => r.lab)).size} 유역 합격 (1·2단계 ${cnt(xs, r => r.judge === '합격')} / ${xs.length})</small></span>
      <span class="s">${[...new Set(out.map(r => r.case))].join(', ')} · 개발후 첨두 오차 ${xs.map(r => sgn(r.err)).join(' ')}</span>
      <span class="s">시험 ${new Set(test.map(r => r.case)).size}건 ${new Set(test.map(r => r.lab)).size}개 유역 · 판정 기준은 결과를 보기 전에 정해 기록</span></div>`;
  // 막대: 사례-유역별, 단계별
  const labs = [...new Set(rows.map(r => r.lab))];
  const tr = ['1단계', '2단계'].map((stage, i) => {
    const m = Object.fromEntries(rows.filter(r => r.stage === stage && r.err != null).map(r => [r.lab, r]));
    return {x: labs, y: labs.map(l => m[l] ? m[l].err : null), type: 'bar', name: stage,
      marker: {color: labs.map(l => m[l] && m[l].judge === '불합격' ? '#C0392B' : (i ? COLORS[5] : COLORS[1]))},
      customdata: labs.map(l => m[l] ? [m[l].station, m[l].judge, m[l].direction] : ['', '', '']),
      hovertemplate: `${stage} %{x} (%{customdata[0]}) %{y:.1f} %% · %{customdata[1]} · 방향 %{customdata[2]}<extra></extra>`};
  });
  const line = y => ({type: 'line', xref: 'paper', x0: 0, x1: 1, y0: y, y1: y, line: {color: '#C0392B', dash: 'dash', width: 1}});
  Plotly.react('valPlot', tr, LAYOUT({barmode: 'group', hovermode: 'closest', shapes: [line(20), line(-20)],
    xaxis: AX('사례-유역 (불합격 = 빨강, 빈 칸 = 2단계 제외, X = 범위 밖 시험)', {tickangle: -45}), yaxis: AX('개발후 첨두 오차 (%)', {zeroline: true}),
    margin: {l: 52, r: 16, t: 28, b: 80}}), {displayModeBar: false, responsive: true});
  // 사례 단위
  const c1 = caseJudge(rows.filter(r => r.stage === '1단계')), c2 = caseJudge(rows.filter(r => r.stage === '2단계'));
  const badge = j => j === '합격' ? '<span class="badge ok">합격</span>' : j === '불합격' ? '<span class="badge ng">불합격</span>' : '<span class="cap">제외</span>';
  $('#valCases').innerHTML = '<tr><th>사례</th><th class="l">관측소</th><th>유역</th><th>1단계</th><th>2단계</th></tr>' + Object.keys(c1).map(c => {
    const r0 = rows.find(r => r.case === c);
    return `<tr><td>${c}${r0.group === '시험' ? '' : ' (범위 밖)'}</td><td class="l">${esc(r0.station)}</td><td>${new Set(rows.filter(r => r.case === c).map(r => r.lab)).size}</td><td>${badge(c1[c])}</td><td>${badge(c2[c])}</td></tr>`;
  }).join('');
  const fails = rows.filter(r => r.judge === '불합격');
  const exc = {};
  rows.filter(r => r.judge === '제외').forEach(r => { const k = `${r.case}|${r.stage}|${r.reason}`; (exc[k] = exc[k] || []).push(r.basin_no); });
  $('#valFails').innerHTML = '<tr><th>사례-유역</th><th>단계</th><th>판정</th><th>개발후 오차</th><th class="l">사유</th></tr>' + fails.map(r =>
    `<tr><td>${r.lab}</td><td>${r.stage}</td><td>${badge(r.judge)}</td><td>${sgn(r.err)}</td><td class="l">${esc([r.reason, r.note].filter(Boolean).join(' — '))}</td></tr>`).join('')
    + Object.entries(exc).map(([k, ns]) => { const [c, st, why] = k.split('|');
      return `<tr><td>${c} (${ns.length}개 유역)</td><td>${st}</td><td>${badge('제외')}</td><td>-</td><td class="l">${esc(why)}</td></tr>`; }).join('');
  // 오차 분해
  if (V.decomp && V.decomp.length) {
    $('#valDecompCard').hidden = false;
    $('#valDecompCap').textContent = '개발후 첨두 오차: 2단계 = 1단계 몫(규칙 Tc·R·CN) + 강우 기여 + 토양·피복 기여 · 두 요인을 하나씩 바꾼 추가 실행의 평균 · 관측소별 유역 평균';
    $('#valDecomp').innerHTML = '<tr><th class="l">관측소</th><th>유역</th><th>1단계 오차</th><th>강우 기여</th><th>토양·피복 기여</th><th>2단계 오차</th><th>개발전 첨두: 토양·피복 기여</th><th class="l">비고</th></tr>'
      + V.decomp.map(d => `<tr><td class="l">${esc(d.station)}</td><td>${d.n}</td><td>${sgn(num(d.stage1))}</td><td>${sgn(num(d.rain))}</td><td>${sgn(num(d.soil))}</td><td>${sgn(num(d.stage2))}</td><td>${sgn(num(d.before_soil))}</td><td class="l">${esc(d.note || '')}</td></tr>`).join('');
  }
}

// ---------------------------------------------------------------- 과업 계획 토지이용 불러오기 (도면 업로드 시연용, 로컬 시연 파일이 있을 때만)
// 개발중·개발후 지점의 계획 토지이용(과업 값)을 불러와, 지금 그 지점의 WAMIS 중첩 토양군 비율로 균등 배분한다 (2단계 규칙과 같음).
const isPlanPoint = k => k > 0 && S.demoInfo && /개발중|개발후/.test(S.case.points[k].name);
const planLink = k => isPlanPoint(k) ? ` · <button class="link" data-a="plan">과업 계획 토지이용 불러오기</button>` : '';

function bindPlan(div, k) {
  const b = div.querySelector('[data-a=plan]');
  if (b) b.onclick = () => loadPlan(k).catch(e => status('err', '계획 토지이용을 불러오지 못했습니다: ' + e.message));
}

function demoBasinOfGis() {
  const names = S.demoInfo.basins;
  const keys = new Set();
  (S.gis ? S.gis.layers : []).forEach(l => { const m = l.name.match(/([A-Z])\s*유역/); if (m) keys.add(m[1] + ' 유역'); });
  const hit = names.filter(n => keys.has(n));
  if (hit.length === 1) return hit[0];
  if (S.demo && names.includes(S.demo.basin)) return S.demo.basin;
  throw new Error('도면 레이어 이름에서 유역(A·B)을 찾지 못했습니다');
}

async function loadPlan(k) {
  const basin = demoBasinOfGis();
  const d = await api('/api/demo/case?basin=' + encodeURIComponent(basin));
  const name = S.case.points[k].name;
  const j = d.case.points.findIndex(p => p.name === name);
  if (j < 0) throw new Error(`시연 파일에 ${name} 지점이 없습니다`);
  const plan = d.lc[j], cur = S.lc[k];
  const useCur = cur && cur.source === 'wamis';
  const soil = useCur ? cur.soil : plan.soil;
  const rows = plan.rows.map(r => {
    const t = lcTotal(r);
    return Object.assign({l2: r.l2}, Object.fromEntries(SOILS.map(g => [g, t * (soil[g] || 0) / 100])));
  });
  S.lc[k] = {rows, soil, source: 'plan', cover: useCur ? cur.cover : plan.cover, file: useCur ? cur.file : plan.file,
             area: plan.area, shared: useCur ? cur.shared : plan.shared};
  S.demo = {title: d.title, basin, ref: d.reference, note: d.note};
  renderBasin(); dirty();
  status('ok', `${name}: 과업 계획 토지이용 ${rows.length}종 × ${useCur ? '방금 중첩한' : '시연 파일의'} WAMIS 토양군 비율 — CN 계산을 누르세요`);
}

// 시연 사례: '직접 입력'을 고르면 과업 금회 산정 강우강도식·Huff 를 한 번에 채우는 버튼 (로컬 시연 파일의 값)
function taskRainOption() {
  const rain = S.demo && S.demo.ref && S.demo.ref.rain;
  if (!rain) return;
  const note = $('#stationNote');
  note.innerHTML = `<b>직접 입력</b> · ${esc(S.demo.title)} ${esc(S.demo.basin)} — <button class="link" id="btnTaskRain">과업 금회 산정 강우 넣기</button>`;
  note.hidden = false;
  $('#btnTaskRain').onclick = () => {
    const c = S.case;
    c.idf = clone(rain.idf); c.huff = clone(rain.huff);
    const periods = Object.keys(c.idf.rows).map(Number);
    c.freqs = rain.freqs.filter(T => periods.includes(T));
    if (!c.freqs.includes(c.base)) c.base = c.freqs.includes(rain.base) ? rain.base : c.freqs[c.freqs.length - 1];
    note.innerHTML = `<b>직접 입력</b> · 과업 금회 산정 강우 (${c.idf.kind === 'poly' ? '전대수다항식' : 'General형'} · Huff ${c.huff.quartile}분위) — 시연 파일의 값`;
    renderRain(); dirty();
    status('ok', '과업 금회 산정 강우를 넣었습니다 — HEC-1 을 실행하세요');
  };
}
