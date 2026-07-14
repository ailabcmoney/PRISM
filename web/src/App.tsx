import { BrowserRouter, Routes, Route } from "react-router-dom";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<div style={{ padding: 24 }}>入口頁</div>} />
        <Route
          path="/editor/:sessionId/:clipId"
          element={<div style={{ padding: 24 }}>剪輯台</div>}
        />
      </Routes>
    </BrowserRouter>
  );
}
