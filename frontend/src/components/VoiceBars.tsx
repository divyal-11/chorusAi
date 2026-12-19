import { useEffect, useRef } from "react";

interface VoiceBarsProps {
  level: number;
  active: boolean;
  mode: "idle" | "listening" | "speaking";
  color?: string;
  compact?: boolean;
}

const BAR_PROFILES = [
  { weight: 0.58, freq: 7.2, phase: 0.0 },
  { weight: 0.92, freq: 9.6, phase: 1.4 },
  { weight: 1.0, freq: 8.1, phase: 2.7 },
  { weight: 0.86, freq: 10.4, phase: 4.0 },
  { weight: 0.52, freq: 6.8, phase: 5.1 },
];

export function VoiceBars({
  level,
  active,
  mode,
  color,
  compact = false,
}: VoiceBarsProps) {
  const barRefs = useRef<(HTMLSpanElement | null)[]>([]);
  const levelRef = useRef(level);
  const activeRef = useRef(active);
  const modeRef = useRef(mode);

  levelRef.current = level;
  activeRef.current = active;
  modeRef.current = mode;

  useEffect(() => {
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    let rafId = 0;
    const smoothed = BAR_PROFILES.map(() => 0.18);
    const start = performance.now();

    const tick = (now: number) => {
      const t = (now - start) / 1000;
      const raw = Math.min(Math.max(levelRef.current, 0), 1);
      // Slight perceptual boost so quiet speech still moves organically
      const energy = Math.pow(raw, 0.72);
      const isLive = activeRef.current;
      const currentMode = modeRef.current;

      BAR_PROFILES.forEach((profile, i) => {
        let target: number;
        if (prefersReduced) {
          target = isLive ? 0.25 + energy * profile.weight * 0.65 : 0.2;
        } else if (isLive) {
          const flutter =
            0.74 +
            0.26 * Math.sin(t * profile.freq + profile.phase) *
              Math.cos(t * (profile.freq * 0.43) + i);
          const floor = currentMode === "speaking" ? 0.22 : 0.18;
          target = Math.max(
            floor,
            Math.min(1, floor + energy * profile.weight * 1.15 * flutter)
          );
        } else if (currentMode === "listening") {
          // Very soft natural standby breath so the mic feels alive, not robotic
          target = 0.18 + 0.08 * (0.5 + 0.5 * Math.sin(t * 2.1 + profile.phase));
        } else {
          target = 0.16;
        }

        // Fast attack, gentle natural decay like a real analog VU meter
        const coeff = target > smoothed[i] ? 0.42 : 0.16;
        smoothed[i] += (target - smoothed[i]) * coeff;

        const el = barRefs.current[i];
        if (el) {
          el.style.transform = `scaleY(${smoothed[i].toFixed(3)})`;
          el.style.opacity = isLive
            ? `${Math.min(1, 0.72 + smoothed[i] * 0.35).toFixed(2)}`
            : currentMode === "listening"
              ? "0.62"
              : "0.35";
        }
      });

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, []);

  return (
    <span
      className={compact ? "rv-bars rv-bars--compact" : "rv-bars"}
      style={
        color ? ({ "--bar-color": color } as React.CSSProperties) : undefined
      }
      aria-hidden="true"
    >
      {BAR_PROFILES.map((_, idx) => (
        <span
          key={idx}
          ref={(el) => {
            barRefs.current[idx] = el;
          }}
        />
      ))}
    </span>
  );
}
