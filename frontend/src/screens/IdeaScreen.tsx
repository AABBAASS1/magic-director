import { type FormEvent, type KeyboardEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, createRun } from "../api/client";
import type { RunOut } from "../api/types";
import "./IdeaScreen.css";

/** The backend refuses longer ideas (422); the field stops there so it never gets one. */
const MAX_IDEA_CHARS = 4000;

/** An idea the planner routed elsewhere: the user's words and the Short it suggests. */
interface ComingSoon {
  idea: string;
  suggestion: string;
}

/**
 * Step 1: one idea in, one planned run out. Planning costs no credits, so this screen
 * has no money on it; the Plan screen is where spending is priced and approved.
 *
 * An idea outside v1 (a documentary, a podcast) comes back COMING_SOON with a Short the
 * planner suggests instead; one click plans that suggestion.
 */
export function IdeaScreen() {
  const navigate = useNavigate();
  const [idea, setIdea] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [comingSoon, setComingSoon] = useState<ComingSoon | null>(null);

  const canSubmit = idea.trim().length > 0 && !busy;

  async function plan(text: string) {
    setBusy(true);
    setError(null);
    try {
      const run: RunOut = await createRun(text);
      if (run.status === "COMING_SOON") {
        setComingSoon({ idea: run.idea, suggestion: run.coming_soon_suggestion ?? "" });
        setBusy(false);
        return;
      }
      navigate(`/runs/${run.id}/plan`);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Could not reach the server. Check that the backend is running, then try again.",
      );
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (canSubmit) void plan(idea);
  }

  // Enter adds a line; Ctrl+Enter or Cmd+Enter plans, as in most chat and comment boxes.
  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) onSubmit(event);
  }

  return (
    <div className="screen idea">
      <form className="idea__form" onSubmit={onSubmit} noValidate>
        <h1 className="screen__title">
          <label htmlFor="idea-text">What do you want to make?</label>
        </h1>
        <p className="screen__lead" id="idea-hint">
          Describe the Short in a sentence or two. Imagine Engine plans the shots and prices each
          one. Nothing is spent until you approve the plan.
        </p>
        <textarea
          id="idea-text"
          className="textarea idea__text"
          rows={5}
          maxLength={MAX_IDEA_CHARS}
          value={idea}
          onChange={(event) => setIdea(event.target.value)}
          onKeyDown={onKeyDown}
          aria-describedby="idea-hint idea-count"
          placeholder="A 15-second ad for a cold-brew can, filmed like a handheld UGC clip"
        />
        <div className="idea__actions">
          <button
            type="submit"
            className="button button--primary"
            disabled={!canSubmit}
            aria-busy={busy}
          >
            {busy ? "Planning…" : "Plan it"}
          </button>
          <span className="field__hint idea__count" id="idea-count">
            <span className="num">{idea.length.toLocaleString("en-US")}</span> of 4,000 characters
          </span>
        </div>
      </form>

      {error && (
        <p className="screen__error" role="alert">
          The idea was not planned: {error}
        </p>
      )}

      {comingSoon && (
        <section
          className="idea__coming-soon"
          aria-labelledby="coming-soon-title"
          aria-live="polite"
        >
          <h2 id="coming-soon-title" className="idea__coming-soon-title">
            That format is coming soon
          </h2>
          <p>
            Imagine Engine makes Shorts for now, and &ldquo;{comingSoon.idea}&rdquo; needs a longer
            format. Here is a Short it can make today:
          </p>
          <p className="idea__suggestion">{comingSoon.suggestion}</p>
          <div>
            <button
              type="button"
              className="button button--primary"
              disabled={busy || !comingSoon.suggestion}
              aria-busy={busy}
              onClick={() => void plan(comingSoon.suggestion)}
            >
              Make this Short instead
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
