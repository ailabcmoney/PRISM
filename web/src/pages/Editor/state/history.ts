const LIMIT = 50;

export type History<T> = { past: T[]; present: T; future: T[] };

export const createHistory = <T,>(initial: T): History<T> => ({ past: [], present: initial, future: [] });

/** Push a new present; drops the oldest entry past LIMIT and clears the redo stack. */
export function pushHistory<T>(h: History<T>, next: T): History<T> {
  const past = [...h.past, h.present].slice(-LIMIT);
  return { past, present: next, future: [] };
}

export function undo<T>(h: History<T>): History<T> {
  if (!h.past.length) return h;
  const previous = h.past[h.past.length - 1];
  return { past: h.past.slice(0, -1), present: previous, future: [h.present, ...h.future] };
}

export function redo<T>(h: History<T>): History<T> {
  if (!h.future.length) return h;
  const [next, ...rest] = h.future;
  return { past: [...h.past, h.present], present: next, future: rest };
}

export const canUndo = <T,>(h: History<T>) => h.past.length > 0;
export const canRedo = <T,>(h: History<T>) => h.future.length > 0;
