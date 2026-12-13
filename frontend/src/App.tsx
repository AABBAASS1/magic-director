import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./layout/Shell";
import { IdeaLayout, RunLayout } from "./layout/Layouts";
import { IdeaScreen } from "./screens/IdeaScreen";
import { NotFoundScreen } from "./screens/NotFoundScreen";
import { PlanScreen } from "./screens/PlanScreen";
import { StepPlaceholder } from "./screens/StepPlaceholder";

/**
 * Routes: "/" is the Idea step (no run yet); every later step lives under one run's id,
 * so a page reload or a shared link lands on the same run and step.
 */
export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Shell />}>
          <Route element={<IdeaLayout />}>
            <Route index element={<IdeaScreen />} />
          </Route>
          <Route path="runs/:id" element={<RunLayout />}>
            <Route index element={<Navigate to="plan" replace />} />
            <Route path="plan" element={<PlanScreen />} />
            <Route path="drafts" element={<StepPlaceholder step="drafts" />} />
            <Route path="final" element={<StepPlaceholder step="final" />} />
            <Route path="export" element={<StepPlaceholder step="export" />} />
          </Route>
          <Route path="*" element={<NotFoundScreen />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
