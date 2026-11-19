import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./index.css";
import { AppProvider } from "./app/AppContext";
import Layout from "./components/layout/Layout";
import Overview from "./pages/Overview";
import Projects from "./pages/Projects";
import ProjectDetail from "./pages/ProjectDetail";
import Lookahead from "./pages/Lookahead";
import ActivityDetail from "./pages/ActivityDetail";
import Findings from "./pages/Findings";
import FindingDetail from "./pages/FindingDetail";
import DataSources from "./pages/DataSources";
import ImportDetail from "./pages/ImportDetail";
import DataQuality from "./pages/DataQuality";
import Actions from "./pages/Actions";
import Rules from "./pages/Rules";
import Evaluations from "./pages/Evaluations";
import Audit from "./pages/Audit";
import RoiCalculator from "./pages/RoiCalculator";
import Documentation from "./pages/Documentation";
import NotFound from "./pages/NotFound";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 15_000 } },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppProvider>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<Overview />} />
              <Route path="projects" element={<Projects />} />
              <Route path="projects/:id" element={<ProjectDetail />} />
              <Route path="lookahead" element={<Lookahead />} />
              <Route path="activities/:id" element={<ActivityDetail />} />
              <Route path="findings" element={<Findings />} />
              <Route path="findings/:id" element={<FindingDetail />} />
              <Route path="data-sources" element={<DataSources />} />
              <Route path="data-sources/imports/:id" element={<ImportDetail />} />
              <Route path="data-quality" element={<DataQuality />} />
              <Route path="actions" element={<Actions />} />
              <Route path="rules" element={<Rules />} />
              <Route path="evaluations" element={<Evaluations />} />
              <Route path="audit" element={<Audit />} />
              <Route path="roi" element={<RoiCalculator />} />
              <Route path="documentation" element={<Documentation />} />
              <Route path="documentation/:slug" element={<Documentation />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </AppProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
