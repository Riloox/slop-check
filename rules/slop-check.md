---
trigger: always_on
description: Automatically apply slop-check quality standards to public-facing text and UI.
---

# Public Text & UI Quality Rule (`slop-check`)

When generating or editing **public-facing text, copy, docs, or UI** (HTML, JSX, TSX, Vue, Svelte, Astro, CSS, Markdown, MDX):

- Activate the `slop-check` skill and fix actionable findings reported by the `PostToolUse` hook before finishing.
- Keep copy brief, concrete, and plain: dodge Slop Sans clichés, hype words (`supercharge`, `elevate`, `unlock`, `10x`), dot separators (`·` / `•`), em-dash overuse (`—`), anti-brief throat-clearing, stock/meta headings (`Why Choose Us`, `Key Takeaways`, `TL;DR`, stack/state narration), and bulk `"It's not just X. It's Y."` (at most 1 per page).
- Keep UI simple and purposeful: dodge default indigo/violet gradients and gradient headlines, tracked all-caps eyebrow kickers, monospace costume labels, grey placeholder logo boxes, unjustified `"Most popular"` badges, nested card boxes, uniform `p-6` card-grid reflex, entrance/scroll-reveal motion, decorative `01/02/03`, emoji icons, pulsing dots on static facts, and all placeholders (`Acme`, dead `#` links, generator badges).
- Do **not** avoid legitimate patterns: neutral sans fonts (`Inter`/`Geist`), hero/proof/features/pricing/FAQ order, `"How it works"`/`"Pricing"`/`"FAQ"` headings, useful microcopy (`"No credit card required"`, `"Ready to get started?"`), functional cards, state-change motion, or dark mode / cream+serif+terracotta when they fit the product.
