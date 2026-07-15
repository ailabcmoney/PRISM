export * from "./api";

/** Client-only: which timeline item is selected. Not part of any API contract. */
export type Selection = { trackId: string; itemId: string } | { trackId: "video"; itemId: string };
