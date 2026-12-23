# Objective AI-Slop Detection Rubric

Flags indicate defaults and filler, not proof of authorship. Keep what works for the reader; cut what is decoration, cliché, or zero-decision reflex.

## Core 10 Patterns

| # | Pattern | Verdict | Why objectively | Script rule(s) |
| --- | --- | --- | --- | --- |
| 1 | **Indigo/violet gradient** | Dodge as default | Gradients aren't bad, but indigo-to-purple on every CTA and gradient headline text is the model's zero-decision choice. It signals no design system was set. Pick a palette from the product itself. | `indigo-violet-gradient`, `gradient-headline` |
| 2 | **Inter/Geist everywhere + eyebrow label** | Keep the font, dodge the kicker | One neutral sans for UI is good practice: legible, fast, consistent. A tracked all-caps label over every section does no informational job. Monospace labels on a non-code site are costume. | `eyebrow-kicker`, `mono-costume` *(fonts themselves never flagged)* |
| 3 | **Landing-page skeleton** | Keep structure, dodge filler | Hero, proof, features, pricing, FAQ is a working sales order and visitors expect it. The tell is three identical cards, grey logo boxes, canned FAQ answers, and a "Most popular" badge on the middle tier with no reason behind it. | `skeleton-filler` *(section order never flagged)* |
| 4 | **Cards and motion** | Keep when functional, dodge as default | A card earns its border and shadow when it's clickable or holds a self-contained unit. Boxes inside boxes, every block in the same `p-6` grid, and every section fading in on scroll are reflex. Spacing, dividers, and type hierarchy group things without drawing a box around them. Motion only for state change (hover, open, toggle), not entrance. | `nested-cards`, `uniform-card-grid`, `entrance-motion` |
| 5 | **Icons and badges** | Keep icons, dodge fake markers | Icons aid scanning. `01 / 02 / 03` on things that aren't a sequence, emoji standing in for real icons, and a pulsing green dot on a static fact are decoration pretending to be information. | `fake-numbering`, `emoji-icon`, `pulsing-dot` |
| 6 | **Dark mode or cream/serif/terracotta** | Neither | Pure aesthetics, no objective quality difference. Both are defaults, both are legitimate. The tell is taking the whole cliché package (aurora glow or clay accents) without checking product fit. | `cliche-palette-bundle` (`info` only; never flags dark mode or cream/serif/terracotta alone) |
| 7 | **Placeholder content** | Dodge always | Not a style, just unfinished work: dead links, "Acme", fake testimonials, "Made with v0" badge. | `placeholder-content`, `placeholder-link` |
| 8 | **"It's not just X. It's Y."** | Dodge in bulk | Contrast is a real rhetorical device and useful when Y adds information. One per page at most; five on a page reads as generated copy. | `contrast-formula` (1 = `info`, 2 = `warn`, 3+ = `error`) |
| 9 | **Hype words** | Dodge the words, keep useful microcopy | Supercharge, elevate, unlock, 10x say nothing and are saturated. "No credit card required" or "Ready to get started?" are fine because they remove friction or orient the reader. | `hype-word` *(safe microcopy allowlisted)* |
| 10 | **Stock headings and meta copy** | Keep headings, dodge meta | "How it works", "Pricing", "FAQ" help scanning and are what users look for. "Why Choose Us" is filler; use the actual benefit. "Key Takeaways" boxes, TL;DR labels, and copy narrating the stack ("processed locally in your browser") or system state ("in the queue") are self-referential tics. | `stock-heading`, `meta-copy` |

## Additional Checks

| Check | Rule | What to look for & fix |
| --- | --- | --- |
| **Slop Sans clichés** | `slop-sans-cliche` | Matches `phrases.txt` (113 brace-expanded templates), `cues.txt` (1,322 cues), `mined.txt` (213 mined phrases), and positive pairs from `training.txt` (respecting negative control pairs). Source: `context-dot-dev/slopsans` / `NousResearch/slop-sans-extension`. |
| **Dot separators** | `dot-separator` | Decorative `·`, `•`, `⋅`, `∙` joining unrelated tokens (`Fast · Simple · Secure`). Use spacing, commas, sentences, or remove the filler. |
| **Em-dash overuse** | `em-dash` | Repeated `—`, spaced ` – `, or prose `--`. Replace with periods, commas, colons, or parentheses. |
| **Anti-brief & wordiness** | `anti-brief`, `anti-brief-long-sentence`, `copy-repetition` | Throat-clearing openers ("In this article, we'll...", "Before we dive in..."), bloated sentences, and repeated headings or card lead-ins. Lead with the point and cut filler. |
