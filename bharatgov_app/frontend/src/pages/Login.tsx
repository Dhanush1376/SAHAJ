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
  return (
    <div className="page narrow">
      <div className="step-fwd" key={mode}>
        <div style={{ marginTop: "var(--s5)" }}><LogoMark size={44} /></div>
        <h1 className="mt-4">{mode === "login" ? t("signin_title") : t("register_title")}</h1>
        <form onSubmit={submit} className="stack mt-5">
          <div className="field"><label htmlFor="u">{t("username")}</label><input id="u" autoComplete="username" required minLength={3} value={u} onChange={(e) => setU(e.target.value)} /></div>
          {mode === "register" && <div className="field"><label htmlFor="n">{t("display_name")}</label><input id="n" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} /></div>}
          <div className="field"><label htmlFor="p">{t("password")}</label>
            <input id="p" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={8} value={p} onChange={(e) => setP(e.target.value)} aria-describedby={mode === "register" ? "pw-hint" : undefined} />
            {mode === "register" && <small id="pw-hint" className="hint">{t("pw_hint")}</small>}</div>
          <ErrorState message={error} />
          <button className="btn btn-primary btn-block" disabled={busy}>{busy && <span className="spinner" aria-hidden="true" />}{mode === "login" ? t("signin") : t("create")}</button>
        </form>
        <p className="small mt-4" style={{ textAlign: "center" }}>
          {mode === "login" ? t("no_account") : t("have_account")}{" "}
          <button className="btn-link" onClick={() => { setError(null); setMode(mode === "login" ? "register" : "login"); }}>{mode === "login" ? t("create") : t("signin")}</button>
        </p>
        <p className="hint mt-6">{t("demo_accounts")}</p>
      </div>
    </div>
  );
}
