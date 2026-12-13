/** The five steps of a run, in order. The slug is the URL segment under /runs/:id/. */
export const STEPS = [
  { slug: "idea", label: "Idea" },
  { slug: "plan", label: "Plan" },
  { slug: "drafts", label: "Drafts" },
  { slug: "final", label: "Final" },
  { slug: "export", label: "Export" },
] as const;

export type StepSlug = (typeof STEPS)[number]["slug"];
