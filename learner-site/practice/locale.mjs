import {languages} from './course.mjs';
import * as contract from '../edition-contract.js';

const {lessonRule} = globalThis.UscanEditionContract || contract.default;

// Query parameters are portable lesson links. Without one, prefer the
// learner's explicit course preference, then the guide, then the browser.
export function selectLanguage(...candidates) {
  for (const candidate of candidates) {
    if (typeof candidate !== 'string') continue;
    const tag = candidate.trim().toLowerCase();
    const base = tag === 'x-skandisk' ? 'project' : tag.split('-')[0];
    const lang = base === 'no' ? 'nb' : base;
    if (Object.hasOwn(languages, lang)) return lang;
  }
  return 'en';
}

export function combine(lang, route, copy, catalog, lessons, translations = null) {
  const messages = catalog.locales[lang].messages;
  const extract = prefix => Object.fromEntries(Object.entries(messages)
    .filter(([key]) => key.startsWith(prefix)).map(([key, value]) => [key.slice(prefix.length), value.text]));
  const ui = {...copy, pos: extract('v2dict.pos.'), slots: extract('v2dict.slot.')};
  const topics = new Map(lessons.map(lesson => {
    const topic = lang === 'en' ? lesson : translations.lessons[lesson.id];
    return [lesson.id, {...topic, rules: topic.rules.map(rule => lessonRule('skandisk-v2', lesson.id, rule))}];
  }));
  return {lang, ui, topics, ...route};
}

export async function json(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error('Missing course resource');
  return response.json();
}

export async function loadLocale(lang, catalog, lessons) {
  if (!Object.hasOwn(languages, lang)) throw new Error('Unsupported language');
  const [route, copy, translations] = await Promise.all([
    import('./locales/route.' + lang + '.mjs'), import('./locales/ui.' + lang + '.mjs'),
    lang === 'en' ? null : json('../locales/lessons/skandisk-v2/' + lang + '.json'),
  ]);
  return combine(lang, route, copy.ui, catalog, lessons, translations);
}
