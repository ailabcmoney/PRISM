import { BrowserRouter, Routes, Route } from "react-router-dom";
import { BrowsePage } from "./pages/Browse/BrowsePage";
import { EditorPage } from "./pages/Editor/EditorPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<BrowsePage />} />
        <Route path="/editor/:sessionId/:clipId" element={<EditorPage />} />
      </Routes>
    </BrowserRouter>
  );
}
