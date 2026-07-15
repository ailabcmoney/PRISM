// Fake auth for the redesign: any login succeeds, gated only by a sessionStorage flag.
// TODO(api): replace with a real session/token check once auth lands.
const KEY = "prism-auth";

export const isAuthed = () => sessionStorage.getItem(KEY) === "1";
export const login = () => sessionStorage.setItem(KEY, "1");
export const logout = () => sessionStorage.removeItem(KEY);
