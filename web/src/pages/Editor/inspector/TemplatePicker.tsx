import { useState } from "react";
import { TEMPLATE_COLOR_TAGS } from "../../../data/uiConstants";
import { useCatalogs } from "../../../data/catalogs";
import { SearchInput } from "../../../components/SearchInput";
import { AssetThumb } from "../../../components/AssetThumb";
import styles from "./InspectorPanel.module.css";

type Props = {
  templateId: string | null;
  onChange: (templateId: string | null) => void;
};

/**
 * Fancy-word template search + color-tag filter + grid picker. Shared by 樣式's pre-add flow
 * (picking a template before the text item exists, held in local state) and its edit flow
 * (patching the selected item's style directly) — see StyleTab.tsx.
 */
export function TemplatePicker({ templateId, onChange }: Props) {
  const [search, setSearch] = useState("");
  const [colorTag, setColorTag] = useState(TEMPLATE_COLOR_TAGS[0]);

  const { textTemplates } = useCatalogs();
  const templates = textTemplates.filter(
    (t) => (colorTag === "全部" || t.colorTag === colorTag) && (!search || t.name.includes(search)),
  );

  return (
    <div className={styles.section}>
      <div className={styles.sectionTitle}>花字模板</div>
      <SearchInput value={search} onChange={setSearch} placeholder="搜尋模板" />
      <div className={styles.chips}>
        {TEMPLATE_COLOR_TAGS.map((tag) => (
          <button
            key={tag}
            type="button"
            className={`${styles.chip} ${colorTag === tag ? styles.on : ""}`}
            onClick={() => setColorTag(tag)}
          >
            {tag}
          </button>
        ))}
      </div>
      <div className={styles.grid}>
        <button type="button" className={styles.gridItem} onClick={() => onChange(null)}>
          <AssetThumb label="無模板" selected={templateId === null} />
        </button>
        {templates.map((t) => (
          <button key={t.id} type="button" className={styles.gridItem} onClick={() => onChange(t.id)}>
            <AssetThumb label={t.name} thumbnailUrl={t.thumbnailUrl} selected={templateId === t.id} />
          </button>
        ))}
      </div>
      {templates.length === 0 && <div className={styles.empty}>沒有符合的模板</div>}
    </div>
  );
}
