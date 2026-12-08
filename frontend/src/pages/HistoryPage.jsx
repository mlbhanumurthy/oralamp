import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../context.jsx";
import { errorText, useI18n } from "../i18n.jsx";
import { IconFile, IconTrash } from "../icons.jsx";
import { Link } from "../router.jsx";

export default function HistoryPage() {
  const { t, formatDate } = useI18n();
  const { lastScreening, setLastScreening } = useApp();
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(null);
  const [deleting, setDeleting] = useState(null);

  const load = () => {
    setError("");
    api
      .listScreenings()
      .then(({ screenings }) => setItems(screenings))
      .catch((err) => setError(errorText(t, err.code)));
  };
  useEffect(load, []); // eslint-disable-line react-hooks/exhaustive-deps

  const remove = async (id) => {
    if (deleting) return;
    setDeleting(id);
    try {
      await api.deleteScreening(id);
      setItems((list) => list.filter((s) => s.id !== id));
      if (lastScreening?.id === id) setLastScreening(null);
      setConfirming(null);
    } catch (err) {
      setError(errorText(t, err.code));
    } finally {
      setDeleting(null);
    }
  };

  return (
    <div className="page">
      <header className="page-head">
        <h1>{t("history.title")}</h1>
      </header>
      {error && (
        <p className="alert alert-error" role="alert">
          {error}{" "}
          <button className="link" type="button" onClick={load}>
            {t("common.retry")}
          </button>
        </p>
      )}
      {items === null && !error && <p className="muted">{t("common.loading")}</p>}
      {items?.length === 0 && (
        <div className="card empty">
          <p>{t("history.empty")}</p>
          <Link to="/input" className="btn btn-primary">
            {t("prediction.go_input")}
          </Link>
        </div>
      )}
      <ul className="history-list">
        {items?.map((s) => (
          <li key={s.id} className="card history-item">
            <div className="history-main">
              <span className={`dot dot-${s.priority}`} aria-hidden="true" />
              <div>
                <strong>{t("history.report", { id: s.id })}</strong>
                <span className="muted small">{formatDate(s.created_at)}</span>
                <span className="small">
                  {t(`priority.${s.priority}`)} ·{" "}
                  {s.flagged_views > 0 ? t("history.flagged_count", { n: s.flagged_views }) : t("history.no_flags")}
                </span>
              </div>
            </div>
            {confirming === s.id ? (
              <div className="history-actions confirm">
                <span className="small">{t("history.delete_confirm")}</span>
                <button className="btn btn-sm btn-ghost" type="button" onClick={() => setConfirming(null)}>
                  {t("common.cancel")}
                </button>
                <button className="btn btn-sm btn-danger" type="button" onClick={() => remove(s.id)} disabled={deleting === s.id}>
                  {t("common.delete")}
                </button>
              </div>
            ) : (
              <div className="history-actions">
                <Link to={`/prediction/${s.id}`} className="btn btn-sm btn-ghost">
                  {t("history.view")}
                </Link>
                <a className="btn btn-sm btn-ghost" href={api.reportUrl(s.id)} target="_blank" rel="noopener">
                  <IconFile size={16} /> {t("history.open_pdf")}
                </a>
                <button
                  className="icon-btn danger"
                  type="button"
                  onClick={() => setConfirming(s.id)}
                  aria-label={`${t("common.delete")} ${t("history.report", { id: s.id })}`}
                >
                  <IconTrash size={18} />
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
