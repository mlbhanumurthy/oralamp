import { useState } from "react";
import { api } from "../api.js";
import { LanguageSelect, useApp } from "../context.jsx";
import { errorText, useI18n } from "../i18n.jsx";
import { IconLogOut, IconUser } from "../icons.jsx";
import { navigate } from "../router.jsx";

export default function ProfilePage() {
  const { t, formatDate } = useI18n();
  const { user, resetSession } = useApp();
  const [pw, setPw] = useState({ current: "", next: "" });
  const [pwErrors, setPwErrors] = useState({});
  const [pwMessage, setPwMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const changePassword = async (e) => {
    e.preventDefault();
    if (busy) return;
    setPwErrors({});
    setPwMessage("");
    const errs = {};
    if (!pw.current) errs.current_password = "current_password_wrong";
    if (pw.next.length < 8) errs.new_password = "password_length";
    else if (!/[A-Za-z]/.test(pw.next) || !/\d/.test(pw.next)) errs.new_password = "password_letters_digits";
    if (Object.keys(errs).length) return setPwErrors(errs);
    setBusy(true);
    try {
      await api.changePassword(pw.current, pw.next);
      setPw({ current: "", next: "" });
      setPwMessage(t("profile.password_changed"));
    } catch (err) {
      if (err.body?.fields) setPwErrors(err.body.fields);
      else setPwErrors({ new_password: err.code });
    } finally {
      setBusy(false);
    }
  };

  const logout = async () => {
    try {
      await api.logout();
    } finally {
      resetSession();
      navigate("/");
    }
  };

  return (
    <div className="page">
      <header className="page-head">
        <h1>{t("profile.title")}</h1>
      </header>

      <section className="card profile-card">
        <span className="avatar">
          <IconUser size={28} />
        </span>
        <div>
          <h2>{user.full_name}</h2>
          <p className="muted">{user.email}</p>
          <p className="muted">+91 {user.mobile}</p>
          <p className="muted small">{t("profile.member_since", { date: formatDate(user.created_at) })}</p>
        </div>
      </section>

      <section className="card">
        <h2>{t("profile.language")}</h2>
        <LanguageSelect />
      </section>

      <section className="card">
        <h2>{t("profile.change_password")}</h2>
        <form onSubmit={changePassword} noValidate className="stack">
          <div className="field">
            <label htmlFor="pw-current">{t("profile.current_password")}</label>
            <input
              id="pw-current"
              type="password"
              autoComplete="current-password"
              value={pw.current}
              onChange={(e) => setPw({ ...pw, current: e.target.value })}
            />
            {pwErrors.current_password && <p className="field-error">{errorText(t, pwErrors.current_password)}</p>}
          </div>
          <div className="field">
            <label htmlFor="pw-new">{t("profile.new_password")}</label>
            <input
              id="pw-new"
              type="password"
              autoComplete="new-password"
              value={pw.next}
              onChange={(e) => setPw({ ...pw, next: e.target.value })}
            />
            <p className="hint">{t("auth.password_hint")}</p>
            {pwErrors.new_password && <p className="field-error">{errorText(t, pwErrors.new_password)}</p>}
          </div>
          {pwMessage && (
            <p className="alert alert-ok" role="status">
              {pwMessage}
            </p>
          )}
          <button className="btn btn-primary" type="submit" disabled={busy}>
            {t("profile.save_password")}
          </button>
        </form>
      </section>

      <button className="btn btn-danger-outline btn-block" type="button" onClick={logout}>
        <IconLogOut size={18} /> {t("profile.logout")}
      </button>
    </div>
  );
}
