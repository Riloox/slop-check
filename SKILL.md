---
name: slop-check
description: >-
  Automatically run quality checks on AI-generated public-facing text, copy,
  docs, and UI (HTML, JSX, TSX, Vue, Svelte, Astro, CSS, Markdown, MDX) to
  catch Slop Sans clichés, dot separators, em-dash overuse, anti-brief or
  over-complicated implementations, and the 10 objective AI-design tells
  (indigo/violet default gradients, eyebrow kickers, skeleton filler, nested
  cards and entrance motion, fake markers, cliché palette bundles, placeholder
  content, bulk "It's not just X. It's Y.", hype words, and stock/meta copy).
  Use before delivering or shipping any user-facing text or interface.
---

# Slop Check

Quality gate for public-facing prose and UI, combining:
1. [Slop Sans](https://github.com/context-dot-dev/slopsans) phrase detection (packaged by [NousResearch/slop-sans-extension](https://github.com/NousResearch/slop-sans-extension)), loaded from `./resources/`.
2. Typography and brevity tells: dot separators (`·` / `•`), em-dash overuse (`—`), anti-brief filler, and unnecessary UI complexity (nested card boxes, uniform `p-6` grids, entrance/scroll-reveal motion).
3. The 10 objective UI and copy verdicts in [patterns.md](./references/patterns.md).

## When to Run

Run this check **before finishing** whenever creating or editing:
- Marketing pages, landing pages, docs, blog posts, READMEs, changelogs, release notes, emails, or UI microcopy.
- Public UI files: `.html`, `.jsx`, `.tsx`, `.vue`, `.svelte`, `.astro`, `.css`, `.scss`, `.mdx`, `.md`, `.txt`.

Do **not** waste time flagging internal config files, code identifiers, or legitimate choices marked "Keep" in [patterns.md](./references/patterns.md) (Inter/Geist fonts, hero/pricing/FAQ page order, useful friction-removing microcopy, dark mode or cream/serif/terracotta alone).

## Workflow

1. **Run the automated scanner** on created or edited files:
   ```sh
   python .agents/skills/slop-check/scripts/check_slop.py <path-or-dir>
   ```
   For inline drafts not saved to a file:
   ```sh
   echo "<draft text>" | python .agents/skills/slop-check/scripts/check_slop.py --stdin --kind text
   ```
   Add `--json` for structured output or `--strict` to fail on warnings as well as errors.

2. **Review findings with judgment** (use [patterns.md](./references/patterns.md) as the rubric):
   - **`error`**: Must fix before shipping (placeholders, dead links, generator badges, dense Slop Sans clichés, 3+ "It's not just X. It's Y.", heavy hype or em-dash spam).
   - **`warn`**: Fix unless there is a concrete product reason (dot separators, em-dashes, indigo/violet default gradient, eyebrow kickers, unjustified "Most popular", nested cards, scroll-reveal motion, decorative `01/02/03`, pulsing dots on static facts, emoji icons, stock/meta headings, anti-brief filler).
   - **`info`**: Sanity check only (1 contrast formula, cliché palette bundle, monospace label, uniform `p-6` grid, long sentence).

3. **Do the human-eye check** for things regex cannot judge alone:
   - Is every sentence brief, concrete, and saying something true about *this* product?
   - Can any card, border, shadow, wrapper `<div>`, badge, or animation be removed while improving clarity?
   - Are copy claims specific rather than canned FAQ answers or generic three-card filler?
   - Is any contrast formula used at most once, and only where Y adds real information?

4. **Fix and re-run** until `check_slop.py` reports `0 error(s)` and no unaddressed warnings.

## Updating the Slop Sans Rule Lists

The raw wordlists in `./resources/` (`phrases.txt`, `cues.txt`, `mined.txt`, `training.txt`) come directly from `context-dot-dev/slopsans/source/`. Replace those files to pull upstream updates without editing `check_slop.py`.
