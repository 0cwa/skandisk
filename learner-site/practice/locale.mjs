import {languages} from './course.mjs';

export function combine(lang, route, copy, catalog, lessons, translations = null) {
  const messages = catalog.locales[lang].messages;
  const extract = prefix => Object.fromEntries(Object.entries(messages)
    .filter(([key]) => key.startsWith(prefix)).map(([key, value]) => [key.slice(prefix.length), value.text]));
  const ui = {...copy, pos: extract('v2dict.pos.'), slots: extract('v2dict.slot.')};
  const topics = new Map(lessons.map(lesson => [lesson.id,
    lang === 'en' ? lesson : translations.lessons[lesson.id]]));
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
