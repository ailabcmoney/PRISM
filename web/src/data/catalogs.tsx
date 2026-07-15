import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { FilterAsset, StickerAsset, TextTemplate, VfxAsset } from "../types";
import { getJSON } from "../lib/api";

type Catalogs = {
  textTemplates: TextTemplate[];
  filters: FilterAsset[];
  stickers: StickerAsset[];
  vfx: VfxAsset[];
};

type CatalogsValue = Catalogs & {
  findTemplate: (id: string) => TextTemplate | undefined;
  findFilter: (id: string) => FilterAsset | undefined;
  findSticker: (id: string) => StickerAsset | undefined;
  findVfx: (id: string) => VfxAsset | undefined;
};

const EMPTY: Catalogs = { textTemplates: [], filters: [], stickers: [], vfx: [] };
const Ctx = createContext<CatalogsValue | null>(null);

export function CatalogsProvider({ children }: { children: ReactNode }) {
  const [cat, setCat] = useState<Catalogs>(EMPTY);
  useEffect(() => {
    let alive = true;
    getJSON<Catalogs>("/api/catalogs")
      .then((c) => alive && setCat(c))
      .catch(() => alive && setCat(EMPTY));
    return () => {
      alive = false;
    };
  }, []);

  const value = useMemo<CatalogsValue>(
    () => ({
      ...cat,
      findTemplate: (id) => cat.textTemplates.find((t) => t.id === id),
      findFilter: (id) => cat.filters.find((f) => f.id === id),
      findSticker: (id) => cat.stickers.find((s) => s.id === id),
      findVfx: (id) => cat.vfx.find((v) => v.id === id),
    }),
    [cat],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useCatalogs(): CatalogsValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useCatalogs 必須在 CatalogsProvider 內使用");
  return v;
}
