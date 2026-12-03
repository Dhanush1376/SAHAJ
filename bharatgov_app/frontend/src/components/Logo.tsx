import { Link } from "react-router-dom";
import { BRAND } from "../brand";

/**
 * "The gateway": a heritage arch (the institution, made welcoming) with a road leading
 * through it to a four-point star (the benefit you are entitled to). Fine line art on a rounded tile.
 * Same geometry as public/brand/*.svg (scripts/make_brand_assets.py) — change both together.
 * Original mark; not a government emblem or any official symbol.
 */
export const MARK = {
  outer: "M16 52V30A16 16 0 0 1 48 30V52",
  inner: "M22 52V30A10 10 0 0 1 42 30V52",
  voussoirs: "M23.34 25L18.14 22M27 21.34L24 16.14M32 20V14M37 21.34L40 16.14M40.66 25L45.86 22",
  ground: "M10 52H54",
  path: "M24.5 52L30.8 35.5M39.5 52L33.2 35.5",
  steps: "M32 49.5V46M32 42.6V40.2M32 37.8V36.8",
  star: "M32 21.8L32.92 26.08L37.2 27L32.92 27.92L32 32.2L31.08 27.92L26.8 27L31.08 26.08Z",
};

type Variant = "tile" | "light" | "mono" | "knockout";

/**
 * tile     — cream line art on the maroon tile (default)
 * light    — maroon line art on a white tile (for dark backgrounds or app stores)
 * knockout — maroon line art, no tile
 * mono     — single colour (currentColor), no tile
 */
export function LogoMark({ size = 32, variant = "tile", title }: { size?: number; variant?: Variant; title?: string }) {
  const c = BRAND.colors;
  const tileFill = variant === "tile" ? c.primary : variant === "light" ? "#FFFFFF" : null;
  const line = variant === "tile" ? c.cream : variant === "mono" ? "currentColor" : c.primary;
  const star = variant === "mono" ? "currentColor" : variant === "tile" ? c.gold : c.goldDeep;
  const small = size <= 24; // drop the fine detail so the mark stays legible at favicon sizes
  const w = small ? 3.6 : size <= 40 ? 2.6 : 2.2;
  const fine = size <= 40 ? 1.7 : 1.4;
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" role={title ? "img" : undefined} aria-label={title} aria-hidden={title ? undefined : true} focusable="false" className="logo-mark">
      {tileFill && <rect width="64" height="64" rx="15" fill={tileFill} />}
      <g fill="none" stroke={line} strokeLinecap="round" strokeLinejoin="round">
        <path d={MARK.outer} strokeWidth={w} />
        {!small && <path d={MARK.inner} strokeWidth={fine} />}
        {!small && <path d={MARK.voussoirs} strokeWidth={fine} />}
        <path d={MARK.ground} strokeWidth={w} />
        <path d={MARK.path} strokeWidth={small ? w : fine} />
        {!small && <path d={MARK.steps} strokeWidth={fine} />}
      </g>
      <path d={MARK.star} fill={star} transform={small ? "translate(32 27) scale(1.5) translate(-32 -27)" : undefined} />
    </svg>
  );
}

export function Logo({ to = "/", compact = false }: { to?: string; compact?: boolean }) {
  return (
    <Link to={to} className="logo" aria-label={`${BRAND.name} home`}>
      <LogoMark size={34} />
      {!compact && <span className="logo-word" aria-hidden="true">{BRAND.name}</span>}
    </Link>
  );
}
