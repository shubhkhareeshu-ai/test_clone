import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./app/Layout";
import { LoginPage } from "./features/auth/LoginPage";
import { AnalyticsPage } from "./features/analytics/AnalyticsPage";
import { ChannelsPage } from "./features/channels/ChannelsPage";
import { ConceptStudioPage } from "./features/creative/ConceptStudioPage";
import { IntelligencePage } from "./features/intelligence/IntelligencePage";
import { LearningPage } from "./features/learning/LearningPage";
import { ProductionInspectorPage } from "./features/production/ProductionInspectorPage";
import { ProvidersPage } from "./features/providers/ProvidersPage";
import { PublishingPage } from "./features/publishing/PublishingPage";
import { WorkflowsPage } from "./features/workflows/WorkflowsPage";
import { useAuthStore } from "./stores/authStore";

export function App() {
  const accessToken = useAuthStore((s) => s.accessToken);

  if (!accessToken) {
    return <LoginPage />;
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<ChannelsPage />} />
          <Route path="/studio" element={<ConceptStudioPage />} />
          <Route path="/production" element={<ProductionInspectorPage />} />
          <Route path="/publishing" element={<PublishingPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/learning" element={<LearningPage />} />
          <Route path="/intelligence" element={<IntelligencePage />} />
          <Route path="/workflows" element={<WorkflowsPage />} />
          <Route path="/providers" element={<ProvidersPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
