import { useCallback, useEffect, useMemo, useState } from "react";
import { AppContext, LanguageSelect } from "./context.jsx";
import { api } from "./api.js";
import { useI18n } from "./i18n.jsx";
import { IconActivity, IconClock, IconMapPin, IconScan, IconTooth, IconUser } from "./icons.jsx";
import { Link, navigate, useRoute } from "./router.jsx";
import AuthPage from "./pages/AuthPage.jsx";
import InputPage from "./pages/InputPage.jsx";
import PredictionPage from "./pages/PredictionPage.jsx";
import HistoryPage from "./pages/HistoryPage.jsx";
import SpecialistsPage from "./pages/SpecialistsPage.jsx";
import ProfilePage from "./pages/ProfilePage.jsx";

const NAV = [
  { page: "input", icon: IconScan },
  { page: "prediction", icon: IconActivity },
  { page: "history", icon: IconClock },
  { page: "specialists", icon: IconMapPin },
  { page: "profile", icon: IconUser },
];
const PAGES = {
  input: InputPage,
  prediction: PredictionPage,
  history: HistoryPage,
  specialists: SpecialistsPage,
  profile: ProfilePage,
};

export default function App() {
  const { t, setLang } = useI18n();
  const route = useRoute();
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [lastScreening, setLastScreening] = useState(null);
  const [draft, setDraft] = useState({ images: {}, duration: "", habits: [] });

  const resetSession = useCallback(() => {
    setUser(null);
    setLastScreening(null);
    setDraft((d) => {
      Object.values(d.images).forEach((img) => img?.url && URL.revokeObjectURL(img.url));
      return { images: {}, duration: "", habits: [] };
    });
  }, []);

  useEffect(() => {
    api
      .me()
      .then(({ user }) => {
        setUser(user);
        setLang(user.language);
      })
      .catch(() => setUser(null))
      .finally(() => setChecking(false));
  }, [setLang]);

  const onAuthenticated = useCallback(
    (u) => {
      setUser(u);
      setLang(u.language);
      navigate("/input");
    },
    [setLang]
  );

  const ctx = useMemo(
    () => ({ user, setUser, lastScreening, setLastScreening, draft, setDraft, resetSession }),
    [user, lastScreening, draft, resetSession]
  );

  if (checking) {
    return (
      <div className="splash">
        <IconTooth size={40} />
        <p>{t("common.loading")}</p>
      </div>
    );
  }

  if (!user) {
    return (
      <AppContext.Provider value={ctx}>
        <AuthPage onAuthenticated={onAuthenticated} />
      </AppContext.Provider>
    );
  }

  const pageKey = PAGES[route.page] ? route.page : "input";
  const Page = PAGES[pageKey];

  return (
    <AppContext.Provider value={ctx}>
      <div className="shell">
        <header className="topbar">
          <Link to="/input" className="brand">
            <span className="brand-mark">
              <IconTooth size={22} />
            </span>
            <span>
              <strong>{t("app.name")}</strong>
              <small>{t("app.tagline")}</small>
            </span>
          </Link>
          <LanguageSelect compact />
        </header>

        <nav className="nav" aria-label="Main">
          {NAV.map(({ page, icon: Icon }) => (
            <Link
              key={page}
              to={`/${page}`}
              className={`nav-item${pageKey === page ? " active" : ""}`}
              aria-current={pageKey === page ? "page" : undefined}
            >
              <Icon size={22} />
              <span>{t(`nav.${page}`)}</span>
            </Link>
          ))}
        </nav>

        <main className="content">
          <Page params={route.params} />
        </main>
      </div>
    </AppContext.Provider>
  );
}
