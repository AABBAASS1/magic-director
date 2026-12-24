# Demo polish (Dec 24)

Feedback from a viewer of the demo: the idea is good, the UI and the video need a bit more,
and the demo should reach the shot-by-shot part faster.

Scope (refinement inside the existing v1 spec, no new behavior on the money path):

1. **Fake clips animate the anchor frame.** In demo mode a video job with an anchor image
   renders a slow push, pull, drift or tilt over that frame instead of an ffmpeg test
   pattern, so every shot shows the same subject. No anchor (legacy runs, tests): the old
   pattern. Tests: the clip's first frame matches the anchor's colours; a missing anchor
   still renders.
2. **Storyboard strip on Drafts.** All shots in story order as small 9:16 tiles, each
   playing its clip, with its state in words (On brief, Needs a fix, Rendering, Approved).
   The tile that needs a fix gets a ring; each tile jumps to its card. Thumbnails hold
   still under prefers-reduced-motion. Tests: order, state words, link targets, muted loop.
3. **Shorter demo video** that reaches Drafts by about 10 seconds.

Out of scope: real Magic Hour provider, a nicer placeholder anchor image.
