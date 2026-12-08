import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import CameraModal from "../components/CameraModal.jsx";
import { DURATIONS, HABITS, VIEW_KEYS, useApp } from "../context.jsx";
import { errorText, useI18n } from "../i18n.jsx";
import { IconAlert, IconCamera, IconCheck, IconInfo, IconUpload, IconX } from "../icons.jsx";
import { navigate } from "../router.jsx";

const MAX_BYTES = 8 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png"];

function newRequestId() {
  return window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export default function InputPage() {
  const { t } = useI18n();
  const { draft, setDraft, setLastScreening } = useApp();
  const [model, setModel] = useState(null);
  const [cameraFor, setCameraFor] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [rejected, setRejected] = useState([]);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const inFlight = useRef(false);
  const requestId = useRef(newRequestId());
  const fileInputs = useRef({});

  useEffect(() => {
    api.modelStatus().then(setModel).catch(() => setModel({ available: false, reason: "network" }));
  }, []);

  // Any change to the inputs makes a new submission (new request id).
  useEffect(() => {
    requestId.current = newRequestId();
  }, [draft]);

  const setImage = (key, file) => {
    const viewErr = !TYPES.includes(file.type) ? "image_type" : file.size > MAX_BYTES ? "image_too_large" : null;
    setDraft((d) => {
      const old = d.images[key];
      if (old?.url) URL.revokeObjectURL(old.url);
      const images = { ...d.images };
      if (viewErr) delete images[key];
      else images[key] = { file, url: URL.createObjectURL(file) };
      return { ...d, images };
    });
    setFieldErrors((fe) => ({ ...fe, views: { ...(fe.views || {}), [key]: viewErr || undefined } }));
    setRejected((r) => r.filter((k) => k !== key));
  };

  const removeImage = (key) => {
    setDraft((d) => {
      const old = d.images[key];
      if (old?.url) URL.revokeObjectURL(old.url);
      const images = { ...d.images };
      delete images[key];
      return { ...d, images };
    });
  };

  const toggleHabit = (h) => {
    setDraft((d) => {
      let habits;
      if (h === "none") habits = d.habits.includes("none") ? [] : ["none"];
      else {
        const rest = d.habits.filter((x) => x !== "none");
        habits = rest.includes(h) ? rest.filter((x) => x !== h) : [...rest, h];
      }
      return { ...d, habits };
    });
    setFieldErrors((fe) => ({ ...fe, habits: undefined }));
  };

  const doneCount = VIEW_KEYS.filter((k) => draft.images[k]).length;
  const complete = doneCount === 7 && draft.duration && draft.habits.length > 0;
  const modelReady = model?.available === true;

  const submit = async (e) => {
    e.preventDefault();
    if (inFlight.current || !complete || !modelReady) return;
    inFlight.current = true;
    setSubmitting(true);
    setError("");
    setFieldErrors({});
    setRejected([]);
    const form = new FormData();
    VIEW_KEYS.forEach((k) => {
      const f = draft.images[k].file;
      const ext = f.type === "image/png" ? "png" : "jpg";
      form.append(k, f, `${k}.${ext}`);
    });
    form.append("lesion_duration", draft.duration);
    draft.habits.forEach((h) => form.append("habits", h));
    form.append("client_request_id", requestId.current);
    try {
      const { screening } = await api.submitScreening(form);
      setLastScreening(screening);
      Object.values(draft.images).forEach((img) => img?.url && URL.revokeObjectURL(img.url));
      setDraft({ images: {}, duration: "", habits: [] });
      navigate(`/prediction/${screening.id}`);
    } catch (err) {
      if (err.code === "images_rejected") {
        const keys = err.body.rejected_views || [];
        setRejected(keys);
        setError(t("input.rejected"));
        requestAnimationFrame(() =>
          document.querySelector(`[data-view-card="${keys[0]}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" })
        );
      } else if (err.code === "model_unavailable") {
        setModel({ available: false, ...(err.body.model || {}) });
      } else if (err.body?.fields) {
        setFieldErrors(err.body.fields);
        setError(t("input.missing_items"));
      } else {
        setError(errorText(t, err.code));
      }
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  };

  return (
    <form className="page" onSubmit={submit}>
      <header className="page-head">
        <h1>{t("input.title")}</h1>
        <p className="muted">{t("input.intro")}</p>
      </header>

      {model && !modelReady && (
        <div className="alert alert-warn" role="status">
          <IconAlert size={20} />
          <span>{model.reason === "network" ? t("errors.network") : t("input.model_unavailable")}</span>
        </div>
      )}

      <section className="card">
        <div className="section-head">
          <h2>{t("input.views_title")}</h2>
          <span className={`pill${doneCount === 7 ? " pill-ok" : ""}`}>{t("input.view_progress", { done: doneCount })}</span>
        </div>
        <p className="hint">
          <IconInfo size={16} /> {t("input.tips")}
        </p>

        <div className="view-grid">
          {VIEW_KEYS.map((key, i) => {
            const img = draft.images[key];
            const isRejected = rejected.includes(key);
            const viewErr = fieldErrors.views?.[key];
            return (
              <article key={key} data-view-card={key} className={`view-card${img ? " has-image" : ""}${isRejected || viewErr ? " is-error" : ""}`}>
                <div className="view-thumb">
                  {img ? (
                    <img src={img.url} alt={t(`views.${key}.title`)} />
                  ) : (
                    <span className="view-num" aria-hidden="true">
                      {i + 1}
                    </span>
                  )}
                  {img && !isRejected && (
                    <span className="view-ok">
                      <IconCheck size={18} />
                    </span>
                  )}
                  {isRejected && <span className="view-badge">{t("input.retake")}</span>}
                </div>
                <div className="view-body">
                  <h3>{t(`views.${key}.title`)}</h3>
                  <p className="muted small">{t(`views.${key}.hint`)}</p>
                  {viewErr && <p className="field-error">{errorText(t, viewErr)}</p>}
                  <div className="view-actions">
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => fileInputs.current[key]?.click()}>
                      <IconUpload size={16} /> {img ? t("input.replace") : t("input.upload")}
                    </button>
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => setCameraFor(key)}>
                      <IconCamera size={16} /> {t("input.camera")}
                    </button>
                    {img && (
                      <button
                        type="button"
                        className="icon-btn"
                        onClick={() => removeImage(key)}
                        aria-label={`${t("input.remove")} – ${t(`views.${key}.title`)}`}
                      >
                        <IconX size={16} />
                      </button>
                    )}
                  </div>
                  <input
                    ref={(el) => (fileInputs.current[key] = el)}
                    type="file"
                    accept="image/jpeg,image/png,.jpg,.jpeg,.png"
                    hidden
                    data-view={key}
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) setImage(key, f);
                      e.target.value = "";
                    }}
                  />
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <section className="card">
        <fieldset>
          <legend>{t("input.duration_title")}</legend>
          <div className="choice-grid">
            {DURATIONS.map((d) => (
              <label key={d} className={`choice${draft.duration === d ? " selected" : ""}`}>
                <input
                  type="radio"
                  name="duration"
                  value={d}
                  checked={draft.duration === d}
                  onChange={() => {
                    setDraft((x) => ({ ...x, duration: d }));
                    setFieldErrors((fe) => ({ ...fe, lesion_duration: undefined }));
                  }}
                />
                <span>{t(`durations.${d}`)}</span>
              </label>
            ))}
          </div>
          {fieldErrors.lesion_duration && <p className="field-error">{errorText(t, fieldErrors.lesion_duration)}</p>}
        </fieldset>
      </section>

      <section className="card">
        <fieldset>
          <legend>{t("input.habits_title")}</legend>
          <div className="choice-grid">
            {HABITS.map((h) => (
              <label key={h} className={`choice${draft.habits.includes(h) ? " selected" : ""}`}>
                <input type="checkbox" value={h} checked={draft.habits.includes(h)} onChange={() => toggleHabit(h)} />
                <span>{t(`habits.${h}`)}</span>
              </label>
            ))}
          </div>
          {fieldErrors.habits && <p className="field-error">{errorText(t, fieldErrors.habits)}</p>}
        </fieldset>
      </section>

      {error && (
        <p className="alert alert-error" role="alert">
          <IconAlert size={20} /> <span>{error}</span>
        </p>
      )}

      <div className="submit-bar">
        {!complete && <p className="muted small">{t("input.missing_items")}</p>}
        <button className="btn btn-primary btn-lg" type="submit" disabled={!complete || !modelReady || submitting} aria-busy={submitting}>
          {submitting ? (
            <>
              <span className="spinner" aria-hidden="true" /> {t("input.submitting")}
            </>
          ) : (
            t("input.submit")
          )}
        </button>
      </div>

      {cameraFor && (
        <CameraModal
          title={t(`views.${cameraFor}.title`)}
          hint={t(`views.${cameraFor}.hint`)}
          onClose={() => setCameraFor(null)}
          onCapture={(file) => {
            setImage(cameraFor, file);
            setCameraFor(null);
          }}
        />
      )}
    </form>
  );
}
