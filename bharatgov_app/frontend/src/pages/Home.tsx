import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Icon, type IconName } from "../components/Icon";
import { LogoMark } from "../components/Logo";
import { markOnboardingSeen, onboardingSeen } from "../lib/answers";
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

function Landing() {
  const { t, lang, setLang } = useI18n();
  const nav = useNavigate();
  return (
    <div className="page">
      <section className="hero reveal">
        <p className="muted small" style={{ fontWeight: 600, color: "var(--brand)" }}>{t("tagline")}</p>
        <h1 className="mt-3">{t("hero_title")}</h1>
        <p className="lead">{t("hero_lead")}</p>
        <div className="hero-actions">
          <Link to="/check" className="btn btn-primary">{t("cta_find")}<Icon name="arrowRight" size={18} /></Link>
          <Link to="/discover" className="btn btn-secondary">{t("cta_explore")}</Link>
        </div>
        <div className="mt-6">
          <p className="small muted" id="lang-h">{t("choose_lang")}</p>
          <div className="lang-pick" role="group" aria-labelledby="lang-h">
            {LANGS.map((l) => <button key={l.code} lang={l.code} className="lang-pill" aria-pressed={lang === l.code} onClick={() => setLang(l.code)}>{l.native}</button>)}
          </div>
        </div>
      </section>

      <section aria-labelledby="browse-h" className="mt-6">
        <h2 id="browse-h" className="h3" style={{ marginBottom: "var(--s3)" }}>{t("browse_by")}</h2>
        <div className="cat-grid reveal">
          {CATEGORIES.map((c) => (
            <button key={c.key} className="cat-tile" onClick={() => nav(`/discover?q=${encodeURIComponent(t(`q_${c.key}` as StrKey))}`)}>
              <Icon name={c.icon} size={22} />{t(`cat_${c.key}` as StrKey)}
            </button>
          ))}
        </div>
      </section>

      <section aria-labelledby="how-h">
        <h2 id="how-h" className="sr-only">{t("how_title")}</h2>
        <ol className="steps plain reveal" style={{ listStyle: "none" }}>
          {[1, 2, 3].map((i) => (
            <li key={i} className="step-item" style={{ border: "none", padding: 0 }}>
              <span className="step-num" aria-hidden="true">{i}</span>
              <div><h3>{t(`how_${i}_t` as StrKey)}</h3><p className="muted small mt-2">{t(`how_${i}_d` as StrKey)}</p></div>
            </li>
          ))}
        </ol>
      </section>

      <section className="trust">
        <Icon name="shieldCheck" size={24} />
        <div><h2 className="h3">{t("trust_t")}</h2><p className="muted small mt-2">{t("trust_d")}</p></div>
      </section>
    </div>
  );
}

const ONB: { icon: IconName | "logo"; k: 1 | 2 | 3 | 4 }[] = [{ icon: "logo", k: 1 }, { icon: "list", k: 2 }, { icon: "lightbulb", k: 3 }, { icon: "lock", k: 4 }];

export function Onboarding({ onDone }: { onDone: () => void }) {
  const { t, lang, setLang } = useI18n();
  const [i, setI] = useState(0);
  const [dir, setDir] = useState<"fwd" | "back">("fwd");
  const step = ONB[i];
  const last = i === ONB.length - 1;
  return (
    <div className="page narrow">
      <div className="onb">
        <div className="row-between">
          <div className="dots" aria-label={t("q_of", { i: i + 1, n: ONB.length })} role="img">{ONB.map((_, j) => <span key={j} className={j === i ? "on" : undefined} />)}</div>
          <button className="btn btn-quiet btn-sm" onClick={onDone}>{t("skip_intro")}</button>
        </div>
        <div key={i} className={dir === "fwd" ? "step-fwd" : "step-back"} style={{ marginTop: "var(--s7)" }} aria-live="polite">
          <div className="onb-illus">{step.icon === "logo" ? <LogoMark size={44} /> : <Icon name={step.icon} size={32} />}</div>
          <h1>{t(`onb_${step.k}_t` as StrKey)}</h1>
          <p className="lead mt-3">{t(`onb_${step.k}_d` as StrKey)}</p>
          {i === 0 && (
            <div className="lang-pick mt-5" role="group" aria-label={t("choose_lang")}>
              {LANGS.map((l) => <button key={l.code} lang={l.code} className="lang-pill" aria-pressed={lang === l.code} onClick={() => setLang(l.code)}>{l.native}</button>)}
            </div>
          )}
        </div>
        <div className="q-actions mt-6">
          {i > 0 && <button className="btn btn-quiet" onClick={() => { setDir("back"); setI(i - 1); }}><Icon name="arrowLeft" size={18} />{t("back")}</button>}
          <span className="spacer" />
          <button className="btn btn-primary" onClick={() => { if (last) onDone(); else { setDir("fwd"); setI(i + 1); } }}>
            {last ? t("get_started") : t("next")}<Icon name="arrowRight" size={18} />
          </button>
        </div>
      </div>
    </div>
  );
}
