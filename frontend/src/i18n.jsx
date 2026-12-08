import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import en from "./translations/en.json";
import hi from "./translations/hi.json";
import te from "./translations/te.json";

const DICTS = { en, hi, te };
export const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "te", label: "తెలుగు" },
];
const LOCALES = { en: "en-IN", hi: "hi-IN", te: "te-IN" };

const I18nContext = createContext(null);

function readStored() {
  try {
    const v = localStorage.getItem("oralamp.lang");
    return DICTS[v] ? v : "en";
  } catch {
    return "en";
  }
}

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(readStored);

  const setLang = useCallback((code) => {
    if (!DICTS[code]) return;
    setLangState(code);
    try {
      localStorage.setItem("oralamp.lang", code);
    } catch {
      /* storage unavailable */
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const t = useCallback(
    (key, vars) => {
      let s = DICTS[lang][key] ?? en[key] ?? key;
      if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
      return s;
    },
    [lang]
  );

  const formatDate = useCallback(
    (value) => {
      const d = new Date(String(value).replace(" ", "T"));
      if (Number.isNaN(d.getTime())) return String(value);
      return d.toLocaleString(LOCALES[lang], { dateStyle: "medium", timeStyle: "short" });
    },
    [lang]
  );

  const value = useMemo(() => ({ lang, setLang, t, formatDate }), [lang, setLang, t, formatDate]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export const useI18n = () => useContext(I18nContext);

/** Translate an API error code, falling back to a generic message. */
export function errorText(t, code) {
  const key = `errors.${code}`;
  const s = t(key);
  return s === key ? t("errors.generic") : s;
}
