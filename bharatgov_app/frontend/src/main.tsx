import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import { App } from "./App";
import { BRAND } from "./brand";
import "./styles.css";

document.title = `${BRAND.name} — ${BRAND.tagline}`;
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
