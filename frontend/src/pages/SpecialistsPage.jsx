import { useState } from "react";
import { api } from "../api.js";
import { errorText, useI18n } from "../i18n.jsx";
import { IconMapPin, IconNavigation, IconPhone, IconShield } from "../icons.jsx";

const RADIUS_KM = 50;

export default function SpecialistsPage() {
  const { t } = useI18n();
  const [state, setState] = useState("idle"); // idle | locating | done | error
  const [results, setResults] = useState([]);
  const [coords, setCoords] = useState(null);
  const [error, setError] = useState("");

  const locate = () => {
    if (state === "locating") return;
    setError("");
    if (!navigator.geolocation) {
      setState("error");
      setError(t("errors.location_unavailable"));
      return;
    }
    setState("locating");
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const { latitude, longitude } = pos.coords;
        setCoords({ latitude, longitude });
        try {
          const { specialists } = await api.specialists(latitude, longitude, RADIUS_KM);
          setResults(specialists);
          setState("done");
        } catch (err) {
          setError(errorText(t, err.code));
          setState("error");
        }
      },
      (err) => {
        setError(t(err.code === 1 ? "errors.location_denied" : "errors.location_unavailable"));
        setState("error");
      },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 }
    );
  };

  const mapsSearch = coords
    ? `https://www.google.com/maps/search/oral+medicine+specialist/@${coords.latitude},${coords.longitude},12z`
    : "https://www.google.com/maps/search/oral+medicine+specialist";

  return (
    <div className="page">
      <header className="page-head">
        <h1>{t("specialists.title")}</h1>
        <p className="muted">{t("specialists.intro")}</p>
      </header>

      <section className="card center">
        <button className="btn btn-primary btn-lg" type="button" onClick={locate} disabled={state === "locating"}>
          <IconMapPin size={20} /> {state === "locating" ? t("specialists.locating") : t("specialists.use_location")}
        </button>
        <p className="muted small">
          <IconShield size={16} /> {t("specialists.verified_note")}
        </p>
      </section>

      {error && (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      )}

      {state === "done" && results.length === 0 && (
        <div className="card empty">
          <p>{t("specialists.none", { km: RADIUS_KM })}</p>
          <a className="btn btn-ghost" href={mapsSearch} target="_blank" rel="noopener noreferrer">
            {t("specialists.search_maps")}
          </a>
        </div>
      )}

      <ul className="specialist-list">
        {results.map((s) => (
          <li key={s.id} className="card specialist">
            <div>
              <h3>{s.name}</h3>
              <p className="small">{s.specialty}</p>
              <p className="muted small">
                {s.facility}, {s.address}, {s.city}
              </p>
              <span className="pill">{t("specialists.km", { km: s.distance_km })}</span>
            </div>
            <div className="specialist-actions">
              <a className="btn btn-sm btn-primary" href={s.directions_url} target="_blank" rel="noopener noreferrer">
                <IconNavigation size={16} /> {t("specialists.directions")}
              </a>
              {s.phone && (
                <a className="btn btn-sm btn-ghost" href={`tel:${s.phone.replace(/[^\d+]/g, "")}`}>
                  <IconPhone size={16} /> {t("specialists.call")}
                </a>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
