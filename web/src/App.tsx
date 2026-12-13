import { useEffect, useState } from "react";
import { Route, Routes, useLocation, Link } from "react-router-dom";
import { Header } from "./components/Header";
import { CommandPalette } from "./components/CommandPalette";
import KarthikPage from "./pages/KarthikPage";
import FamilyPage from "./pages/FamilyPage";
import SummaryPage from "./pages/SummaryPage";
import { EmptyState } from "./components/ui";

export default function App() {
  const [palette, setPalette] = useState(false);
  const loc = useLocation();

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((o) => !o); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);
  useEffect(() => { window.scrollTo(0, 0); }, [loc.pathname]);

  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-ctl focus:bg-surface focus:px-3 focus:py-2">Skip to content</a>
      <Header onOpenPalette={() => setPalette(true)} />
      <main id="main" className="print-page mx-auto max-w-[1320px] px-4 pb-16 pt-4 sm:px-6 sm:pt-6">
        <Routes>
          <Route path="/" element={<KarthikPage />} />
          <Route path="/family/demo" element={<FamilyPage />} />
          <Route path="/summary" element={<SummaryPage />} />
          <Route path="*" element={<EmptyState title="Page not found" body={<Link className="text-accent underline" to="/">Back to the dashboard</Link>} />} />
        </Routes>
      </main>
      <CommandPalette open={palette} onOpenChange={setPalette} />
    </div>
  );
}
