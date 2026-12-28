/** One measured value over time. Each has its own small chart, because their units have nothing in common. */
import { useRef, useState, type PointerEvent } from "react";
import { useLocale } from "../../i18n";
import { formatDateTime } from "../../lib/format";

export interface Point {
  at: number;
  value: number;
}

const WIDTH = 300;
const HEIGHT = 64;
const DAY_MS = 86_400_000;
/** Where nothing was measured for this long the line has a gap: values that come every three hours have none. */
const GAP_MS = 7 * 3_600_000;

/** The end of the axis: 1, 2 or 5 with zeros. */
export function niceMax(value: number): number {
  if (value <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(value));
  return [1, 2, 5, 10].map((step) => step * power).find((step) => step >= value)!;
}

export function lines(points: Point[], x: (at: number) => number, y: (value: number) => number): string {
  return points
    .map((point, index) => {
      const before = points[index - 1];
      const starts = before === undefined || point.at - before.at > GAP_MS;
      // A single point would have no length and stay invisible without the round end.
      return `${starts ? "M" : "L"}${x(point.at).toFixed(1)} ${y(point.value).toFixed(1)}${starts ? "h0" : ""}`;
    })
    .join("");
}

interface SpeedChartProps {
  title: string;
  unit: string;
  days: number;
  now: number | null;
  points: Point[];
}

export function SpeedChart({ title, unit, days, now, points }: SpeedChartProps) {
  const locale = useLocale((state) => state.locale);
  const area = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState<number | null>(null);
  const end = Date.now();
  const start = end - days * DAY_MS;
  const max = niceMax(Math.max(...points.map((point) => point.value)));
  const x = (at: number) => ((at - start) / (end - start)) * WIDTH;
  const y = (value: number) => HEIGHT - (value / max) * HEIGHT;
  const text = (value: number) =>
    `${value.toLocaleString(locale, value < 1 ? { maximumSignificantDigits: 1 } : { maximumFractionDigits: value < 10 ? 1 : 0 })} ${unit}`;
  const point = active === null ? undefined : points[active];
  // Without a choice the last value is the one that counts.
  const read = point ?? points.at(-1);

  function follow(event: PointerEvent) {
    const box = area.current?.getBoundingClientRect();
    if (!box || box.width === 0) return;
    const at = start + ((event.clientX - box.left) / box.width) * (end - start);
    setActive(points.reduce((best, p, i) => (Math.abs(p.at - at) < Math.abs(points[best]!.at - at) ? i : best), 0));
  }

  function step(by: number) {
    setActive((current) => Math.min(points.length - 1, Math.max(0, (current ?? points.length - 1) + by)));
  }

  return (
    <figure className="min-w-0">
      <figcaption className="flex items-baseline justify-between gap-2 text-xs">
        <span className="text-text-muted">{title}</span>
        <span className="font-medium tabular-nums">{now === null ? "–" : text(now)}</span>
      </figcaption>
      <div
        ref={area}
        className="relative mt-1 h-16 touch-pan-y"
        role="slider"
        tabIndex={0}
        aria-label={title}
        aria-valuemin={0}
        aria-valuemax={Math.max(0, points.length - 1)}
        aria-valuenow={active ?? points.length - 1}
        aria-valuetext={read && `${text(read.value)}, ${formatDateTime(new Date(read.at).toISOString(), locale)}`}
        onPointerMove={follow}
        onPointerDown={follow}
        onPointerLeave={(event) => {
          // A finger always leaves. What it touched stays until something else is touched.
          if (event.pointerType === "mouse") setActive(null);
        }}
        onBlur={() => setActive(null)}
        onKeyDown={(event) => {
          const by = { ArrowLeft: -1, ArrowRight: 1, Home: -points.length, End: points.length }[event.key];
          if (by === undefined) return;
          event.preventDefault();
          step(by);
        }}
      >
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" className="size-full overflow-visible" aria-hidden="true">
          {[0, HEIGHT].map((line) => (
            <line key={line} x1={0} x2={WIDTH} y1={line} y2={line} className="stroke-surface-hover" vectorEffect="non-scaling-stroke" />
          ))}
          <path
            d={lines(points, x, y)}
            fill="none"
            className="stroke-accent"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
          />
          {point && (
            <line x1={x(point.at)} x2={x(point.at)} y1={0} y2={HEIGHT} className="stroke-text-muted" vectorEffect="non-scaling-stroke" />
          )}
        </svg>
        {point && (
          <span
            aria-hidden="true"
            className="absolute size-2 -translate-1/2 rounded-full bg-accent ring-2 ring-surface-raised"
            style={{ left: `${(x(point.at) / WIDTH) * 100}%`, top: `${(y(point.value) / HEIGHT) * 100}%` }}
          />
        )}
      </div>
      <div className="mt-1 flex justify-between gap-2 text-xs text-text-muted tabular-nums">
        {point ? (
          <>
            <span className="font-medium text-text">{text(point.value)}</span>
            <span>{formatDateTime(new Date(point.at).toISOString(), locale)}</span>
          </>
        ) : (
          <span>{`0 – ${text(max)}`}</span>
        )}
      </div>
    </figure>
  );
}
