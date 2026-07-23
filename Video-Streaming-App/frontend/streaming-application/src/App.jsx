import React from "react";
import AppShell from "./layout/AppShell";
import LibraryPage from "./pages/LibraryPage";
import UploadsPage from "./pages/UploadsPage";
import IncidentsPage from "./pages/IncidentsPage";
import { UploadsProvider } from "./context/UploadsContext";
import { IncidentsProvider } from "./context/IncidentsContext";
import { useHashRoute } from "./lib/useHashRoute";

function App() {
  const [route, navigate] = useHashRoute();

  return (
    <UploadsProvider>
      <IncidentsProvider>
        <AppShell route={route} onNavigate={navigate}>
          {route === "uploads" ? (
            <UploadsPage />
          ) : route === "incidents" ? (
            <IncidentsPage />
          ) : (
            <LibraryPage onNavigateToUploads={() => navigate("uploads")} />
          )}
        </AppShell>
      </IncidentsProvider>
    </UploadsProvider>
  );
}

export default App;
