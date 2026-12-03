import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { BRAND } from "../brand";
import { logout } from "../lib/api";
import { useUser } from "../lib/hooks";
import { LANGS, TRANSLATION_REVIEWED, useI18n } from "../lib/i18n";
import { Icon, type IconName } from "./Icon";
import { Logo, LogoMark } from "./Logo";

const CITIZEN_NAV: { to: string; key: "nav_home" | "nav_discover" | "nav_my" | "nav_profile"; icon: IconName }[] = [
  { to: "/", key: "nav_home", icon: "home" },
  { to: "/discover", key: "nav_discover", icon: "search" },
  { to: "/my", key: "nav_my", icon: "bookmark" },
  { to: "/profile", key: "nav_profile", icon: "user" },
];

/** Closes a popover on outside click or Escape (focus returns to the trigger on Escape). */
function usePopover() {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent) {
        if (e.key !== "Escape") return;
        setOpen(false);
        wrap.current?.querySelector<HTMLElement>("[aria-haspopup]")?.focus();
      } else if (!wrap.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  return { open, setOpen, wrap };
}

function LanguageMenu() {
  const { lang, setLang, t } = useI18n();
  const { open, setOpen, wrap } = usePopover();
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
          {LANGS.some((l) => !TRANSLATION_REVIEWED[l.code]) && <p className="menu-note">{t("translation_note")}</p>}
        </div>
      )}
    </div>
  );
}

function AccountMenu() {
  const { t } = useI18n();
  const user = useUser()!;
  const nav = useNavigate();
  const { open, setOpen, wrap } = usePopover();
  const name = user.display_name || user.username;
  return (
    <div className="menu-wrap" ref={wrap}>
      <button className="pill-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)} aria-label={`${t("account")}: ${name}`}>
        <span className="avatar" aria-hidden="true">{name.slice(0, 1)}</span>
        <span className="hide-sm">{name}</span>
        <Icon name="chevronDown" size={16} />
      </button>
      {open && (
        <div className="menu" role="menu" aria-label={t("account")}>
          <div className="menu-head"><strong>{name}</strong><span>{t(`role_${user.role}`)}</span></div>
          {user.role === "citizen" && <>
            <Link role="menuitem" to="/my" onClick={() => setOpen(false)}>{t("nav_my")}<Icon name="bookmark" size={16} /></Link>
            <Link role="menuitem" to="/profile" onClick={() => setOpen(false)}>{t("nav_profile")}<Icon name="user" size={16} /></Link>
            <Link role="menuitem" to="/documents" onClick={() => setOpen(false)}>{t("check_certificate")}<Icon name="file" size={16} /></Link>
          </>}
          {user.role !== "citizen" && <>
            <Link role="menuitem" to="/review" onClick={() => setOpen(false)}>{t("nav_review")}<Icon name="file" size={16} /></Link>
            {user.role === "admin" && <Link role="menuitem" to="/admin" onClick={() => setOpen(false)}>{t("nav_admin")}<Icon name="user" size={16} /></Link>}
          </>}
          <button role="menuitem" onClick={async () => { setOpen(false); await logout(); nav("/"); }}>{t("signout")}<Icon name="arrowRight" size={16} /></button>
        </div>
      )}
    </div>
  );
}

export function Shell() {
  const { t } = useI18n();
  const user = useUser();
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
  const isStaff = user?.role === "reviewer" || user?.role === "admin";

  return (
    <div className={`app${staff ? " staff" : " has-bottomnav"}`}>
      <a href="#main" className="skip-link">{t("skip")}</a>
      <div className="demo-bar" role="note"><p className="demo-bar-inner"><Icon name="info" size={14} /><span>{t("demo_strip")}{!loc.pathname.startsWith("/check") && !staff && <> <Link className="demo-bar-link" to="/check#demo">{t("demo_try")} →</Link></>}</span></p></div>
      <header className="topbar">
        <div className="topbar-inner">
          <Logo to={staff ? (user?.role === "admin" ? "/admin" : "/review") : "/"} />
          {staff && <span className="staff-badge">{t("staff_area")}</span>}
          {!staff && (
            <nav className="topnav" aria-label="Main">
              {CITIZEN_NAV.map((n) => <NavLink key={n.to} to={n.to} className={isActive(n.to) ? "active" : undefined} aria-current={isActive(n.to) ? "page" : undefined}>{t(n.key)}</NavLink>)}
            </nav>
          )}
          <div className="topbar-tools">
            {isStaff && (
              <nav className="staff-links" aria-label="Staff">
                <NavLink to="/review" className={({ isActive: a }) => `pill-btn${a ? " active" : ""}`}>{t("nav_review")}</NavLink>
                {user.role === "admin" && <NavLink to="/admin" className={({ isActive: a }) => `pill-btn${a ? " active" : ""}`}>{t("nav_admin")}</NavLink>}
              </nav>
            )}
            <LanguageMenu />
            {user
              ? <AccountMenu />
              : loc.pathname !== "/login" && <Link className="pill-btn outlined" to="/login" state={{ from: loc.pathname + loc.search }}>{t("signin")}</Link>}
            {!staff && !loc.pathname.startsWith("/check") && <Link className="btn btn-primary btn-sm header-cta" to="/check">{t("nav_check")}</Link>}
          </div>
        </div>
      </header>
      <main id="main" ref={mainRef} tabIndex={-1}>
        <div key={loc.pathname} className="page-enter"><Outlet /></div>
      </main>
      <footer className="footer">
        <div className="footer-inner">
          <div className="footer-brand">
            <div className="row" style={{ gap: 10 }}><LogoMark size={26} /><strong style={{ color: "var(--ink)", fontSize: "1.0625rem", letterSpacing: "-0.02em" }}>{BRAND.name}</strong></div>
            <p>{t("footer_1")}</p>
          </div>
          {!staff && (
            <nav aria-labelledby="ft-use">
              <h2 id="ft-use">{t("footer_use")}</h2>
              <ul>
                <li><Link to="/check">{t("nav_check")}</Link></li>
                <li><Link to="/discover">{t("nav_discover")}</Link></li>
                <li><Link to="/documents">{t("check_certificate")}</Link></li>
              </ul>
            </nav>
          )}
          {!staff && (
            <nav aria-labelledby="ft-you">
              <h2 id="ft-you">{t("footer_you")}</h2>
              <ul>
                <li><Link to="/my">{t("nav_my")}</Link></li>
                <li><Link to="/profile">{t("nav_profile")}</Link></li>
                {!user && <li><Link to="/login">{t("signin")}</Link></li>}
              </ul>
            </nav>
          )}
          <div className="footer-legal">
            <p>{t("footer_2")}</p>
            <p>{t("footer_3")}</p>
          </div>
        </div>
      </footer>
      {!staff && (
        <nav className="bottomnav" aria-label="Main">
          <ul>
            {CITIZEN_NAV.map((n) => (
              <li key={n.to}>
                <NavLink to={n.to} className={isActive(n.to) ? "active" : undefined} aria-current={isActive(n.to) ? "page" : undefined}>
                  <span className="nav-icon"><Icon name={n.icon} size={22} filled={false} /></span>
                  <span>{t(n.key)}</span>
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
  if (!user) return <div className="page narrow"><div className="empty"><span className="empty-icon"><Icon name="lock" size={26} /></span><h1 className="h3">{t("signin_needed")}</h1>
    <Link className="btn btn-primary" to="/login" state={{ from: loc.pathname + loc.search }}>{t("signin")}</Link></div></div>;
  if (!roles.includes(user.role)) return <div className="page narrow"><div className="empty"><span className="empty-icon"><Icon name="lock" size={26} /></span><h1 className="h3">{t("not_allowed")}</h1>
    <Link className="btn btn-secondary" to="/">{t("go_home")}</Link></div></div>;
  return <>{children}</>;
}
