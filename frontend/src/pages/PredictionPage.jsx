import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../context.jsx";
import { errorText, useI18n } from "../i18n.jsx";
import { IconAlert, IconCheck, IconFile, IconInfo, IconMapPin } from "../icons.jsx";
import { Link } from "../router.jsx";

export function PriorityBanner({ priority }) {
  const { t } = useI18n();
  const Icon = priority === "routine" ? IconCheck : IconAlert;
  return (
    <section className={`priority priority-${priority}`} aria-live="polite">
      <Icon size={28} />
      <div>
        <h2>{t(`priority.${priority}`)}</h2>
        <p>{t(`prediction.${priority}_text`)}</p>
        {priority === "high" && (
          <Link to="/specialists" className="btn btn-light">
            <IconMapPin size={18} /> {t("prediction.find_specialist")}
          </Link>
        )}
      </div>
    </section>
  );
}

export default function PredictionPage({ params }) {
  const { t, formatDate } = useI18n();
  const { lastScreening, setLastScreening } = useApp();
  const requestedId = params?.[0] ? Number(params[0]) : null;
  const [screening, setScreening] = useState(
    lastScreening && (!requestedId || lastScreening.id === requestedId) ? lastScreening : null
  );
  const [loading, setLoading] = useState(!screening);
  const [error, setError] = useState("");

  useEffect(() => {
    if (screening && (!requestedId || screening.id === requestedId)) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    (async () => {
      try {
        let id = requestedId;
        if (!id) {
          const { screenings } = await api.listScreenings();
          id = screenings[0]?.id;
        }
        if (!id) {
          if (!cancelled) setScreening(null);
          return;
        }
        const { screening: s } = await api.getScreening(id);
        if (!cancelled) {
          setScreening(s);
          setLastScreening(s);
        }
      } catch (err) {
        if (!cancelled) setError(errorText(t, err.code));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [requestedId]); // eslint-disable-line react-hooks/exhaustive-deps

  if (loading) return <p className="page muted">{t("common.loading")}</p>;
  if (error)
    return (
      <div className="page">
        <p className="alert alert-error">{error}</p>
      </div>
    );
  if (!screening)
    return (
      <div className="page">
        <header className="page-head">
          <h1>{t("prediction.title")}</h1>
        </header>
        <div className="card empty">
          <p>{t("prediction.empty")}</p>
          <Link to="/input" className="btn btn-primary">
            {t("prediction.go_input")}
          </Link>
        </div>
      </div>
    );

  return (
    <div className="page">
      <header className="page-head row">
        <div>
          <h1>{t("prediction.title")}</h1>
          <p className="muted">{t("prediction.date", { date: formatDate(screening.created_at) })}</p>
        </div>
        <a className="btn btn-ghost" href={api.reportUrl(screening.id)} target="_blank" rel="noopener">
          <IconFile size={18} /> {t("prediction.open_pdf")}
        </a>
      </header>

      <PriorityBanner priority={screening.priority} />

      <section className="card">
        <h2>{t("prediction.views_title")}</h2>
        <ul className="result-list">
          {screening.views.map((v) => (
            <li key={v.view_key} className={v.model_flag ? "flagged" : ""}>
              <img src={api.assetUrl(v.image_url)} alt={t(`views.${v.view_key}.title`)} loading="lazy" />
              <div className="result-text">
                <strong>{t(`views.${v.view_key}.title`)}</strong>
                <span className="muted small">
                  {t("prediction.score")}: {v.classifier_score.toFixed(3)}
                </span>
              </div>
              <span className={`pill ${v.model_flag ? "pill-danger" : "pill-ok"}`}>
                {v.model_flag ? t("prediction.flagged") : t("prediction.not_flagged")}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="card notes">
        <p>
          <IconInfo size={18} /> <span>{t("prediction.rule")}</span>
        </p>
        <p>
          <IconAlert size={18} /> <span>{t("prediction.disclaimer")}</span>
        </p>
      </section>
    </div>
  );
}
