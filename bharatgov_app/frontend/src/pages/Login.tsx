import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ErrorState } from "../components/citizen";
import { LogoMark } from "../components/Logo";
import { login, register } from "../lib/api";
import { useAction } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

export function Login() {
  const { t } = useI18n();
  const nav = useNavigate();
  const loc = useLocation();
  const from = (loc.state as { from?: string } | null)?.from;
  const [mode, setMode] = useState<"login" | "register">("login");
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [name, setName] = useState("");
  const { busy, error, run, setError } = useAction();
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const user = await run(() => (mode === "login" ? login(u, p) : register(u, p, name)));
    if (!user) return;
    if (user.role === "admin") nav("/admin");
    else if (user.role === "reviewer") nav("/review");
    else nav(from && from !== "/login" ? from : "/my", { replace: true });
  };
  const switchTo = (m: "login" | "register") => { setError(null); setMode(m); };
  return (
    <div className="page narrow">
      <div className="auth">
        <div className="auth-card">
          <LogoMark size={40} />
          <h1 className="mt-5">{mode === "login" ? t("signin_title") : t("register_title")}</h1>
          <p className="muted small mt-2">{mode === "login" ? t("signin_lead") : t("register_lead")}</p>
          <div className="seg" role="group" aria-label={`${t("signin")} / ${t("create")}`}>
            <button type="button" aria-pressed={mode === "login"} onClick={() => switchTo("login")}>{t("signin")}</button>
            <button type="button" aria-pressed={mode === "register"} onClick={() => switchTo("register")}>{t("create")}</button>
          </div>
          <form onSubmit={submit} className="stack mt-5" key={mode}>
            <div className="field"><label htmlFor="u">{t("username")}</label><input id="u" autoComplete="username" required minLength={3} value={u} onChange={(e) => setU(e.target.value)} /></div>
            {mode === "register" && <div className="field"><label htmlFor="n">{t("display_name")}</label><input id="n" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} /></div>}
            <div className="field"><label htmlFor="p">{t("password")}</label>
              <input id="p" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={8} value={p} onChange={(e) => setP(e.target.value)} aria-describedby={mode === "register" ? "pw-hint" : undefined} />
              {mode === "register" && <small id="pw-hint" className="hint">{t("pw_hint")}</small>}</div>
            <ErrorState message={error} />
            <button className="btn btn-primary btn-block btn-lg mt-2" disabled={busy}>{busy && <span className="spinner" aria-hidden="true" />}{mode === "login" ? t("signin") : t("create")}</button>
          </form>
          <p className="small mt-5" style={{ textAlign: "center" }}>
            {mode === "login" ? t("no_account") : t("have_account")}{" "}
            <button className="btn-link" onClick={() => switchTo(mode === "login" ? "register" : "login")}>{mode === "login" ? t("create") : t("signin")}</button>
          </p>
          <p className="hint mt-5" style={{ borderTop: "1px solid var(--divider)", paddingTop: "var(--s4)" }}>{t("demo_accounts")}</p>
        </div>
      </div>
    </div>
  );
}
