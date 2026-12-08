import { useState } from "react";
import { api } from "../api.js";
import { LanguageSelect } from "../context.jsx";
import { errorText, useI18n } from "../i18n.jsx";
import { IconShield, IconTooth } from "../icons.jsx";

const EMAIL_RE = /^[a-z0-9](?:[a-z0-9.+_-]{0,62}[a-z0-9])?@gmail\.com$/;
const MOBILE_RE = /^[6-9]\d{9}$/;

function validate(mode, f) {
  const e = {};
  if (mode === "register") {
    if (f.full_name.trim().length < 2) e.full_name = "name_required";
    if (!MOBILE_RE.test(f.mobile.trim())) e.mobile = "mobile_invalid";
    if (f.password.length < 8 || f.password.length > 128) e.password = "password_length";
    else if (!/[A-Za-z]/.test(f.password) || !/\d/.test(f.password)) e.password = "password_letters_digits";
  }
  if (!EMAIL_RE.test(f.email.trim().toLowerCase())) e.email = "gmail_required";
  if (mode === "login" && !f.password) e.password = "password_length";
  return e;
}

export default function AuthPage({ onAuthenticated }) {
  const { t, lang } = useI18n();
  const [mode, setMode] = useState("login");
  const [f, setF] = useState({ full_name: "", email: "", mobile: "", password: "" });
  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (k) => (e) => setF({ ...f, [k]: k === "mobile" ? e.target.value.replace(/\D/g, "").slice(0, 10) : e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    if (busy) return;
    setError("");
    const errs = validate(mode, f);
    setFieldErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const { user } =
        mode === "login"
          ? await api.login(f.email.trim(), f.password)
          : await api.register({ ...f, email: f.email.trim().toLowerCase(), full_name: f.full_name.trim(), language: lang });
      onAuthenticated(user);
    } catch (err) {
      if (err.body?.fields) setFieldErrors(err.body.fields);
      else setError(errorText(t, err.code));
    } finally {
      setBusy(false);
    }
  };

  const field = (name, label, props = {}) => (
    <div className="field">
      <label htmlFor={`auth-${name}`}>{label}</label>
      <input
        id={`auth-${name}`}
        value={f[name]}
        onChange={set(name)}
        aria-invalid={!!fieldErrors[name]}
        aria-describedby={fieldErrors[name] ? `auth-${name}-err` : undefined}
        {...props}
      />
      {fieldErrors[name] && (
        <p className="field-error" id={`auth-${name}-err`}>
          {errorText(t, fieldErrors[name])}
        </p>
      )}
    </div>
  );

  return (
    <div className="auth">
      <section className="auth-hero">
        <div className="auth-top">
          <span className="brand-mark large">
            <IconTooth size={30} />
          </span>
          <LanguageSelect compact />
        </div>
        <h1>{t("auth.welcome")}</h1>
        <p>{t("auth.welcome_text")}</p>
        <p className="auth-note">
          <IconShield size={18} /> {t("auth.not_diagnosis")}
        </p>
      </section>

      <section className="auth-card card">
        <div className="tabs" role="tablist">
          {["login", "register"].map((m) => (
            <button
              key={m}
              role="tab"
              type="button"
              aria-selected={mode === m}
              className={mode === m ? "active" : ""}
              onClick={() => {
                setMode(m);
                setFieldErrors({});
                setError("");
              }}
            >
              {t(m === "login" ? "auth.login" : "auth.register")}
            </button>
          ))}
        </div>

        <form onSubmit={submit} noValidate>
          {mode === "register" && field("full_name", t("auth.full_name"), { autoComplete: "name" })}
          {field("email", t("auth.email"), { type: "email", autoComplete: "email", placeholder: "name@gmail.com" })}
          {mode === "register" &&
            field("mobile", t("auth.mobile"), { inputMode: "numeric", autoComplete: "tel-national", placeholder: "98XXXXXXXX" })}
          {field("password", t("auth.password"), {
            type: "password",
            autoComplete: mode === "login" ? "current-password" : "new-password",
          })}
          {mode === "register" && <p className="hint">{t("auth.password_hint")}</p>}
          {error && (
            <p className="alert alert-error" role="alert">
              {error}
            </p>
          )}
          <button className="btn btn-primary btn-block" type="submit" disabled={busy}>
            {busy ? t("common.loading") : t(mode === "login" ? "auth.submit_login" : "auth.submit_register")}
          </button>
        </form>

        <p className="switch">
          {t(mode === "login" ? "auth.no_account" : "auth.have_account")}{" "}
          <button type="button" className="link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {t(mode === "login" ? "auth.register" : "auth.login")}
          </button>
        </p>
      </section>
    </div>
  );
}
