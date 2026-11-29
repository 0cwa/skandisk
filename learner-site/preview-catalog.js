'use strict';

// The preview producer supplies this allowlist from the strict, review-bound
// consumer projection. Raw or held preview rows are never made searchable.
(function (root) {
  function visibleEntries(curriculum) {
    const rows = Array.isArray(curriculum?.entries) ? curriculum.entries : [];
    const metadata = curriculum?.preview_metadata;
    if (!metadata || typeof metadata.preview_id !== 'string') return rows;
    const accepted = new Set(Array.isArray(metadata.accepted_candidate_ids)
      ? metadata.accepted_candidate_ids.filter(value => typeof value === 'string')
      : []);
    const updated = new Set(Array.isArray(metadata.updated_compatible_candidate_ids)
      ? metadata.updated_compatible_candidate_ids.filter(value => typeof value === 'string')
      : []);
    const retained = new Set(Array.isArray(metadata.retained_candidate_ids)
      ? metadata.retained_candidate_ids.filter(value => typeof value === 'string')
      : []);
    const allowedByOrigin = new Map([[metadata.preview_id, new Set([...accepted, ...updated])]]);
    if (typeof metadata.retained_preview_id === 'string') {
      allowedByOrigin.set(metadata.retained_preview_id, retained);
    }
    for (const addition of Array.isArray(metadata.additional_previews) ? metadata.additional_previews : []) {
      if (typeof addition?.preview_id !== 'string') continue;
      const candidateIds = Array.isArray(addition.accepted_candidate_ids)
        ? addition.accepted_candidate_ids.filter(value => typeof value === 'string')
        : [];
      allowedByOrigin.set(addition.preview_id, new Set(candidateIds));
    }
    return rows.filter(row => {
      const allowlist = allowedByOrigin.get(row.inventory_origin);
      if (allowlist) return allowlist.has(row.candidate_id);
      if (typeof row.inventory_origin === 'string' && row.inventory_origin.startsWith('successor-')) return false;
      return true;
    });
  }

  function isPreviewRecord(curriculum, entry) {
    const metadata = curriculum?.preview_metadata;
    if (!metadata) return entry?.inventory_origin === curriculum?.preview_id;
    return entry?.inventory_origin === metadata.preview_id ||
      (Array.isArray(metadata.additional_previews) && metadata.additional_previews.some(addition =>
        addition?.preview_id === entry?.inventory_origin &&
        Array.isArray(addition.accepted_candidate_ids) && addition.accepted_candidate_ids.includes(entry?.candidate_id))) ||
      (Array.isArray(metadata.retained_candidate_ids) && metadata.retained_candidate_ids.includes(entry?.candidate_id)) ||
      (Array.isArray(metadata.updated_compatible_candidate_ids) && metadata.updated_compatible_candidate_ids.includes(entry?.candidate_id));
  }

  const api = Object.freeze({visibleEntries, isPreviewRecord});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.UscanPreviewCatalog = api;
})(globalThis);
