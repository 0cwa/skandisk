'use strict';

// Technical binding for supported successor-preview routes. The visible
// edition status remains preview and the site never derives a release choice.
(function (root) {
  function isSuccessorEdition(curriculum) {
    return curriculum?.edition_binding === 'successor'
      && curriculum?.edition_status === 'preview'
      && typeof curriculum.edition_id === 'string'
      && curriculum.edition_id.trim().length > 0;
  }

  function successorDownloads(curriculum) {
    if (!isSuccessorEdition(curriculum)) return null;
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
    if (!isSuccessorEdition(curriculum)) return [];
    return Array.isArray(curriculum.progress_migration_from)
      ? [...new Set(curriculum.progress_migration_from.filter(value =>
        typeof value === 'string' && value.startsWith('uscan-') && value.endsWith('-learning-v1')
      ))]
      : [];
  }

  // The pinned v2 lesson and its translations give the Bokmål spelling
  // for this example. Display the passive of gøre from v2 c_8066de0a9a.
  function lessonRule(edition, id, value) {
    return edition === 'skandisk-v2' && id === 'passive-wordbuilding'
      ? value.replace('gjøres', 'gøres') : value;
  }

  const api = Object.freeze({isSuccessorEdition, successorDownloads, progressMigrationKeys, lessonRule});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.UscanEditionContract = api;
})(globalThis);
