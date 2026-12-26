'use strict';

(function () {
  const PAGE_SIZE = 50;
  const POS_NAMES = {
    N: 'Noun', V: 'Verb', A: 'Adjective', ADV: 'Adverb', PREP: 'Preposition',
    CONJ: 'Conjunction', PD: 'Pronoun / determiner', NUM: 'Numeral', INTJ: 'Interjection',
  };
  const AUDIENCE_NAMES = {
    en: 'English', da: 'Danish', sv: 'Swedish', no: 'Norwegian',
  };
  const SLOT_LABELS = {
    base: 'Base form',
    sg_ind: 'Singular indefinite', sg_def: 'Singular definite',
    pl_ind: 'Plural indefinite', pl_def: 'Plural definite',
    gen_sg_ind: 'Genitive sg. indef.', gen_sg_def: 'Genitive sg. def.',
    gen_pl_ind: 'Genitive pl. indef.', gen_pl_def: 'Genitive pl. def.',
    infinitive: 'Infinitive', present: 'Present', past: 'Past', supine: 'Supine',
    imperative: 'Imperative', present_participle: 'Present participle',
    past_participle: 'Past participle', passive_infinitive: 'Passive infinitive',
    passive_present: 'Passive present',
    common: 'Common singular', neuter: 'Neuter singular', plural: 'Plural',
    definite: 'Definite', comparative: 'Comparative', superlative: 'Superlative',
    subject: 'Subject', object: 'Object',
    possessive_common: 'Possessive (common)', possessive_neuter: 'Possessive (neuter)',
    possessive_plural: 'Possessive (plural)',
  };

  const state = {
    data: null,
    ortho: 'ae_oe',
    speaker: '',
    query: '',
    pos: '',
    band: '',
    label: '',
    conflictsOnly: false,
    page: 1,
  };

  const main = document.getElementById('v2-main');
  const dialog = document.getElementById('v2-dialog');
  const dialogContent = document.getElementById('v2-dialog-content');

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function toOrtho(text) {
    if (state.ortho !== 'a_o') return text;
    return String(text ?? '').replace(/æ/g, 'ä').replace(/ø/g, 'ö').replace(/Æ/g, 'Ä').replace(/Ø/g, 'Ö');
  }

  function norm(text) {
    return String(text ?? '')
      .toLowerCase()
      .replace(/ä/g, 'æ')
      .replace(/ö/g, 'ø')
      .trim();
  }

  function displayForm(entry) {
    return state.ortho === 'a_o' ? (entry.o || toOrtho(entry.f)) : entry.f;
  }

  function displayAccepted(af) {
    return state.ortho === 'a_o' ? (af.o || toOrtho(af.f)) : af.f;
  }

  function conflictsForSpeaker(entry, speaker) {
    const list = entry.cf || [];
    if (!speaker) return list;
    return list.filter(c => c.a && Object.hasOwn(c.a, speaker));
  }

  function rankEntry(entry, q) {
    if (!q) return 0;
    if (entry.id.toLowerCase() === q) return 0;
    const forms = entry.af.map(af => norm(af.f));
    const meaning = norm(entry.m);
    if (forms.includes(q) || meaning === q) return 1;
    const natives = [...(entry.ne.sv || []), ...(entry.ne.da || []), ...(entry.ne.nb || [])].map(norm);
    if (natives.includes(q)) return 2;
    if (forms.some(f => f.startsWith(q)) || meaning.startsWith(q) || natives.some(n => n.startsWith(q))) return 3;
    if (forms.some(f => f.includes(q)) || meaning.includes(q) || natives.some(n => n.includes(q))) return 4;
    if ((entry.cf || []).some(c => norm(c.t).includes(q) || norm(c.nw).includes(q))) return 5;
    return Infinity;
  }

  function filteredEntries() {
    const q = norm(state.query);
    const out = [];
    for (let i = 0; i < state.data.entries.length; i++) {
      const e = state.data.entries[i];
      if (state.pos && e.p !== state.pos) continue;
      if (state.band && String(e.b) !== state.band) continue;
      if (state.label && e.l !== state.label) continue;
      if (state.conflictsOnly) {
        if (conflictsForSpeaker(e, state.speaker).length === 0) continue;
      }
      const r = rankEntry(e, q);
      if (!Number.isFinite(r)) continue;
      out.push({ e, r, i });
    }
    if (q) out.sort((a, b) => a.r - b.r || a.i - b.i);
    return out.map(x => x.e);
  }

  function labelMarkup(label) {
    if (label === 'shared') return '<span class="tag v2-shared">shared</span>';
    return `<span class="tag pending">${esc(label)}</span>`;
  }

  function conflictBadge(entry) {
    const relevant = conflictsForSpeaker(entry, state.speaker);
    if (!relevant.length) return '';
    const text = state.speaker
      ? `${AUDIENCE_NAMES[state.speaker]} trap (${relevant.length})`
      : `Conflict note (${relevant.length})`;
    return `<br><span class="tag v2-conflict">${esc(text)}</span>`;
  }

  function openEntry(id) {
    const e = state.data.entries.find(row => row.id === id);
    if (!e) return;
    dialog.dataset.entryId = id;
    const altOrtho = e.o ? (state.ortho === 'a_o' ? `å æ ø spelling: ${e.f}` : `å ä ö spelling: ${e.o}`) : '';
    const conflicts = e.cf || [];
    const orderedConflicts = state.speaker
      ? [
          ...conflicts.filter(c => c.a && Object.hasOwn(c.a, state.speaker)),
          ...conflicts.filter(c => !c.a || !Object.hasOwn(c.a, state.speaker)),
        ]
      : conflicts;

    const conflictHtml = orderedConflicts.length
      ? `<h3>False friends &amp; speaker notes</h3>${orderedConflicts.map(c => {
          const matchedSpeaker = state.speaker && c.a && Object.hasOwn(c.a, state.speaker);
          const audienceOrder = state.speaker
            ? [state.speaker, ...Object.keys(c.a || {}).filter(k => k !== state.speaker)]
            : Object.keys(c.a || {});
          const notes = audienceOrder
            .filter(k => c.a && c.a[k])
            .map(k => `<p><strong>${esc(AUDIENCE_NAMES[k] || k)} speakers:</strong> ${esc(c.a[k])}</p>`)
            .join('');
          const kindLabel = `${c.k.replace(/_/g, ' ')} · ${c.s || 'note'}${c.t ? ` · “${toOrtho(c.t)}”` : ''}`;
          return `<div class="v2-conflict-card${matchedSpeaker ? ' v2-conflict-highlight' : ''}"><div class="v2-conflict-meta">${esc(kindLabel)}</div>${notes}</div>`;
        }).join('')}`
      : '';

    const formsHtml = e.af.map((af, idx) => {
      const formText = displayAccepted(af);
      const twin = af.o ? (state.ortho === 'a_o' ? ` (${af.f})` : ` (${af.o})`) : '';
      const variants = af.sv && af.sv.length
        ? `<p class="example-note">Accepted speaker variants: [${esc(af.sv.join(', '))}]</p>`
        : '';
      const slots = Object.entries(af.sl || {})
        .map(([k, v]) => `<dt>${esc(SLOT_LABELS[k] || k.replace(/_/g, ' '))}</dt><dd lang="x-skandisk">${esc(toOrtho(v))}</dd>`)
        .join('');
      return `<div class="v2-form-card">
        <div class="v2-form-head">
          <strong lang="x-skandisk">${esc(formText)}</strong>
          ${twin ? `<span class="example-note">${esc(twin)}</span>` : ''}
          <span class="tag">${idx === 0 ? 'Primary form' : 'Accepted alternative'}</span>
          <span class="v2-ipa-cell">/${esc(af.ipa)}/</span>
        </div>
        ${variants}
        <dl>${slots}</dl>
      </div>`;
    }).join('');

    const sourcesHtml = ['sv', 'da', 'nb'].map(lang => {
      const name = { sv: 'Swedish (SALDO)', da: 'Danish (DanNet / COR)', nb: 'Norwegian Bokmål (UiB)' }[lang];
      const vals = (e.se && e.se[lang]) || (e.ne && e.ne[lang]) || [];
      return `<dt>${esc(name)}</dt><dd>${esc(vals.join(', ') || '—')}</dd>`;
    }).join('');

    const audioUrl = `./media/v2/skandisk-v2-${encodeURIComponent(e.id)}.mp3`;
    dialogContent.innerHTML = `
      <h2 id="v2-word-title" lang="x-skandisk">${esc(displayForm(e))}</h2>
      <div>
        <span class="tag">${esc(POS_NAMES[e.p] || e.p)}</span>
        ${labelMarkup(e.l)}
        <span class="tag">Rank #${esc(e.r)} · Band ${esc(e.b)}</span>
        ${altOrtho ? `<span class="tag">${esc(altOrtho)}</span>` : ''}
      </div>
      <h3>Meaning</h3>
      <p class="definition" lang="en">${esc(e.m)}</p>
      <h3>Audio (Piper TTS from v2 IPA)</h3>
      <audio controls preload="none" aria-label="Synthetic pronunciation draft: ${esc(displayForm(e))}" src="${esc(audioUrl)}"></audio>
      <p class="example-note">Synthetic citation-word audio rendered from /${esc(e.af[0]?.ipa || '')}/ using Norwegian Piper TTS (not a native recording).</p>
      ${conflictHtml}
      <h3>Forms, pronunciation &amp; inflections</h3>
      ${formsHtml}
      <h3>Source dictionaries</h3>
      <dl>${sourcesHtml}<dt>Concept ID</dt><dd><code>${esc(e.id)}</code></dd></dl>
      <p class="example-note">Skandisk v2 draft (model-proposed sense choices, rule-derived inflections, Norwegian-anchored clear IPA; not yet validated by native listeners).</p>
    `;
    if (!dialog.open) dialog.showModal();
  }

  function renderResults() {
    const matches = filteredEntries();
    const pages = Math.max(1, Math.ceil(matches.length / PAGE_SIZE));
    state.page = Math.min(state.page, pages);
    const offset = (state.page - 1) * PAGE_SIZE;
    const shown = matches.slice(offset, offset + PAGE_SIZE);
    const host = document.getElementById('v2-results');

    const rowsHtml = shown.map(e => {
      const alts = e.af.slice(1).map(displayAccepted);
      const altText = alts.length ? `<span class="v2-alt-forms">also: ${esc(alts.join(', '))}</span>` : '';
      const ipa = e.af[0] ? `/${e.af[0].ipa}/` : '';
      const sv = (e.ne.sv || []).join(', ');
      const da = (e.ne.da || []).join(', ');
      const nb = (e.ne.nb || []).join(', ');
      return `<tr>
        <td class="rank">${esc(e.r)}</td>
        <td>
          <button type="button" class="form-button" lang="x-skandisk" data-v2-word="${esc(e.id)}">${esc(displayForm(e))}</button>
          <button type="button" class="listen-link" data-v2-listen="${esc(e.id)}" aria-label="Listen to ${esc(displayForm(e))}">Listen ◖))</button>
          ${altText}
          ${conflictBadge(e)}
        </td>
        <td class="pos pos-col">${esc(POS_NAMES[e.p] || e.p)}</td>
        <td lang="en">${esc(e.m)}</td>
        <td class="v2-ipa-cell v2-ipa-col">${esc(ipa)}</td>
        <td class="v2-natives-cell v2-natives-col">
          <span><b>SV</b> ${esc(sv)}</span>
          <span><b>DA</b> ${esc(da)}</span>
          <span><b>NO</b> ${esc(nb)}</span>
        </td>
        <td class="status-col">${labelMarkup(e.l)}</td>
      </tr>`;
    }).join('');

    host.innerHTML = `
      <div class="result-summary">
        <span>Showing ${shown.length ? `${offset + 1}–${offset + shown.length}` : '0'} of ${matches.length.toLocaleString('en')} concepts</span>
        <span>Orthography: ${state.ortho === 'a_o' ? 'å ä ö (both letter sets accepted)' : 'å æ ø (both letter sets accepted)'}</span>
      </div>
      ${shown.length ? `
        <div class="table-wrap">
          <table class="word-table">
            <thead>
              <tr>
                <th class="rank" scope="col">Rank</th>
                <th scope="col">Skandisk</th>
                <th class="pos-col" scope="col">Type</th>
                <th scope="col">English</th>
                <th class="v2-ipa-col" scope="col">IPA</th>
                <th class="v2-natives-col" scope="col">SV / DA / NO</th>
                <th class="status-col" scope="col">Status</th>
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
        <div class="pagination">
          <button type="button" id="v2-prev" class="button small secondary"${state.page === 1 ? ' disabled' : ''}>← Previous</button>
          <span>Page ${state.page} of ${pages}</span>
          <button type="button" id="v2-next" class="button small secondary"${state.page === pages ? ' disabled' : ''}>Next →</button>
        </div>
      ` : '<div class="panel empty">No concepts match these filters. Try clearing a filter or searching in Skandisk, English, Swedish, Danish, or Norwegian.</div>'}
    `;

    host.querySelectorAll('[data-v2-word]').forEach(btn => {
      btn.addEventListener('click', () => openEntry(btn.dataset.v2Word));
    });
    host.querySelectorAll('[data-v2-listen]').forEach(btn => {
      btn.addEventListener('click', () => {
        const audio = new Audio(`./media/v2/skandisk-v2-${encodeURIComponent(btn.dataset.v2Listen)}.mp3`);
        audio.play().catch(() => {});
      });
    });
    document.getElementById('v2-prev')?.addEventListener('click', () => { state.page--; renderResults(); });
    document.getElementById('v2-next')?.addEventListener('click', () => { state.page++; renderResults(); });
  }

  function renderPage() {
    const s = state.data.summary;
    const shared = s.labels.shared || 0;
    const sharedPct = ((shared / s.concepts) * 100).toFixed(1);
    const auditPct = (s.audit.error_rate * 100).toFixed(1);
    const top100 = (s.coverage.top_100.concepts * 100).toFixed(0);
    const posList = [...new Set(state.data.entries.map(e => e.p))].sort();
    const labelList = Object.keys(s.labels).sort();

    main.innerHTML = `
      <header class="page-heading">
        <span class="eyebrow">Skandisk v2 release dictionary</span>
        <h1>Skandisk v2 Dictionary</h1>
        <p class="lead">Search all ${s.concepts.toLocaleString('en')} concepts with full inflection paradigms, Norwegian-anchored clear IPA, equal <strong>å æ ø</strong> / <strong>å ä ö</strong> spelling support, and false-friend warnings tailored for English, Danish, Swedish, and Norwegian speakers.</p>
      </header>
      <section class="v2-stats" aria-label="Dictionary summary">
        <div><strong>${s.concepts.toLocaleString('en')}</strong>Concepts (${s.accepted_forms.toLocaleString('en')} accepted forms)</div>
        <div><strong>${sharedPct}%</strong>Shared across SV / DA / NO (${shared.toLocaleString('en')})</div>
        <div><strong>${top100}%</strong>Top-100 everyday coverage</div>
        <div><strong>0%</strong>Missing inflections &amp; IPA</div>
        <div><strong>${auditPct}%</strong>Independent blind audit (${s.audit.error_rows}/${s.audit.rows} PASS)</div>
        <div><strong>${s.conflicts.entries_with_conflicts}</strong>Entries with speaker conflict notes</div>
      </section>
      <p class="notice"><strong>Draft notice:</strong> Skandisk v2 sense choices are <code>model_proposed</code> (cross-checked by an independent blind audit at ${s.audit.error_rows}/${s.audit.rows} = ${auditPct}% against a 5% limit). Forms, inflections, and IPA have not yet been validated by native listeners.</p>
      <div class="v2-controls-row">
        <div class="field">
          <span>Letter set (both accepted)</span>
          <div class="v2-ortho-toggle" role="group" aria-label="Skandisk orthography">
            <button type="button" id="v2-ortho-ae" aria-pressed="${state.ortho === 'ae_oe'}">å æ ø</button>
            <button type="button" id="v2-ortho-ao" aria-pressed="${state.ortho === 'a_o'}">å ä ö</button>
          </div>
        </div>
        <label class="field">
          Speaker language (conflict notes)
          <select id="v2-speaker">
            <option value="">All languages</option>
            <option value="en"${state.speaker === 'en' ? ' selected' : ''}>English speaker</option>
            <option value="da"${state.speaker === 'da' ? ' selected' : ''}>Danish speaker (Dansk)</option>
            <option value="sv"${state.speaker === 'sv' ? ' selected' : ''}>Swedish speaker (Svenska)</option>
            <option value="no"${state.speaker === 'no' ? ' selected' : ''}>Norwegian speaker (Norsk)</option>
          </select>
        </label>
        <label class="v2-checkbox-field">
          <input type="checkbox" id="v2-conflicts-only"${state.conflictsOnly ? ' checked' : ''}>
          False friends &amp; conflict notes only
        </label>
      </div>
      <div class="toolbar">
        <label class="field search-field" for="v2-search">
          Search
          <input id="v2-search" type="search" placeholder="Skandisk (å æ ø or å ä ö), English, Swedish, Danish, Norwegian, or ID…" value="${esc(state.query)}">
        </label>
        <label class="field">
          Part of speech
          <select id="v2-pos">
            <option value="">All types</option>
            ${posList.map(p => `<option value="${esc(p)}"${state.pos === p ? ' selected' : ''}>${esc(POS_NAMES[p] || p)}</option>`).join('')}
          </select>
        </label>
        <label class="field">
          Frequency band
          <select id="v2-band">
            <option value="">All bands</option>
            <option value="1"${state.band === '1' ? ' selected' : ''}>Band 1 (top 250)</option>
            <option value="2"${state.band === '2' ? ' selected' : ''}>Band 2 (251–750)</option>
            <option value="3"${state.band === '3' ? ' selected' : ''}>Band 3 (751–1,500)</option>
            <option value="4"${state.band === '4' ? ' selected' : ''}>Band 4 (1,501–3,225)</option>
          </select>
        </label>
        <label class="field">
          Status
          <select id="v2-label">
            <option value="">All statuses</option>
            ${labelList.map(l => `<option value="${esc(l)}"${state.label === l ? ' selected' : ''}>${esc(l)}</option>`).join('')}
          </select>
        </label>
      </div>
      <div id="v2-results" aria-live="polite"></div>
      <div class="v2-downloads-bar" aria-label="Download Skandisk v2 dictionary files">
        <a class="button small" href="./downloads/v2/skandisk-v2.apkg" download>Download v2 Anki deck (.apkg + audio) ↓</a>
        <a class="button small secondary" href="./downloads/v2/skandisk-v2-dictionary.tsv" download>Wordlist (.tsv) ↓</a>
        <a class="button small secondary" href="./downloads/v2/skandisk-v2-dictionary.jsonl.gz" download>Full release (.jsonl.gz) ↓</a>
        <a class="button small secondary" href="./downloads/v2/skandisk-v2-conflicts.json" download>Speaker conflicts (.json) ↓</a>
        <a class="button small secondary" href="./downloads/v2/skandisk-v2-summary.json" download>Build &amp; audit summary (.json) ↓</a>
      </div>
    `;

    document.getElementById('v2-ortho-ae').addEventListener('click', () => {
      state.ortho = 'ae_oe';
      document.getElementById('v2-ortho-ae').setAttribute('aria-pressed', 'true');
      document.getElementById('v2-ortho-ao').setAttribute('aria-pressed', 'false');
      renderResults();
      if (dialog.open) openEntry(dialog.dataset.entryId);
    });
    document.getElementById('v2-ortho-ao').addEventListener('click', () => {
      state.ortho = 'a_o';
      document.getElementById('v2-ortho-ae').setAttribute('aria-pressed', 'false');
      document.getElementById('v2-ortho-ao').setAttribute('aria-pressed', 'true');
      renderResults();
      if (dialog.open) openEntry(dialog.dataset.entryId);
    });
    document.getElementById('v2-speaker').addEventListener('change', ev => {
      state.speaker = ev.target.value;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-conflicts-only').addEventListener('change', ev => {
      state.conflictsOnly = ev.target.checked;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-search').addEventListener('input', ev => {
      state.query = ev.target.value;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-pos').addEventListener('change', ev => {
      state.pos = ev.target.value;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-band').addEventListener('change', ev => {
      state.band = ev.target.value;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-label').addEventListener('change', ev => {
      state.label = ev.target.value;
      state.page = 1;
      renderResults();
    });

    renderResults();
  }

  document.getElementById('v2-close')?.addEventListener('click', () => dialog.close());
  dialog?.addEventListener('click', ev => {
    if (ev.target === dialog) {
      const r = dialog.getBoundingClientRect();
      if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) dialog.close();
    }
  });

  fetch('./data/v2-dictionary.json')
    .then(res => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    })
    .then(data => {
      state.data = data;
      const params = new URLSearchParams(location.search);
      if (params.get('q')) state.query = params.get('q');
      if (params.get('ortho') === 'a_o') state.ortho = 'a_o';
      if (['en', 'da', 'sv', 'no'].includes(params.get('speaker'))) state.speaker = params.get('speaker');
      if (params.get('conflicts') === '1') state.conflictsOnly = true;
      renderPage();
      if (params.get('id')) openEntry(params.get('id'));
    })
    .catch(() => {
      main.innerHTML = '<p class="notice error">Could not load the Skandisk v2 dictionary data (<code>data/v2-dictionary.json</code>). Open this site over HTTP or download the <a href="./downloads/v2/skandisk-v2-dictionary.tsv">v2 wordlist (.tsv)</a> directly.</p>';
    });
})();
