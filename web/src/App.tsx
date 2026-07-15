import { BrowserRouter, Routes, Route } from "react-router-dom";
import { CatalogsProvider } from "./data/catalogs";
import { BrowsePage } from "./pages/Browse/BrowsePage";
import { EditorPage } from "./pages/Editor/EditorPage";
import { ExportPage } from "./pages/Export/ExportPage";

export function App() {
  return (
    <BrowserRouter>
      <CatalogsProvider>
        <Routes>
          <Route path="/" element={<BrowsePage />} />
          <Route path="/editor/:sessionId/:clipId" element={<EditorPage />} />
          <Route path="/export/:sessionId/:clipId" element={<ExportPage />} />
        </Routes>
      </CatalogsProvider>
    </BrowserRouter>
  );
}
