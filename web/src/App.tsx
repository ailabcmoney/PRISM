import { BrowserRouter, Routes, Route } from "react-router-dom";
import { BrowsePage } from "./pages/Browse/BrowsePage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<BrowsePage />} />
        <Route
          path="/editor/:sessionId/:clipId"
          element={<div style={{ padding: 24 }}>剪輯台</div>}
        />
      </Routes>
    </BrowserRouter>
  );
}
