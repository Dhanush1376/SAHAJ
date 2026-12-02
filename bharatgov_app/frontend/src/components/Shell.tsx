import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { logout } from "../lib/api";
import { useUser } from "../lib/hooks";
import { LANGS, TRANSLATION_REVIEWED, useI18n } from "../lib/i18n";
import { Icon, type IconName } from "./Icon";
import { Logo } from "./Logo";

const CITIZEN_NAV: { to: string; key: "nav_home" | "nav_discover" | "nav_my" | "nav_profile"; icon: IconName }[] = [
  { to: "/", key: "nav_home", icon: "home" },
  { to: "/discover", key: "nav_discover", icon: "search" },
  { to: "/my", key: "nav_my", icon: "bookmark" },
  { to: "/profile", key: "nav_profile", icon: "user" },
];

function LanguageMenu() {
  const { lang, setLang, t } = useI18n();
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !wrap.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  const current = LANGS.find((l) => l.code === lang)!;
  return (
    <div className="menu-wrap" ref={wrap}>
      <button className="pill-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)} aria-label={`${t("language")}: ${current.native}`}>
        <Icon name="globe" size={18} /><span className="hide-xs">{current.native}</span>
      </button>
      {open && (
        <div className="menu" role="menu" aria-label={t("language")}>
          {LANGS.map((l) => (
            <button key={l.code} role="menuitemradio" aria-checked={l.code === lang} lang={l.code}
              onClick={() => { setLang(l.code); setOpen(false); }}>
              {l.native}{l.code === lang && <Icon name="check" size={18} />}
            </button>
          ))}
          {!TRANSLATION_REVIEWED.hi && <p className="menu-note">{t("translation_note")}</p>}
        </div>
      )}
    </div>
  );
}

export function Shell() {
  const { t } = useI18n();
  const user = useUser();
  const nav = useNavigate();
  const loc = useLocation();
  const staff = loc.pathname.startsWith("/review") || loc.pathname.startsWith("/admin");
  const mainRef = useRef<HTMLElement>(null);
  const first = useRef(true);

  // On navigation: back to top, focus moves to the new page for screen-reader users (not on first load).
  useEffect(() => {
    window.scrollTo(0, 0);
    if (first.current) { first.current = false; return; }
    mainRef.current?.focus({ preventScroll: true });
  }, [loc.pathname]);

  const isActive = (to: string) => (to === "/" ? loc.pathname === "/" : loc.pathname.startsWith(to) || (to === "/discover" && loc.pathname.startsWith("/schemes")));

  return (
    <div className={`app${staff ? " staff" : " has-bottomnav"}`}>
      <a href="#main" className="skip-link">{t("skip")}</a>
      <header className="topbar">
        <div className="topbar-inner">
          <Logo />
          {!staff && (
            <nav className="topnav" aria-label="Main">
              {CITIZEN_NAV.map((n) => <NavLink key={n.to} to={n.to} className={isActive(n.to) ? "active" : undefined} aria-current={isActive(n.to) ? "page" : undefined}>{t(n.key)}</NavLink>)}
            </nav>
          )}
          <div className="topbar-tools">
            {(user?.role === "reviewer" || user?.role === "admin") && (
              <nav className="staff-links" aria-label="Staff">
                <NavLink to="/review" className="pill-btn">{t("nav_review")}</NavLink>
                {user.role === "admin" && <NavLink to="/admin" className="pill-btn">{t("nav_admin")}</NavLink>}
              </nav>
            )}
            <LanguageMenu />
            {user
              ? <button className="pill-btn" onClick={async () => { await logout(); nav("/"); }} title={user.display_name || user.username}>{t("signout")}</button>
              : <Link className="pill-btn" to="/login" state={{ from: loc.pathname + loc.search }}>{t("signin")}</Link>}
          </div>
        </div>
        <p className="demo-strip" role="note"><Icon name="info" size={14} />{t("demo_strip")}</p>
      </header>
      <main id="main" ref={mainRef} tabIndex={-1}>
        <div key={loc.pathname} className="page-enter"><Outlet /></div>
      </main>
      <footer className="footer">
        <p>{t("footer_1")}</p>
        <p>{t("footer_2")}</p>
      </footer>
      {!staff && (
        <nav className="bottomnav" aria-label="Main">
          <ul>
            {CITIZEN_NAV.map((n) => (
              <li key={n.to}>
                <NavLink to={n.to} className={isActive(n.to) ? "active" : undefined} aria-current={isActive(n.to) ? "page" : undefined}>
                  <Icon name={n.icon} size={22} filled={false} />
                  <span>{t(n.key)}</span>
                  <span className="nav-ind" aria-hidden="true" />
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </div>
  );
}

export function RequireRole({ roles, children }: { roles: string[]; children: ReactNode }) {
  const user = useUser();
  const { t } = useI18n();
  const loc = useLocation();
  if (!user) return <div className="page narrow"><div className="empty"><Icon name="lock" size={32} /><h1 className="h3">{t("signin_needed")}</h1>
    <Link className="btn btn-primary" to="/login" state={{ from: loc.pathname + loc.search }}>{t("signin")}</Link></div></div>;
  if (!roles.includes(user.role)) return <div className="page narrow"><div className="empty"><Icon name="lock" size={32} /><h1 className="h3">{t("not_allowed")}</h1>
    <Link className="btn btn-secondary" to="/">{t("go_home")}</Link></div></div>;
  return <>{children}</>;
}
