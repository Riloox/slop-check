<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.png">
    <img src="assets/logo.png" alt="slop-check" width="380">
  </picture>
</p>

Agent skill and hook that checks public text and UI for Slop Sans phrases, dot separators, em dashes, and 10 common AI design tells.

Inspired by [@teknium1](https://github.com/teknium1) / Nous Research's [slop-sans-extension](https://github.com/NousResearch/slop-sans-extension) and built on the wordlists from [context-dot-dev/slopsans](https://github.com/context-dot-dev/slopsans).

- `resources/` holds the Slop Sans lists (113 templates, 1,322 cues, 213 mined phrases, 108 positive pairs and 42 negative controls).
- `scripts/check_slop.py` scans `.md`, `.mdx`, `.txt`, `.html`, `.jsx`, `.tsx`, `.vue`, `.svelte`, `.astro`, and CSS for those phrases plus dot separators, em dash overuse, throat-clearing, placeholder links/badges, repeated contrast formulas, hype words, stock headings, nested cards, entrance motion, and default indigo/violet gradients.
- `references/patterns.md` has the full rubric, including what stays unflagged (Inter/Geist fonts, standard section order, useful microcopy, dark mode or cream/serif/terracotta alone).

## Install (send this to your agent)

```text
Clone https://github.com/Riloox/slop-check into .agents/skills/slop-check (or copy SKILL.md, scripts/check_slop.py, references/patterns.md, resources/). Copy hooks/hooks.json to .agents/hooks.json and rules/slop-check.md to .agents/rules/slop-check.md so it runs automatically on write_file|edit_file and flags issues on public text and UI. Test it once on a sloppy file and a clean file.
```

## Manual run

```sh
python .agents/skills/slop-check/scripts/check_slop.py path/to/file-or-dir
```

Flags: `--json`, `--strict`, `--stdin --kind text|ui|css`. Requires Python 3.
Set `"enabled": false` in `.agents/hooks.json` to pause the hook.

Flags are style cues, not proof of authorship. It misses context-dependent fluff, so still skim the output once yourself.

## Credits

- [slop-sans-extension](https://github.com/NousResearch/slop-sans-extension) by [Teknium (@teknium1)](https://github.com/teknium1) at Nous Research
- [Slop Sans](https://github.com/context-dot-dev/slopsans) by context.dev (phrase lists in `resources/`)
