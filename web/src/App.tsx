import { useEffect } from "react";
import { Route, Routes, useLocation, Link } from "react-router-dom";
import { Compass } from "lucide-react";
import { Header } from "./components/Header";
import { ToastProvider } from "./components/Toast";
import KarthikPage from "./pages/KarthikPage";
import FamilyPage from "./pages/FamilyPage";
import SummaryPage from "./pages/SummaryPage";
import SettingsPage from "./pages/SettingsPage";
import { Card, EmptyState } from "./components/ui";

const TITLES: Record<string, string> = { "/": "Overview", "/family": "Family", "/summary": "Summary", "/settings": "Settings" };

export default function App() {
  const loc = useLocation();

  useEffect(() => {
    window.scrollTo(0, 0);
    const key = loc.pathname.startsWith("/family") ? "/family" : loc.pathname;
    document.title = `${TITLES[key] ?? "Not found"} · Anchorline Pilot`;
  }, [loc.pathname]);

  return (
    <ToastProvider>
      <div className="min-h-screen">
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-ctl focus:bg-surface focus:px-3 focus:py-2 focus:shadow-pop">Skip to content</a>
        <Header />
        <main id="main" className="print-page mx-auto max-w-[1200px] px-4 pb-28 pt-6 sm:px-6 sm:pt-8 md:pb-20">
          <Routes>
            <Route path="/" element={<KarthikPage />} />
            <Route path="/family" element={<FamilyPage />} />
            <Route path="/family/:id" element={<FamilyPage />} />
            <Route path="/summary" element={<SummaryPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Card className="mx-auto max-w-lg"><EmptyState icon={Compass} title="Page not found" body={<Link className="font-medium text-accent hover:underline" to="/">Back to the overview</Link>} /></Card>} />
          </Routes>
        </main>
      </div>
    </ToastProvider>
  );
}
