import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Icon, type IconName } from "../components/Icon";
import { LogoMark } from "../components/Logo";
import { markOnboardingSeen, onboardingSeen, useAnswers } from "../lib/answers";
import { useUser } from "../lib/hooks";
import { LANGS, useI18n, type StrKey } from "../lib/i18n";

export const CATEGORIES: { key: string; icon: IconName }[] = [
  { key: "education", icon: "book" }, { key: "farming", icon: "sprout" }, { key: "health", icon: "heart" }, { key: "housing", icon: "house" },
  { key: "women", icon: "person" }, { key: "jobs", icon: "briefcase" }, { key: "pension", icon: "hourglass" }, { key: "financial", icon: "wallet" },
];

export function Home() {
  const [showIntro, setShowIntro] = useState(() => !onboardingSeen());
  if (showIntro) return <Onboarding onDone={() => { markOnboardingSeen(); setShowIntro(false); }} />;
  return <Landing />;
}

function LanguagePills({ labelledBy }: { labelledBy?: string }) {
  const { lang, setLang, t } = useI18n();
  return (
    <div className="lang-pick" role="group" aria-labelledby={labelledBy} aria-label={labelledBy ? undefined : t("choose_lang")}>
      {LANGS.map((l) => <button key={l.code} lang={l.code} className="lang-pill" aria-pressed={lang === l.code} onClick={() => setLang(l.code)}>{l.native}</button>)}
    </div>
  );
}

function Landing() {
  const { t } = useI18n();
  const nav = useNavigate();
  const user = useUser();
  const answers = useAnswers();
  const answered = Object.keys(answers).length;
  const [q, setQ] = useState("");
  // The question can include personal details, so it travels in router state, never in the URL.
  const ask = (text: string) => { const s = text.trim(); if (s.length >= 2) nav("/discover", { state: { q: s } }); };

  return (
    <div className="page">
      <section className="hero" aria-labelledby="hero-h">
        <div className="hero-copy reveal">
          <p className="eyebrow">{t("tagline")}</p>
          <h1 id="hero-h" className="display">{t("hero_title")}</h1>
          <p className="lead">{t("hero_lead")}</p>
          <div className="hero-actions">
            <Link to="/check" className="btn btn-primary btn-lg">{t("cta_find")}<Icon name="arrowRight" size={18} /></Link>
            <Link to="/discover" className="btn btn-secondary btn-lg">{t("cta_explore")}</Link>
          </div>
          <form className="hero-search" role="search" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
            <label htmlFor="home-ask" className="label small">{t("hero_search_label")}</label>
            <div className="search">
              <Icon name="search" className="lead-icon" />
              <input id="home-ask" value={q} maxLength={600} onChange={(e) => setQ(e.target.value)} placeholder={t("search_ph")} autoComplete="off" enterKeyHint="search" />
              <button className="btn btn-secondary btn-sm" disabled={q.trim().length < 2} aria-label={t("search_btn")}><Icon name="arrowRight" size={16} /><span className="btn-label">{t("search_btn")}</span></button>
            </div>
          </form>
        </div>

        <aside className="hero-aside" aria-labelledby="how-h">
          <h2 id="how-h">{t("hero_aside_t")}</h2>
          <ol className="steps">
            {[1, 2, 3].map((i) => (
              <li key={i} className="step-item">
                <span className="step-num" aria-hidden="true">{i}</span>
                <div><h3 className="small" style={{ fontWeight: 600 }}>{t(`how_${i}_t` as StrKey)}</h3><p className="muted small">{t(`how_${i}_d` as StrKey)}</p></div>
              </li>
            ))}
          </ol>
          <div className="lang-row">
            <p className="small muted" id="lang-h">{t("choose_lang")}</p>
            <LanguagePills labelledBy="lang-h" />
          </div>
        </aside>
      </section>

      {(answered > 0 || user?.role === "citizen") && (
        <section className="callout" aria-labelledby="cont-h">
          <span className="callout-icon" aria-hidden="true"><Icon name={answered > 0 ? "clock" : "bookmark"} size={20} /></span>
          <div className="grow">
            <h2 id="cont-h" className="h3">{answered > 0 ? t("continue_title") : t("welcome_back")}</h2>
            <p className="small muted">{answered > 0 ? t("continue_d", { n: answered }) : t("home_saved_d")}</p>
          </div>
          {answered > 0
            ? <Link to="/check" className="btn btn-primary">{t("continue_btn")}<Icon name="arrowRight" size={16} /></Link>
            : <Link to="/my" className="btn btn-secondary">{t("nav_my")}<Icon name="arrowRight" size={16} /></Link>}
        </section>
      )}

      <section className="section" aria-labelledby="browse-h">
        <div className="section-head">
          <div><h2 id="browse-h">{t("browse_by")}</h2><p className="muted">{t("browse_lead")}</p></div>
          <Link to="/discover" className="btn btn-quiet btn-sm">{t("browse_all")}<Icon name="arrowRight" size={16} /></Link>
        </div>
        <div className="cat-grid reveal">
          {CATEGORIES.map((c) => (
            <button key={c.key} className="cat-tile" onClick={() => ask(t(`q_${c.key}` as StrKey))}>
              <span className="cat-icon" aria-hidden="true"><Icon name={c.icon} size={20} /></span>{t(`cat_${c.key}` as StrKey)}
            </button>
          ))}
        </div>
      </section>

      <section className="section" aria-labelledby="pr-h">
        <div className="section-head"><div><h2 id="pr-h">{t("principles_title")}</h2><p className="muted">{t("principles_lead")}</p></div></div>
        <div className="principles">
          {([["quote", 3], ["list", 2], ["lock", 4]] as [IconName, number][]).map(([icon, k]) => (
            <article key={k} className="principle">
              <span className="p-icon" aria-hidden="true"><Icon name={icon} size={20} /></span>
              <h3>{t(`onb_${k}_t` as StrKey)}</h3>
              <p className="muted small">{t(`onb_${k}_d` as StrKey)}</p>
            </article>
          ))}
        </div>
        <div className="trust">
          <Icon name="shieldCheck" size={24} />
          <div><h2 className="h3">{t("trust_t")}</h2><p className="muted small mt-1">{t("trust_d")}</p></div>
        </div>
      </section>
    </div>
  );
}

const ONB: { icon: IconName | "logo"; k: 1 | 2 | 3 | 4 }[] = [{ icon: "logo", k: 1 }, { icon: "list", k: 2 }, { icon: "lightbulb", k: 3 }, { icon: "lock", k: 4 }];

export function Onboarding({ onDone }: { onDone: () => void }) {
  const { t } = useI18n();
  const [i, setI] = useState(0);
  const [dir, setDir] = useState<"fwd" | "back">("fwd");
  const step = ONB[i];
  const last = i === ONB.length - 1;
  return (
    <div className="page narrow" style={{ maxWidth: "calc(560px + 2 * var(--gutter))" }}>
      <div className="onb">
        <div className="onb-card">
          <div className="row-between">
            <div className="dots" aria-label={t("q_of", { i: i + 1, n: ONB.length })} role="img">{ONB.map((_, j) => <span key={j} className={j === i ? "on" : undefined} />)}</div>
            <button className="btn btn-quiet btn-sm" onClick={onDone}>{t("skip_intro")}</button>
          </div>
          <div key={i} className={dir === "fwd" ? "step-fwd" : "step-back"} style={{ marginTop: "var(--s6)" }} aria-live="polite">
            <div className="onb-illus">{step.icon === "logo" ? <LogoMark size={40} /> : <Icon name={step.icon} size={28} />}</div>
            <h1>{t(`onb_${step.k}_t` as StrKey)}</h1>
            <p className="lead mt-3">{t(`onb_${step.k}_d` as StrKey)}</p>
            {i === 0 && <div className="mt-5"><LanguagePills /></div>}
          </div>
          <div className="q-actions">
            {i > 0 && <button className="btn btn-quiet" onClick={() => { setDir("back"); setI(i - 1); }}><Icon name="arrowLeft" size={18} />{t("back")}</button>}
            <span className="spacer" />
            <button className="btn btn-primary" onClick={() => { if (last) onDone(); else { setDir("fwd"); setI(i + 1); } }}>
              {last ? t("get_started") : t("next")}<Icon name="arrowRight" size={18} />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
