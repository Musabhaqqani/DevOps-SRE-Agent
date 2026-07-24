import React from "react";
import AppShell from "./layout/AppShell";
import LibraryPage from "./pages/LibraryPage";
import UploadsPage from "./pages/UploadsPage";
import IncidentsPage from "./pages/IncidentsPage";
import PullRequestsPage from "./pages/PullRequestsPage";
import PipelinePage from "./pages/PipelinePage";
import { UploadsProvider } from "./context/UploadsContext";
import { IncidentsProvider } from "./context/IncidentsContext";
import { useHashRoute } from "./lib/useHashRoute";

const PAGES = {
  uploads: UploadsPage,
  incidents: IncidentsPage,
  "pull-requests": PullRequestsPage,
  pipeline: PipelinePage,
};

function App() {
  const [route, navigate, routeParam] = useHashRoute();
  const Page = PAGES[route];

  return (
    <UploadsProvider>
      <IncidentsProvider>
        <AppShell route={route} onNavigate={navigate}>
          {Page ? (
            <Page onNavigate={navigate} routeParam={routeParam} />
          ) : (
            <LibraryPage onNavigateToUploads={() => navigate("uploads")} />
          )}
        </AppShell>
      </IncidentsProvider>
    </UploadsProvider>
  );
}

export default App;
