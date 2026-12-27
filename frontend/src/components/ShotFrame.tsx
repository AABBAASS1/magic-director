import { type ReactNode, useRef, useState } from "react";
import "./ShotFrame.css";

export interface ShotFrameProps {
  /** The clip to play; without one the frame shows `children`. */
  src: string | null;
  /** The picture the clip will start from, shown until there is a clip. */
  poster?: string | null;
  /** What the clip is, for screen readers: "Shot 2 draft". */
  label: string;
  /** A light sweeps the frame while this shot renders. */
  rendering?: boolean;
  /** Held back, e.g. a draft whose full-quality render has not landed yet. */
  dimmed?: boolean;
  /** Pressing the frame picks its shot instead of pausing the clip. */
  pick?: { label: string; picked: boolean; disabled?: boolean; onPick: () => void };
  children?: ReactNode;
}

/**
 * One 9:16 frame on the canvas: a looping clip, or words while there is none.
 * Clips play silently on their own; pressing the frame pauses or plays it, or picks the shot
 * where there is something to do with one. People who ask
 * for less motion get a still frame until they press play.
 */
export function ShotFrame({ src, poster, label, rendering, dimmed, pick, children }: ShotFrameProps) {
  const video = useRef<HTMLVideoElement>(null);
  const [still] = useState(
    () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false,
  );
  // Remembered per clip: a new one in the same frame (after a redo) starts as the first one did.
  const [pressed, setPressed] = useState<{ src: string | null; playing: boolean } | null>(null);
  const playing = pressed?.src === src ? pressed.playing : !still;

  function toggle() {
    const clip = video.current;
    if (!clip) return;
    if (playing) clip.pause();
    else void clip.play();
    setPressed({ src, playing: !playing });
  }

  const className = [
    "frame",
    !src && !poster && "frame--empty",
    rendering && "frame--rendering",
    dimmed && "frame--dimmed",
    pick?.picked && "frame--picked",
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
          {pick ? (
            <button
              type="button"
              className="frame__toggle"
              aria-label={pick.label}
              aria-pressed={pick.picked}
              disabled={pick.disabled}
              onClick={pick.onPick}
            />
          ) : (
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
          )}
        </>
      ) : poster ? (
        <img className="frame__video" src={poster} alt={`${label}, first frame`} />
      ) : (
        <div className="frame__words">{children}</div>
      )}
    </div>
  );
}
