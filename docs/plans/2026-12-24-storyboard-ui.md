# The storyboard is the interface (Dec 24)

Feedback from someone at Magic Hour: the idea is good, but the UI looks one-shot, and the
amount of extra text is the giveaway. Presentation only: no backend, money or API change.

What made it look generated, from looking at every screen:

1. **Said twice.** Drafts showed each shot in a strip and again in a card. Final and Export
   were both a download page with a receipt. Each budget figure appeared in several places.
2. **Helper copy** under almost every control ("Every clip starts from this frame.").
3. **Default styling.** A purple gradient sky on every screen, frosted pills around
   everything, a glossy orb for a logo, a centred headline over a chat box.

What changes:

- **One storyboard, three states.** The same row of 9:16 frames runs through the app: the
  shot's description on Plan, its clip on Drafts, its progress on Final. The strip goes,
  because the shots are now the page.
- **Four steps, not five.** Export folds into Final's receipt; `/export` redirects there.
- **Text earns its place.** Labels for controls and facts only. Disabled buttons that only
  wait are not drawn. Words a screen reader needs stay, hidden from the page.
- **Flat, near-black, one violet.** The moving dusk stays on the front door only, as a
  horizon. Run screens are plain so the clips are the only colour.

Guard: `src/test/wordBudget.test.tsx` fails if a main screen's visible word count creeps up.

Unchanged: the brief, the check, prices on every button that spends, the over-budget
consent, the pause form, and every formula (behind Details, Receipt and Show the math).
