import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { isAuthed } from "./auth";

/** Redirects to /login when the fake-auth flag is absent. */
export function RequireAuth({ children }: { children: ReactNode }) {
  return isAuthed() ? <>{children}</> : <Navigate to="/login" replace />;
}
