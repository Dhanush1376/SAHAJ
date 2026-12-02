import { Link } from "react-router-dom";

/** Original SAHAJ mark: a burgundy rounded square with a single flowing "S" line. Not an emblem or official mark. */
export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <rect width="32" height="32" rx="9" fill="#702632" />
      <path d="M21.2 10.6c-1.2-1.3-3-2.1-5.1-2.1-2.9 0-5 1.6-5 3.8 0 2.3 2.1 3.1 5 3.7 2.9.6 5 1.5 5 3.8 0 2.2-2.1 3.7-5 3.7-2.1 0-4-.8-5.2-2.2"
        fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}

export function Logo() {
  return (
    <Link to="/" className="logo" aria-label="SAHAJ home">
      <LogoMark />
      <span className="logo-word" aria-hidden="true">SAHAJ</span>
    </Link>
  );
}
