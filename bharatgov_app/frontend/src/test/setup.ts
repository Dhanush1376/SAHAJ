import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";
import { clearAnswers } from "../lib/answers";

// jsdom has no layout engine.
window.scrollTo = (() => {}) as typeof window.scrollTo;

afterEach(() => { cleanup(); clearAnswers(); sessionStorage.clear(); localStorage.clear(); });
