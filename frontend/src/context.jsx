import { createContext, useContext } from "react";
import { api } from "./api.js";
import { LANGUAGES, useI18n } from "./i18n.jsx";
import { IconGlobe } from "./icons.jsx";

export const AppContext = createContext(null);
export const useApp = () => useContext(AppContext);

export const VIEW_KEYS = [
  "upper_lip_gums",
  "lower_lip_gums",
  "left_cheek",
  "right_cheek",
  "tongue_top",
  "tongue_under",
  "palate",
];
export const DURATIONS = ["none", "lt_2w", "2_3w", "gt_3w"];
export const HABITS = ["tobacco_chewing", "smoking", "areca_betel", "gutka_pan_masala", "alcohol", "none"];

export function LanguageSelect({ compact = false }) {
  const { lang, setLang, t } = useI18n();
  const app = useApp();
  const onChange = async (e) => {
    const code = e.target.value;
    setLang(code);
    if (app?.user) {
      try {
        await api.setLanguage(code);
        app.setUser({ ...app.user, language: code });
      } catch {
        /* language still applies locally */
      }
    }
  };
  return (
    <label className={`lang-select${compact ? " compact" : ""}`}>
      <IconGlobe size={18} />
      <select value={lang} onChange={onChange} aria-label={t("common.language")}>
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label}
          </option>
        ))}
      </select>
    </label>
  );
}
