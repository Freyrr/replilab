import { EN } from "./i18n-en";

export type Language = "it" | "en";
export type Key = keyof typeof EN;

// Cookie, e non localStorage: lo legge anche il backend, pure per i file scaricati con un link.
const COOKIE = "replilab_lang";
const YEAR = 365 * 24 * 60 * 60;

export function getLanguage(): Language {
  const saved = new RegExp(`(?:^|; )${COOKIE}=(it|en)(?:;|$)`).exec(document.cookie)?.[1];
  if (saved) return saved as Language;
  return navigator.language.toLowerCase().startsWith("it") ? "it" : "en";
}

export function setLanguage(language: Language) {
  document.cookie = `${COOKIE}=${language}; path=/; max-age=${YEAR}; samesite=lax`;
  document.documentElement.lang = language;
}

/** Il testo nella lingua scelta; `{nome}` viene sostituito con il valore indicato. */
export function t(key: Key, values: Record<string, string | number> = {}): string {
  const text: string = getLanguage() === "en" ? EN[key] : key;
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => String(values[name] ?? whole));
}
