import { type ReactNode, useEffect, useRef, useState } from "react";
import "./ShotFrame.css";

export interface ShotFrameProps {
  /** The clip to play; without one the frame shows `children`. */
  src: string | null;
  /** What the clip is, for screen readers: "Shot 2 draft". */
  label: string;
  /** A light sweeps the frame while this shot renders. */
  rendering?: boolean;
  /** The shot the check flagged: its frame is outlined. */
  flagged?: boolean;
  /** Held back, e.g. a draft whose full-quality render has not landed yet. */
  dimmed?: boolean;
  children?: ReactNode;
}

/**
 * One 9:16 frame of the storyboard: words on Plan, a looping clip on Drafts and Final.
 * Clips play silently on their own; pressing the frame pauses or plays it. People who ask
 * for less motion get a still frame until they press play.
 */
export function ShotFrame({ src, label, rendering, flagged, dimmed, children }: ShotFrameProps) {
  const video = useRef<HTMLVideoElement>(null);
  const [still] = useState(
    () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false,
  );
  const [playing, setPlaying] = useState(!still);

  // A new clip in the same frame (after a redo) starts the way the first one did.
  useEffect(() => setPlaying(!still), [src, still]);

  function toggle() {
    const clip = video.current;
    if (!clip) return;
    if (playing) clip.pause();
    else void clip.play();
    setPlaying(!playing);
  }

  const className = [
    "frame",
    !src && "frame--empty",
    rendering && "frame--rendering",
    flagged && "frame--flagged",
    dimmed && "frame--dimmed",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={className}>
      {src ? (
        <>
          <video
            ref={video}
            className="frame__video"
            src={src}
            aria-label={label}
            autoPlay={!still}
            loop
            muted
            playsInline
            preload="metadata"
          />
          <button
            type="button"
            className={`frame__toggle${playing ? "" : " frame__toggle--paused"}`}
            aria-label={`${playing ? "Pause" : "Play"} ${label}`}
            onClick={toggle}
          >
            <svg viewBox="0 0 16 16" aria-hidden="true">
              <path d={playing ? "M4 3h3v10H4zM9 3h3v10H9z" : "M4 2.5v11l9-5.5z"} />
            </svg>
          </button>
        </>
      ) : (
        <div className="frame__words">{children}</div>
      )}
    </div>
  );
}
