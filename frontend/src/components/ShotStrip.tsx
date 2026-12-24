import type { ShotOut } from "../api/types";
import "./ShotStrip.css";

type Tone = "ok" | "fix" | "busy" | "done" | "quiet";

/** One word or two for where a shot stands, and the tone it is drawn in. */
function shotState(shot: ShotOut): { text: string; tone: Tone } {
  switch (shot.status) {
    case "APPROVED":
    case "FINAL_READY":
      return { text: "Approved", tone: "done" };
    case "DRAFT_READY":
      if (shot.check?.flagged) return { text: "Needs a fix", tone: "fix" };
      if (shot.check) return { text: "On brief", tone: "ok" };
      return { text: "Ready", tone: "quiet" };
    case "FAILED":
      return { text: "Failed", tone: "fix" };
    case "PENDING":
      return { text: "Waiting", tone: "quiet" };
    default:
      return { text: "Rendering", tone: "busy" };
  }
}

/**
 * The storyboard: every shot in story order, its clip playing, its state in words.
 * Each tile jumps to that shot's card, so the one that needs you is one click away.
 */
export function ShotStrip({ shots }: { shots: ShotOut[] }) {
  // Moving thumbnails are decoration: hold them still for people who ask for less motion.
  const stillFrames = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  const ordered = [...shots].sort((a, b) => a.index - b.index);
  return (
    <ol className="strip" aria-label="Shots at a glance">
      {ordered.map((shot) => {
        const number = shot.index + 1;
        const state = shotState(shot);
        return (
          <li key={shot.id} className={`strip__item strip__item--${state.tone}`}>
            <a className="strip__link" href={`#shot-${shot.index}`}>
              <span className="strip__frame">
                {shot.draft_url && (
                  <video
                    className="strip__video"
                    src={shot.draft_url}
                    aria-label={`Shot ${number} clip`}
                    muted
                    loop
                    autoPlay={!stillFrames}
                    playsInline
                    preload="metadata"
                  />
                )}
              </span>
              <span className="strip__title">Shot {number}</span>
              <span className="strip__state">{state.text}</span>
            </a>
          </li>
        );
      })}
    </ol>
  );
}
