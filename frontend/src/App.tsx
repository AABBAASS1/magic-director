import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./layout/Shell";
import { IdeaLayout, RunLayout } from "./layout/Layouts";
import { DraftsScreen } from "./screens/DraftsScreen";
import { FinalScreen } from "./screens/FinalScreen";
import { IdeaScreen } from "./screens/IdeaScreen";
import { NotFoundScreen } from "./screens/NotFoundScreen";
import { PlanScreen } from "./screens/PlanScreen";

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
            <Route path="drafts" element={<DraftsScreen />} />
            <Route path="final" element={<FinalScreen />} />
            {/* Export was its own step once; old links still land on the video. */}
            <Route path="export" element={<Navigate to="../final" replace />} />
          </Route>
          <Route path="*" element={<NotFoundScreen />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
