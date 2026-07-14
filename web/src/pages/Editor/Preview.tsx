import type { CSSProperties } from "react";
import type { Clip, TextItem, TextStyle } from "../../types";
import { findFilter, findFx, findSticker } from "../../mock";
import { segAt } from "./state/derive";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./Preview.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  playing: boolean;
  onTogglePlay: () => void;
};

/** Preview scale factor for the fx-text offset sliders, same as the handoff. */
const FX_SCALE = 0.16;

const overlaps = (i: { start: number; end: number }, t: number) => t >= i.start && t < i.end;

function textStyleToCss(style: TextStyle): CSSProperties {
  return {
    fontFamily: style.fontFamily,
    fontSize: style.fontSize,
    color: style.color,
    WebkitTextStroke: style.strokeWidth ? `${style.strokeWidth}px ${style.strokeColor}` : undefined,
    textShadow: style.shadow ? "0 2px 6px rgba(0,0,0,.6)" : undefined,
    textAlign: style.align,
    transform: `translate(${style.dx * FX_SCALE}px, ${style.dy * FX_SCALE}px) scale(${style.scale / 100})`,
  };
}

export function Preview({ clip, total, playhead, playing, onTogglePlay }: Props) {
  const seg = segAt(clip, playhead) ?? clip.segments[0];
  const filter = findFilter(seg.filter);

  const activeText = clip.textTracks.flatMap((t) =>
    t.items.filter((i) => overlaps(i, playhead)).map((i) => ({ item: i, kind: t.kind })),
  );
  const subtitles = activeText.filter((x) => x.kind === "subtitle").map((x) => x.item);
  const fancies = activeText.filter((x) => x.kind === "fancy").map((x) => x.item);
  const stickers = clip.stickers.filter((s) => overlaps(s, playhead));
  const vfxItems = clip.vfx.filter((v) => overlaps(v, playhead));

  const renderFancy = (item: TextItem) => (
    <div key={item.id} className={styles.fancy} style={textStyleToCss(item.style)}>
      {item.text}
    </div>
  );

  return (
    <>
      <div className={styles.frame}>
        <VideoPlaceholder
          ratio="fill"
          showPlay={false}
          className={styles.surface}
          filter={filter?.cssFilter}
          tint={filter?.tint}
        />

        <div className={styles.overlays}>
          <div className={styles.vignette} />

          <div className={styles.badge}>
            <span className={styles.dot} />
            LIVE 回放
          </div>
          <div className={styles.filterName}>{filter?.name ?? "無濾鏡"}</div>

          {stickers.map((s) => (
            <div
              key={s.id}
              className={styles.sticker}
              style={{ left: `${s.x}%`, top: `${s.y}%`, transform: `translate(-50%,-50%) scale(${s.scale / 100})` }}
            >
              {findSticker(s.assetId)?.name ?? s.assetId}
            </div>
          ))}

          <div className={styles.fancyWrap}>{fancies.map(renderFancy)}</div>

          {vfxItems.map((v) => (
            <div key={v.id} className={styles.vfx}>
              <span className={styles.vfxText}>{v.text}</span>
              <span className={styles.vfxName}>{findFx(v.effectId)?.name ?? v.effectId}</span>
            </div>
          ))}

          <div className={styles.subtitleWrap}>
            {subtitles.map((s) => (
              <div key={s.id} className={styles.subtitle} style={textStyleToCss(s.style)}>
                {s.text}
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className={styles.transport}>
        <button type="button" className={styles.play} onClick={onTogglePlay}>
          {playing ? "⏸" : "▶"}
        </button>
        <div className={styles.time}>
          <span className={styles.cur}>{fmtClock(playhead)}</span>{" "}
          <span className={styles.tot}>/ {fmtClock(total)}</span>
        </div>
        <div className={styles.scrub}>
          <div
            className={styles.scrubFill}
            style={{ width: `${total ? Math.min(100, (playhead / total) * 100) : 0}%` }}
          />
        </div>
      </div>
    </>
  );
}
