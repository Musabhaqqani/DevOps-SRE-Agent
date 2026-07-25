import React, { useEffect, useState } from "react";
import AppShell from "./layout/AppShell";
import LibraryPage from "./pages/LibraryPage";
import UploadsPage from "./pages/UploadsPage";
import IncidentsPage from "./pages/IncidentsPage";
import PullRequestsPage from "./pages/PullRequestsPage";
import { UploadsProvider } from "./context/UploadsContext";
import { IncidentsProvider } from "./context/IncidentsContext";
import { useHashRoute } from "./lib/useHashRoute";
import OnboardingTour from "./components/onboarding/OnboardingTour";

const PAGES = {
  uploads: UploadsPage,
  incidents: IncidentsPage,
  "pull-requests": PullRequestsPage,
};

const TOUR_SEEN_KEY = "vodline-onboarding-seen";

function App() {
  const [route, navigate, routeParam] = useHashRoute();
  const Page = PAGES[route];

  const [isTourOpen, setIsTourOpen] = useState(false);
  const [tourResetToken, setTourResetToken] = useState(0);

  useEffect(() => {
    let seen = true;
    try {
      seen = window.localStorage.getItem(TOUR_SEEN_KEY) === "1";
    } catch {
      // Private-browsing / storage-disabled: just show the tour every visit.
      seen = false;
    }
    if (seen) return undefined;
    const timer = window.setTimeout(() => setIsTourOpen(true), 600);
    return () => window.clearTimeout(timer);
  }, []);

  const closeTour = () => {
    setIsTourOpen(false);
    try {
      window.localStorage.setItem(TOUR_SEEN_KEY, "1");
    } catch {
      // Cosmetic persistence only — safe to skip if storage is unavailable.
    }
  };

  const replayTour = () => {
    setTourResetToken((token) => token + 1);
    setIsTourOpen(true);
  };

  return (
    <UploadsProvider>
      <IncidentsProvider>
        <AppShell route={route} onNavigate={navigate} onReplayTour={replayTour}>
          {Page ? (
            <Page onNavigate={navigate} routeParam={routeParam} />
          ) : (
            <LibraryPage onNavigateToUploads={() => navigate("uploads")} />
          )}
        </AppShell>
        <OnboardingTour
          isOpen={isTourOpen}
          resetToken={tourResetToken}
          onClose={closeTour}
          navigate={navigate}
          currentRoute={route}
        />
      </IncidentsProvider>
    </UploadsProvider>
  );
}

export default App;
