import { BrowserRouter, Routes, Route } from "react-router-dom";
import { CatalogsProvider } from "./data/catalogs";
import { RequireAuth } from "./auth/RequireAuth";
import { LoginPage } from "./pages/Login/LoginPage";
import { BrowsePage } from "./pages/Browse/BrowsePage";
import { EditorPage } from "./pages/Editor/EditorPage";
import { SimpleEditorPage } from "./pages/SimpleEditor/SimpleEditorPage";
import { ExportPage } from "./pages/Export/ExportPage";

export function App() {
  return (
    <BrowserRouter>
      <CatalogsProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<RequireAuth><BrowsePage /></RequireAuth>} />
          <Route path="/editor/:sessionId/:clipId" element={<RequireAuth><EditorPage /></RequireAuth>} />
          <Route path="/simple-editor/:sessionId/:clipId" element={<RequireAuth><SimpleEditorPage /></RequireAuth>} />
          <Route path="/export/:sessionId/:clipId" element={<RequireAuth><ExportPage /></RequireAuth>} />
        </Routes>
      </CatalogsProvider>
    </BrowserRouter>
  );
}
