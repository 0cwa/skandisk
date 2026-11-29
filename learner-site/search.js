'use strict';

// Ranking is a retrieval aid, never an adjudication of an intended meaning.
(function (root) {
  const string = value => Array.isArray(value) ? value.join('; ') : value && typeof value === 'object' ? JSON.stringify(value) : String(value ?? '');
  const normalize = value => string(value).normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const searchableAliases = entry => (Array.isArray(entry.form_aliases) ? entry.form_aliases : [])
    .filter(alias => alias && alias.searchable === true && typeof alias.form === 'string')
    .map(alias => alias.form);
  function rank(entry, query) {
    const q = normalize(query);
    if (!q) return 0;
    if (normalize(entry.candidate_id) === q) return 0;
    const aliases = searchableAliases(entry);
    if ([entry.form, ...aliases, entry.english_gloss].some(value => normalize(value) === q)) return 1;
    if ([entry.form, ...aliases, entry.english_gloss].some(value => normalize(value).startsWith(q))) return 2;
    if ([entry.form, ...aliases, entry.english_gloss, entry.english_definition, entry.candidate_id,
      entry.selected_sense_sv, entry.selected_sense_da, entry.selected_sense_nb].some(value => normalize(value).includes(q))) return 3;
    return Infinity;
  }
  function search(entries, query) {
    // Preserve original curriculum order for ties and empty queries; never mutate it.
    return entries.map((entry, index) => ({entry, index, rank: rank(entry, query)}))
      .filter(row => Number.isFinite(row.rank))
      .sort((a, b) => a.rank - b.rank || a.index - b.index)
      .map(row => row.entry);
  }
  function hasDirectMatch(entries, query) {
    return Boolean(normalize(query)) && entries.some(entry => rank(entry, query) <= 1);
  }
  const api = Object.freeze({rank, search, hasDirectMatch});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.UscanSearch = api;
})(globalThis);
