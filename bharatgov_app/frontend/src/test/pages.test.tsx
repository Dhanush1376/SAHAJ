import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "../App";
import { BRAND } from "../brand";
import { ToastProvider } from "../components/overlay";
import { setAuth } from "../lib/api";
import { I18nProvider } from "../lib/i18n";
import { elig, mockFetch, searchResponse } from "./fixtures";

const renderAt = (path: string) => render(<I18nProvider><ToastProvider><MemoryRouter initialEntries={[path]}><AppRoutes /></MemoryRouter></ToastProvider></I18nProvider>);
const asRole = (role: "citizen" | "reviewer" | "admin") => setAuth({ access_token: "a", refresh_token: "r".repeat(30), expires_in: 900, user: { user_id: "u1", username: role, role } });
afterEach(() => { setAuth(null); vi.unstubAllGlobals(); });

const ATTRS = [
  { name: "age", type: "integer", label: "Age", question: "How old are you (in years)?", options: null, sensitive: false, unit: "years" },
  { name: "state", type: "enum", label: "State of residence", question: "Which state do you live in?", options: ["Punjab", "Haryana"], sensitive: false },
  { name: "annual_income", type: "number", label: "Annual family income (₹)", question: "What is your family's total annual income?", options: null, sensitive: false, unit: "INR" },
  { name: "category", type: "enum", label: "Social category", question: "Which social category?", options: ["sc", "general"], sensitive: true },
];
const SCHEMES = { total: 1, page: 1, page_size: 100, items: [searchResponse().results[0].scheme] };

describe("shell", () => {
  it("shows the sample-data strip, four-item bottom navigation and no staff links for visitors", () => {
    mockFetch({});
    renderAt("/discover");
    expect(screen.getByText(/not official government schemes/)).toBeInTheDocument();
    const bottom = screen.getAllByRole("navigation", { name: "Main" }).find((n) => n.classList.contains("bottomnav"))!;
    expect(bottom.querySelectorAll("a")).toHaveLength(4);
    expect(screen.queryByRole("link", { name: "Admin" })).toBeNull();
    expect(screen.getByText(/not a government website/)).toBeInTheDocument();
  });
  it("first visit offers a skippable introduction", async () => {
    mockFetch({});
    renderAt("/");
    expect(screen.getByRole("heading", { name: `Welcome to ${BRAND.name}` })).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Skip" }));
    expect(screen.getByRole("heading", { name: /eligible for more help/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Find schemes for me/ })).toHaveAttribute("href", "/check");
  });
  it("keeps staff pages behind roles", () => {
    mockFetch({});
    asRole("citizen");
    renderAt("/admin");
    expect(screen.getByText("This page isn't available for your account.")).toBeInTheDocument();
  });
});

describe("discover (search with the assistant built in)", () => {
  it("shows a cited answer, human status, and asks one follow-up question that re-evaluates", async () => {
    const calls = mockFetch({
      "GET /api/attributes": ATTRS,
      "GET /api/schemes": SCHEMES,
      "POST /api/search": searchResponse(),
      "POST /api/eligibility/follow-up": { session_id: "s1", profile: {}, profile_change: { change_type: "extension", changed: ["annual_income"], previous: {} },
        eligibility: [elig("T")], stability: [{ scheme_id: "DEMO-PB-OAP-01", before: "U", after: "T" }] },
    });
    const user = userEvent.setup();
    renderAt("/discover");
    await user.type(screen.getByLabelText("Describe what you need"), "old age pension in Punjab");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("An eligible senior citizen receives a pension.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sources 1" })).toHaveAttribute("href", "#src-C1-en");
    expect(screen.getByText(/left out some sentences/)).toBeInTheDocument();
    expect(screen.getByText("We need a little more information")).toBeInTheDocument();
    const main = document.querySelector("main")!.textContent!;
    expect(main).not.toMatch(/DEMO-PB-OAP-01|x_sim|LambdaMART|SHAP|%/); // no raw ids, features or percentages

    expect(screen.getByRole("heading", { name: "One more question" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Annual family income (₹)"), "180000");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.getByText("You meet the listed conditions")).toBeInTheDocument());
    const fu = calls.find((c) => c.url === "/api/eligibility/follow-up")!;
    expect(fu.body).toMatchObject({ session_id: "s1", answers: { annual_income: 180000 } });
  });

  it("shows API errors with a retry instead of failing silently", async () => {
    mockFetch({ "GET /api/schemes": SCHEMES, "POST /api/search": () => new Response(JSON.stringify({ detail: "Too many requests" }), { status: 429 }) });
    const user = userEvent.setup();
    renderAt("/discover");
    await user.type(screen.getByLabelText("Describe what you need"), "pension");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many requests");
    expect(screen.getByRole("button", { name: /Try again/ })).toBeInTheDocument();
  });
});

describe("eligibility check (/check)", () => {
  it("asks one needed question at a time and sends only what was answered", async () => {
    const calls = mockFetch({
      "GET /api/attributes": ATTRS,
      "GET /api/schemes": SCHEMES,
      "POST /api/eligibility/evaluate": (b: unknown) => {
        const p = (b as { profile: Record<string, unknown> }).profile;
        if (p.age === undefined) return elig("U", { missing_attributes: ["age", "annual_income"], trace: [] });
        return elig("T");
      },
    });
    const user = userEvent.setup();
    renderAt("/check");
    expect(await screen.findByRole("heading", { name: "How old are you (in years)?" })).toBeInTheDocument();
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
    expect(screen.queryByText("Which social category?")).toBeNull(); // not needed by any rule -> never asked
    await user.type(screen.getByLabelText("Age"), "67");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("heading", { name: "We found schemes that may help you." })).toBeInTheDocument();
    const last = calls.filter((c) => c.url === "/api/eligibility/evaluate").pop()!;
    expect(last.body).toEqual({ scheme_id: "DEMO-PB-OAP-01", profile: { age: 67 }, lang: "en" });
    expect(screen.getByText(/final decision is made by the relevant government authority/)).toBeInTheDocument();
  });
});

describe("documents", () => {
  it("needs sign-in, then consent, before any upload is possible", async () => {
    mockFetch({});
    const { unmount } = renderAt("/documents");
    expect(screen.getByRole("heading", { name: "Sign in to check a certificate" })).toBeInTheDocument();
    unmount();
    mockFetch({
      "GET /api/documents/consent": { version: "v1", text: "We will read the fields.", disclaimer: "d", accepted_types: ["application/pdf", "image/png"], max_mb: 10, retention_days: 90 },
      "GET /api/schemes": SCHEMES, "GET /api/attributes": ATTRS, "GET /api/documents": [],
    });
    asRole("citizen");
    const user = userEvent.setup();
    renderAt("/documents?scheme=DEMO-PB-OAP-01");
    const cont = await screen.findByRole("button", { name: "Continue" });
    expect(cont).toBeDisabled();
    await user.click(screen.getByLabelText("I agree"));
    await user.click(cont);
    expect(screen.getByRole("button", { name: "Take a photo" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Select a PDF" })).toBeInTheDocument();
    expect(screen.getByText(/does not confirm that a certificate is genuine/)).toBeInTheDocument();
    expect(screen.getByText(/do not establish forgery or fraud/)).toBeInTheDocument();
  });
});
