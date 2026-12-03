import { Component, type ReactNode } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Icon } from "./components/Icon";
import { ToastProvider } from "./components/overlay";
import { RequireRole, Shell } from "./components/Shell";
import { I18nProvider, useI18n } from "./lib/i18n";
import { Admin } from "./pages/Admin";
import { Check } from "./pages/Check";
import { Discover } from "./pages/Discover";
import { Documents } from "./pages/Documents";
import { Home } from "./pages/Home";
import { Login } from "./pages/Login";
import { MySchemes } from "./pages/MySchemes";
import { Profile } from "./pages/Profile";
import { Review } from "./pages/Review";
import { SchemeDetailPage } from "./pages/SchemeDetail";

/** Old BharatGov paths keep working (bookmarks, links in docs). */
function Redirect({ to }: { to: string }) {
  const loc = useLocation();
  return <Navigate to={`${to}${loc.search}`} replace />;
}

function NotFound() {
  const { t } = useI18n();
  return <div className="page narrow"><div className="empty"><span className="empty-icon"><Icon name="search" size={24} /></span><h3>{t("page_missing")}</h3><Link className="btn btn-primary" to="/">{t("go_home")}</Link></div></div>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Home />} />
        <Route path="discover" element={<Discover />} />
        <Route path="schemes" element={<Redirect to="/discover" />} />
        <Route path="schemes/:id" element={<SchemeDetailPage />} />
        <Route path="check" element={<Check />} />
        <Route path="documents" element={<Documents />} />
        <Route path="my" element={<MySchemes />} />
        <Route path="profile" element={<Profile />} />
        <Route path="login" element={<Login />} />
        <Route path="assistant" element={<Redirect to="/discover" />} />
        <Route path="eligibility" element={<Redirect to="/check" />} />
        <Route path="me" element={<Redirect to="/my" />} />
        <Route path="review" element={<RequireRole roles={["reviewer", "admin"]}><Review /></RequireRole>} />
        <Route path="admin" element={<RequireRole roles={["admin"]}><Admin /></RequireRole>} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

/** Shows a readable message instead of a blank page if a view fails to render. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="page narrow"><div className="alert alert-error" role="alert"><div><strong className="alert-title">This view could not be displayed</strong>
        <p>{this.state.error.message}</p><button className="btn btn-secondary btn-sm mt-2" onClick={() => this.setState({ error: null })}>Try again</button></div></div></div>
    );
  }
}

export function App() {
  return <I18nProvider><ToastProvider><BrowserRouter><ErrorBoundary><AppRoutes /></ErrorBoundary></BrowserRouter></ToastProvider></I18nProvider>;
}
