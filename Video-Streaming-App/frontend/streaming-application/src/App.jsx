import React from "react";
import AppShell from "./layout/AppShell";
import LibraryPage from "./pages/LibraryPage";
import UploadsPage from "./pages/UploadsPage";
import { UploadsProvider } from "./context/UploadsContext";
import { useHashRoute } from "./lib/useHashRoute";

function App() {
  const [route, navigate] = useHashRoute();

  return (
    <UploadsProvider>
      <AppShell route={route} onNavigate={navigate}>
        {route === "uploads" ? <UploadsPage /> : <LibraryPage onNavigateToUploads={() => navigate("uploads")} />}
      </AppShell>
    </UploadsProvider>
  );
}

export default App;
