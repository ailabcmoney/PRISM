import styles from "./SearchInput.module.css";

type Props = {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
};

/** Text input with a leading search glyph and a trailing clear button (shown once there's a value). */
export function SearchInput({ value, onChange, placeholder }: Props) {
  return (
    <div className={styles.root}>
      <svg className={styles.searchIcon} width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden>
        <circle cx="11" cy="11" r="7" stroke="currentColor" strokeWidth="2" />
        <path d="M21 21l-4.3-4.3" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      </svg>
      <input
        className={styles.input}
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
      {value && (
        <button
          type="button"
          className={styles.clear}
          aria-label="清除搜尋"
          onClick={() => onChange("")}
        >
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" aria-hidden>
            <path
              d="M4 4l16 16M20 4L4 20"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
            />
          </svg>
        </button>
      )}
    </div>
  );
}
