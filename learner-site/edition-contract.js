'use strict';

// Public site binding for a canonical learner edition. The publisher supplies
// the identifier and file paths; the site never derives either from a preview.
(function (root) {
  function isCanonicalEdition(curriculum) {
    return curriculum?.edition_status === 'canonical'
      && typeof curriculum.edition_id === 'string'
      && curriculum.edition_id.trim().length > 0;
  }

  function canonicalDownloads(curriculum) {
    if (!isCanonicalEdition(curriculum)) return null;
    const files = curriculum.downloads || {};
    const result = {};
    for (const key of ['fresh_apkg', 'upgrade_apkg', 'frequency_preview_upgrade_apkg', 'tsv', 'readme', 'manifest', 'attribution']) {
      const value = files[key];
      if (typeof value !== 'string' || !value.trim()) continue;
      // Downloads are same-site published artifacts. Never turn curriculum
      // metadata into an arbitrary external navigation target.
      if (!value.startsWith('./downloads/') || /[\\?#]/.test(value) || /%(?:2e|2f|5c)/i.test(value)
          || value.split('/').some((part, index) => index > 0 && (!part || part === '.' || part === '..'))) continue;
      result[key] = value;
    }
    return result;
  }

  function progressMigrationKeys(curriculum) {
    if (!isCanonicalEdition(curriculum)) return [];
    return Array.isArray(curriculum.progress_migration_from)
      ? [...new Set(curriculum.progress_migration_from.filter(value =>
        typeof value === 'string' && value.startsWith('uscan-') && value.endsWith('-learning-v1')
      ))]
      : [];
  }

  const api = Object.freeze({isCanonicalEdition, canonicalDownloads, progressMigrationKeys});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.UscanEditionContract = api;
})(globalThis);
