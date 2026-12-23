#!/usr/bin/env python3
"""slop-check: Quality checks for public-facing AI-generated text and UI.

Combines:
- Slop Sans cliché lists (from context-dot-dev/slopsans, packaged by
  NousResearch/slop-sans-extension): phrases.txt, cues.txt, mined.txt, training.txt
- Punctuation & typography tells: dot separators, em-dash density, emoji icons
- Anti-brief & simplicity checks: filler narration, nested cards, uniform p-6 grids,
  scroll-reveal/entrance motion
- The 10 objective UI & copy patterns (indigo/violet gradients, eyebrow kickers,
  monospace costume, skeleton filler, fake markers, cliché palette bundles,
  placeholder content, "It's not just X. It's Y.", hype words, stock headings/meta)

Modes:
  python check_slop.py <path> [<path>...] [--json] [--strict]
  python check_slop.py --stdin [--kind text|ui|css] [--json]
  python check_slop.py --hook    # Antigravity PostToolUse hook handler (JSON stdin/stdout)
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
from dataclasses import dataclass, asdict
from typing import Iterable, List, Optional, Pattern, Sequence, Set, Tuple

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent
RESOURCES_DIR = SKILL_ROOT / "resources"

PUBLIC_TEXT_EXTS = {".md", ".mdx", ".txt"}
PUBLIC_UI_EXTS = {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte", ".astro"}
PUBLIC_CSS_EXTS = {".css", ".scss", ".sass"}
ALL_SUPPORTED_EXTS = PUBLIC_TEXT_EXTS | PUBLIC_UI_EXTS | PUBLIC_CSS_EXTS

SKIP_DIR_PARTS = {
    "node_modules",
    ".git",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".astro",
    ".svelte-kit",
    "coverage",
    "__pycache__",
    ".venv",
    "venv",
}

SEVERITY_RANK = {"info": 0, "warn": 1, "error": 2}


@dataclass
class Finding:
    rule: str
    severity: str  # "info" | "warn" | "error"
    line: int
    match: str
    message: str
    file: str = ""

    def format_short(self) -> str:
        loc = f"L{self.line}" if self.line > 0 else "doc"
        snippet = self.match.replace("\n", " ").strip()
        if len(snippet) > 64:
            snippet = snippet[:61] + "..."
        if snippet:
            return f"[{self.severity.upper()}] {loc} {self.rule}: {self.message} (\"{snippet}\")"
        return f"[{self.severity.upper()}] {loc} {self.rule}: {self.message}"


# ---------------------------------------------------------------------------
# Normalization & Slop Sans phrase loading
# ---------------------------------------------------------------------------

def norm_text(s: str) -> str:
    return (
        s.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )


def _escape_phrase_part(part: str) -> str:
    part = norm_text(part.strip())
    # Allow flexible whitespace between words
    tokens = [re.escape(tok) for tok in part.split()]
    return r"\s+".join(tokens)


def _compile_template_line(line: str) -> Optional[Pattern[str]]:
    line = norm_text(line.strip())
    if not line or line.startswith("#"):
        return None
    parts: List[str] = []
    pos = 0
    for m in re.finditer(r"\{([^{}]+)\}", line):
        before = line[pos : m.start()]
        if before:
            if before.strip():
                b_esc = _escape_phrase_part(before)
                if before[0].isspace() and parts:
                    parts.append(r"\s+")
                parts.append(b_esc)
                if before[-1].isspace():
                    parts.append(r"\s+")
            elif parts:
                parts.append(r"\s+")
        options = [_escape_phrase_part(o) for o in m.group(1).split("|") if o.strip()]
        if not options:
            return None
        # Longer alternatives first for better match spans
        options.sort(key=len, reverse=True)
        parts.append("(?:" + "|".join(options) + ")")
        pos = m.end()
    after = line[pos:]
    if after:
        if after.strip():
            if after[0].isspace() and parts:
                parts.append(r"\s+")
            parts.append(_escape_phrase_part(after))
        elif parts:
            parts.append(r"\s+")
    if not parts:
        return None
    body = "".join(parts)
    prefix = r"\b" if line[0].isalnum() else ""
    suffix = r"\b" if line[-1].isalnum() else ""
    return re.compile(prefix + body + suffix, re.IGNORECASE)


class SlopSansMatcher:
    def __init__(self, resources_dir: pathlib.Path = RESOURCES_DIR) -> None:
        self.template_patterns: List[Pattern[str]] = []
        self.exact_phrases: Set[str] = set()
        self.negative_phrases: Set[str] = set()
        self.first_word_index: dict[str, List[Tuple[str, ...]]] = {}
        self._load(resources_dir)

    def _add_exact(self, raw: str) -> None:
        phrase = norm_text(raw.strip().lower())
        phrase = re.sub(r"\s+", " ", phrase)
        if not phrase or phrase.startswith("#") or len(phrase) < 4:
            return
        words = tuple(phrase.split())
        if len(words) == 1 and len(words[0]) < 6:
            return
        self.exact_phrases.add(phrase)
        self.first_word_index.setdefault(words[0], []).append(words)

    def _load(self, resources_dir: pathlib.Path) -> None:
        phrases_file = resources_dir / "phrases.txt"
        if phrases_file.exists():
            for line in phrases_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                pat = _compile_template_line(line)
                if pat:
                    self.template_patterns.append(pat)

        for fname in ("cues.txt", "mined.txt"):
            fpath = resources_dir / fname
            if fpath.exists():
                for line in fpath.read_text(encoding="utf-8", errors="ignore").splitlines():
                    self._add_exact(line)

        training_file = resources_dir / "training.txt"
        if training_file.exists():
            for line in training_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if s.startswith("+ "):
                    self._add_exact(s[2:])
                elif s.startswith("- "):
                    neg = re.sub(r"\s+", " ", norm_text(s[2:].strip().lower()))
                    if neg:
                        self.negative_phrases.add(neg)

        # Sort candidate sequences longest-first per starting word
        for k in list(self.first_word_index.keys()):
            self.first_word_index[k].sort(key=len, reverse=True)

    def find_matches(self, text: str) -> List[Tuple[int, int, str]]:
        ntext = norm_text(text)
        raw_hits: List[Tuple[int, int, str]] = []

        # 1. Template regexes (phrases.txt)
        for pat in self.template_patterns:
            for m in pat.finditer(ntext):
                span_txt = re.sub(r"\s+", " ", m.group(0).strip().lower())
                if span_txt in self.negative_phrases:
                    continue
                raw_hits.append((m.start(), m.end(), m.group(0)))

        # 2. Exact word-indexed trie lookup (cues.txt, mined.txt, training.txt +)
        word_matches = list(re.finditer(r"[A-Za-z0-9']+", ntext))
        lower_words = [wm.group(0).lower() for wm in word_matches]
        n = len(lower_words)
        i = 0
        while i < n:
            cands = self.first_word_index.get(lower_words[i])
            if cands:
                for seq in cands:
                    slen = len(seq)
                    if i + slen <= n and tuple(lower_words[i : i + slen]) == seq:
                        # Ensure no intervening heavy punctuation (comma/period/newline)
                        start = word_matches[i].start()
                        end = word_matches[i + slen - 1].end()
                        between = ntext[start:end]
                        if re.search(r"[.!?;:\n]", between):
                            continue
                        norm_hit = " ".join(seq)
                        if norm_hit in self.negative_phrases:
                            continue
                        raw_hits.append((start, end, ntext[start:end]))
                        break
            i += 1

        # Deduplicate overlapping hits, keeping longest spans
        raw_hits.sort(key=lambda t: (t[0], -(t[1] - t[0])))
        deduped: List[Tuple[int, int, str]] = []
        last_end = -1
        for start, end, matched in raw_hits:
            if start < last_end:
                continue
            deduped.append((start, end, matched))
            last_end = end
        return deduped


_SLOP_MATCHER: Optional[SlopSansMatcher] = None


def get_slop_matcher() -> SlopSansMatcher:
    global _SLOP_MATCHER
    if _SLOP_MATCHER is None:
        _SLOP_MATCHER = SlopSansMatcher()
    return _SLOP_MATCHER


# ---------------------------------------------------------------------------
# Line mapping & visible text extraction
# ---------------------------------------------------------------------------

def _line_of_offset(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _blank_keeping_newlines(s: str) -> str:
    return re.sub(r"[^\n]", " ", s)


def extract_prose_from_markdown(src: str) -> str:
    # Remove frontmatter while keeping line numbers
    out = re.sub(
        r"\A---\r?\n.*?\r?\n---(?:\r?\n|\Z)",
        lambda m: _blank_keeping_newlines(m.group(0)),
        src,
        count=1,
        flags=re.DOTALL,
    )
    # Remove fenced code blocks
    out = re.sub(
        r"```.*?```|~~~.*?~~~",
        lambda m: _blank_keeping_newlines(m.group(0)),
        out,
        flags=re.DOTALL,
    )
    # Remove HTML comments
    out = re.sub(
        r"<!--.*?-->",
        lambda m: _blank_keeping_newlines(m.group(0)),
        out,
        flags=re.DOTALL,
    )
    # Remove inline code spans
    out = re.sub(r"`[^`\n]+`", lambda m: _blank_keeping_newlines(m.group(0)), out)
    # Remove markdown URLs so URL paths don't match prose patterns
    out = re.sub(
        r"\]\(([^)]+)\)",
        lambda m: "](" + _blank_keeping_newlines(m.group(1)) + ")",
        out,
    )
    out = re.sub(r"https?://\S+", lambda m: _blank_keeping_newlines(m.group(0)), out)
    return out


def extract_visible_text_from_ui(src: str) -> str:
    """Replace tags, scripts, styles, comments, and code blocks with spaces while keeping line numbers."""
    out = src
    # Blank out script, style, code, pre, kbd, samp blocks
    for tag in ("script", "style", "code", "pre", "kbd", "samp"):
        out = re.sub(
            rf"<{tag}\b[^>]*>.*?</{tag}>",
            lambda m: _blank_keeping_newlines(m.group(0)),
            out,
            flags=re.IGNORECASE | re.DOTALL,
        )
    # Blank out HTML and JSX comments
    out = re.sub(
        r"<!--.*?-->",
        lambda m: _blank_keeping_newlines(m.group(0)),
        out,
        flags=re.DOTALL,
    )
    out = re.sub(
        r"\{\s*/\*.*?\*/\s*\}",
        lambda m: _blank_keeping_newlines(m.group(0)),
        out,
        flags=re.DOTALL,
    )
    # Blank out JS import/export/type preamble lines that aren't JSX text
    out = re.sub(
        r"^(?:import|export\s+(?:type|interface)|const\s+\w+\s*=|let\s+\w+\s*=|type\s+\w+|interface\s+\w+).*$",
        lambda m: _blank_keeping_newlines(m.group(0)),
        out,
        flags=re.MULTILINE,
    )

    # Walk tags while respecting quotes and balanced braces inside JSX attributes
    # (e.g., whileInView={{ opacity: 1 }}). Keep user-facing string attributes.
    buf = list(out)
    n = len(out)
    i = 0
    while i < n:
        ch = out[i]
        if ch == "<" and i + 1 < n and (out[i + 1].isalpha() or out[i + 1] in "/!"):
            j = i + 1
            brace_depth = 0
            quote: Optional[str] = None
            while j < n:
                cj = out[j]
                if quote:
                    if cj == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if cj == quote:
                        quote = None
                else:
                    if cj in ('"', "'"):
                        quote = cj
                    elif cj == "{":
                        brace_depth += 1
                    elif cj == "}" and brace_depth > 0:
                        brace_depth -= 1
                    elif cj == ">" and brace_depth == 0:
                        j += 1
                        break
                j += 1
            tag_str = out[i:j]
            repl = list(_blank_keeping_newlines(tag_str))
            for am in re.finditer(
                r"""\b(?:alt|title|aria-label|placeholder|label|description|subtitle|heading|cta)\s*=\s*(?:"([^"]*)"|'([^']*)')""",
                tag_str,
                flags=re.IGNORECASE,
            ):
                grp_idx = 1 if am.group(1) is not None else 2
                s, e = am.start(grp_idx), am.end(grp_idx)
                repl[s:e] = list(tag_str[s:e])
            buf[i:j] = repl
            i = j
        else:
            i += 1
    out = "".join(buf)

    # Unescape common HTML entities without shifting lines dramatically
    out = out.replace("&amp;", "&").replace("&rsquo;", "'").replace("&#39;", "'")
    out = out.replace("&mdash;", "—").replace("&ndash;", "–").replace("&middot;", "·")
    out = out.replace("&bull;", "•").replace("&quot;", '"').replace("&nbsp;", " ")
    # Blank out single-line JS/TS control lines (e.g. "export function Landing() {")
    out = re.sub(
        r"^\s*(?:export\s+default\s+|export\s+)?(?:async\s+)?function\b.*$|^\s*return\s*\(?\s*$|^\s*\)\s*;?\s*$|^\s*\}\s*;?\s*$",
        lambda m: _blank_keeping_newlines(m.group(0)),
        out,
        flags=re.MULTILINE,
    )
    return out


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text))


# ---------------------------------------------------------------------------
# Pattern definitions
# ---------------------------------------------------------------------------

HYPE_WORD_RE = re.compile(
    r"\b("
    r"supercharg(?:e|es|ed|ing)|"
    r"turbocharg(?:e|es|ed|ing)|"
    r"elevat(?:e|es|ed|ing)|"
    r"unlock(?:s|ed|ing)?|"
    r"unleash(?:es|ed|ing)?|"
    r"revolutioniz(?:e|es|ed|ing)|"
    r"game[- ]chang(?:er|ing)|"
    r"seamless(?:ly)?|"
    r"effortless(?:ly)?|"
    r"cutting[- ]edge|"
    r"next[- ]gen(?:eration)?|"
    r"state[- ]of[- ]the[- ]art|"
    r"world[- ]class|"
    r"best[- ]in[- ]class|"
    r"10x\b|"
    r"skyrocket(?:s|ed|ing)?|"
    r"reimagin(?:e|es|ed|ing)|"
    r"paradigm[- ]shift|"
    r"synerg(?:y|ies|istic)|"
    r"transformative|"
    r"holistic(?:ally)?|"
    r"hyper[- ]connected|"
    r"robust\s+and\s+scalable|"
    r"empower(?:s|ed|ing)?\s+(?:your|teams|users|businesses|creators)"
    r")\b",
    re.IGNORECASE,
)

# Useful friction-removing microcopy that must never trigger hype checks
SAFE_MICROCOPY_RE = re.compile(
    r"no credit card required|ready to get started|cancel anytime|free forever|no setup required",
    re.IGNORECASE,
)

CONTRAST_FORMULA_RE = re.compile(
    r"(?:"
    r"\bit(?:'s|\s+is)\s+not\s+(?:just|merely|only)\b[^.!?\n]{1,70}[.,;:\u2014\u2013-]+\s*(?:it(?:'s|\s+is)|but)\b|"
    r"\b(?:this|that)\s+(?:isn't|is\s+not)\s+(?:just|merely)\b[^.!?\n]{1,70}[.,;:\u2014\u2013-]+\s*(?:it(?:'s|\s+is)|this\s+is|that\s+is)\b|"
    r"\bnot\s+just\b[^.!?\n]{1,50},\s*(?:but|it(?:'s|\s+is))\b|"
    r"\bmore\s+than\s+(?:just\s+)?[^.!?\n]{1,50}[\u2014\u2013-]+\s*it(?:'s|\s+is)\b|"
    r"\bisn't\s+just\b[^.!?\n]{1,60}[.,;:\u2014\u2013-]+\s*it(?:'s|\s+is)\b"
    r")",
    re.IGNORECASE,
)

STOCK_HEADING_RE = re.compile(
    r"\b("
    r"why\s+choose\s+us|"
    r"key\s+takeaways|"
    r"tl\s*;?\s*dr:?|"
    r"at\s+a\s+glance|"
    r"the\s+bottom\s+line"
    r")\b",
    re.IGNORECASE,
)

META_COPY_RE = re.compile(
    r"\b("
    r"processed\s+locally\s+in\s+(?:your|the)\s+browser|"
    r"runs?\s+(?:entirely|100%?|completely)\s+in\s+your\s+browser|"
    r"your\s+(?:data|text|files?)\s+never\s+leaves?\s+your\s+(?:device|browser|machine)|"
    r"in\s+the\s+queue|"
    r"under\s+the\s+hood|"
    r"built\s+with\s+modern\s+(?:tech|technology|tools)"
    r")\b",
    re.IGNORECASE,
)

ANTI_BRIEF_RE = re.compile(
    r"(?:"
    r"\bin\s+this\s+(?:article|post|guide|section|document),?\s+(?:we(?:'ll|\s+will)|i(?:'ll|\s+will))|"
    r"\bbefore\s+we\s+(?:dive\s+in|get\s+started|begin)|"
    r"\blet(?:'s|\s+us)\s+take\s+a\s+(?:moment|closer\s+look|step\s+back)\s+to|"
    r"\bwithout\s+further\s+ado|"
    r"\bas\s+mentioned\s+(?:earlier|above|previously)|"
    r"\bneedless\s+to\s+say|"
    r"\bit\s+goes\s+without\s+saying|"
    r"\bto\s+put\s+it\s+simply|"
    r"\bin\s+order\s+to\b"
    r")",
    re.IGNORECASE,
)

PLACEHOLDER_TEXT_RE = re.compile(
    r"(?:"
    r"\blorem\s+ipsum\b|"
    r"\bacme(?:\s+(?:corp|inc|co|studios?|labs?))?\b|"
    r"\b(?:john|jane)\s+doe\b|"
    r"\bfoo@bar\.com\b|"
    r"\bhello@example\.com\b|"
    r"\bexample\.com\b|"
    r"\bmade\s+with\s+v0\b|"
    r"\bbuilt\s+with\s+(?:bolt|lovable|replit|v0)\b|"
    r"\bpowered\s+by\s+(?:lovable|bolt|v0)\b|"
    r"\[\s*(?:insert|your|company|product|name|headline|cta|todo|tbd)\b[^\]\n]{0,40}\]"
    r")",
    re.IGNORECASE,
)

EMOJI_ICON_RE = re.compile(
    "["
    "\U0001F300-\U0001F6FF"
    "\U0001F900-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "]"
)

DOT_SEP_RE = re.compile(r"\s[\u00b7\u2022\u22c5\u2219]\s")


# ---------------------------------------------------------------------------
# Prose checks (runs on visible prose for text, MDX, and UI files)
# ---------------------------------------------------------------------------

def check_prose(prose: str, is_ui: bool, file_label: str) -> List[Finding]:
    findings: List[Finding] = []
    nprose = norm_text(prose)
    wc = word_count(nprose)

    # 1. Slop Sans cliché lists (skip allowlisted friction-removing microcopy)
    matcher = get_slop_matcher()
    hits = [
        h for h in matcher.find_matches(nprose)
        if not SAFE_MICROCOPY_RE.fullmatch(h[2].strip().rstrip("?.!"))
    ]
    if hits:
        per_100 = (len(hits) / max(wc, 1)) * 100
        sev = "error" if (len(hits) >= 5 or (wc >= 80 and per_100 >= 2.0)) else "warn"
        for start, _end, matched in hits[:12]:
            findings.append(Finding(
                rule="slop-sans-cliche",
                severity=sev,
                line=_line_of_offset(nprose, start),
                match=matched,
                message="AI cliché phrase flagged by Slop Sans rules; state the concrete fact plainly.",
                file=file_label,
            ))
        if len(hits) > 12:
            findings.append(Finding(
                rule="slop-sans-cliche",
                severity=sev,
                line=0,
                match=f"+{len(hits) - 12} more",
                message=f"Total {len(hits)} Slop Sans cliché matches ({per_100:.1f} per 100 words).",
                file=file_label,
            ))

    # 2. Dot separators (middle dot / bullet separator inside inline text, not list bullets)
    for line_idx, raw_line in enumerate(prose.splitlines(), 1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        # Skip markdown unordered bullet list markers at line start
        if re.match(r"^[\u2022\u00b7]\s+", stripped) and len(re.findall(r"\s[\u00b7\u2022\u22c5\u2219]\s", stripped)) == 0:
            continue
        if DOT_SEP_RE.search(stripped):
            findings.append(Finding(
                rule="dot-separator",
                severity="warn",
                line=line_idx,
                match=stripped[:80],
                message="Decorative dot separator (· / •) in copy or UI; use spacing, a sentence, a comma, or a plain vertical rule only when needed.",
                file=file_label,
            ))

    # 3. Em-dash density (—, spaced en-dash –, or prose --)
    em_hits: List[Tuple[int, str]] = []
    for m in re.finditer(r"\u2014|\s\u2013\s|(?<=[A-Za-z0-9])\s*--\s*(?=[A-Za-z0-9])", prose):
        em_hits.append((_line_of_offset(prose, m.start()), m.group(0)))
    if em_hits:
        count = len(em_hits)
        density = (count / max(wc, 1)) * 200
        if count >= 5 or (wc >= 100 and density > 2.0):
            sev = "error"
        elif count >= 2 or (wc >= 60 and density > 1.0):
            sev = "warn"
        else:
            sev = "info"
        # Only report info if >=1 em-dash and it's UI text; avoid nagging long prose for 1 dash
        if sev != "info" or is_ui:
            lines_str = ", ".join(f"L{ln}" for ln, _ in em_hits[:6])
            more = f" +{count - 6} more" if count > 6 else ""
            findings.append(Finding(
                rule="em-dash",
                severity=sev,
                line=em_hits[0][0],
                match=f"{count}x ({lines_str}{more})",
                message="Em-dash overuse is a strong AI-copy tell; prefer periods, commas, colons, or parentheses.",
                file=file_label,
            ))

    # 4. "It's not just X. It's Y." (allow 1 per page, dodge in bulk)
    contrast_hits = list(CONTRAST_FORMULA_RE.finditer(nprose))
    if contrast_hits:
        c = len(contrast_hits)
        if c >= 3:
            sev = "error"
            msg = f"{c} 'It's not just X, it's Y' contrast formulas found; cut to at most 1 where Y adds real info."
        elif c == 2:
            sev = "warn"
            msg = "2 'It's not just X, it's Y' contrast formulas found; keep at most 1 per page."
        else:
            sev = "info"
            msg = "1 contrast formula found; allowed if Y adds information, do not add more."
        findings.append(Finding(
            rule="contrast-formula",
            severity=sev,
            line=_line_of_offset(nprose, contrast_hits[0].start()),
            match=contrast_hits[0].group(0).strip(),
            message=msg,
            file=file_label,
        ))

    # 5. Hype words (keep useful microcopy)
    seen_hype: List[Tuple[int, str]] = []
    for m in HYPE_WORD_RE.finditer(nprose):
        # Skip if part of safe microcopy line
        line_start = nprose.rfind("\n", 0, m.start()) + 1
        line_end = nprose.find("\n", m.end())
        line_txt = nprose[line_start : (line_end if line_end != -1 else len(nprose))]
        if SAFE_MICROCOPY_RE.search(line_txt) and m.group(0).lower() not in {"supercharge", "elevate", "unlock", "10x"}:
            continue
        seen_hype.append((_line_of_offset(nprose, m.start()), m.group(0)))
    if seen_hype:
        sev = "error" if len(seen_hype) >= 5 else "warn"
        for ln, tok in seen_hype[:8]:
            findings.append(Finding(
                rule="hype-word",
                severity=sev,
                line=ln,
                match=tok,
                message="Empty hype word; replace with a specific outcome, number, or plain verb.",
                file=file_label,
            ))
        if len(seen_hype) > 8:
            findings.append(Finding(
                rule="hype-word",
                severity=sev,
                line=0,
                match=f"+{len(seen_hype) - 8} more",
                message=f"Total {len(seen_hype)} hype words detected.",
                file=file_label,
            ))

    # 6. Stock headings & meta copy (keep "How it works", "Pricing", "FAQ")
    for m in STOCK_HEADING_RE.finditer(nprose):
        findings.append(Finding(
            rule="stock-heading",
            severity="warn",
            line=_line_of_offset(nprose, m.start()),
            match=m.group(0),
            message="Filler/meta heading ('Why Choose Us', 'Key Takeaways', 'TL;DR'); use the actual benefit or delete the meta wrapper.",
            file=file_label,
        ))

    for m in META_COPY_RE.finditer(nprose):
        findings.append(Finding(
            rule="meta-copy",
            severity="warn",
            line=_line_of_offset(nprose, m.start()),
            match=m.group(0),
            message="Self-referential stack or system-state meta copy; only keep if a user needs it to act.",
            file=file_label,
        ))

    # 7. Anti-brief & filler narration
    for m in ANTI_BRIEF_RE.finditer(nprose):
        findings.append(Finding(
            rule="anti-brief",
            severity="warn",
            line=_line_of_offset(nprose, m.start()),
            match=m.group(0),
            message="Throat-clearing / wordy phrasing; cut filler and lead with the point.",
            file=file_label,
        ))

    # 8. Long run-on sentences (lack of brevity)
    max_words = 42 if is_ui else 60
    for line_idx, raw_line in enumerate(nprose.splitlines(), 1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("|"):
            continue
        for sent in re.split(r"(?<=[.!?])\s+", stripped):
            swc = word_count(sent)
            if swc > max_words:
                findings.append(Finding(
                    rule="anti-brief-long-sentence",
                    severity="info",
                    line=line_idx,
                    match=sent[:70] + "...",
                    message=f"Long sentence ({swc} words); split or trim for clarity.",
                    file=file_label,
                ))

    # 9. Placeholder content (always dodge)
    for m in PLACEHOLDER_TEXT_RE.finditer(nprose):
        findings.append(Finding(
            rule="placeholder-content",
            severity="error",
            line=_line_of_offset(nprose, m.start()),
            match=m.group(0),
            message="Placeholder or builder-badge content must be replaced or removed before publishing.",
            file=file_label,
        ))

    # 10. Repeated filler lead-ins / headings
    heading_seen: dict[str, int] = {}
    for line_idx, raw_line in enumerate(nprose.splitlines(), 1):
        hm = re.match(r"^\s*#{1,4}\s+(.+)$", raw_line)
        if hm:
            key = re.sub(r"\s+", " ", hm.group(1).strip().lower())
            if key in heading_seen:
                findings.append(Finding(
                    rule="copy-repetition",
                    severity="info",
                    line=line_idx,
                    match=hm.group(1).strip(),
                    message=f"Duplicate heading (first seen on L{heading_seen[key]}).",
                    file=file_label,
                ))
            else:
                heading_seen[key] = line_idx

    return findings


# ---------------------------------------------------------------------------
# UI / CSS structural checks
# ---------------------------------------------------------------------------

def _is_card_class(cls: str) -> bool:
    has_box = bool(re.search(r"\b(?:border(?:-[a-z0-9]+)?|shadow(?:-[a-z0-9]+)?|card)\b", cls))
    has_shape = bool(re.search(r"\b(?:rounded(?:-[a-z0-9]+)?|p-\d+|px-\d+|py-\d+)\b", cls))
    return has_box and has_shape


def check_ui_and_css(src: str, is_css: bool, file_label: str) -> List[Finding]:
    findings: List[Finding] = []

    # 1. Indigo / violet / purple default gradient
    tw_grad_re = re.compile(
        r"\b(?:from-(?:indigo|violet|purple)-\d{2,3}[^\"'`\n]{0,80}to-(?:purple|indigo|violet|fuchsia|pink)-\d{2,3}"
        r"|from-(?:fuchsia|pink)-\d{2,3}[^\"'`\n]{0,80}to-(?:indigo|violet|purple)-\d{2,3})",
        re.IGNORECASE,
    )
    for m in tw_grad_re.finditer(src):
        findings.append(Finding(
            rule="indigo-violet-gradient",
            severity="warn",
            line=_line_of_offset(src, m.start()),
            match=m.group(0),
            message="Default indigo/violet/purple gradient detected; pick a palette derived from the product.",
            file=file_label,
        ))

    # Gradient headline text
    for m in re.finditer(r"bg-clip-text[^\"'`\n]{0,60}text-transparent|text-transparent[^\"'`\n]{0,60}bg-clip-text", src):
        ctx_start = max(0, m.start() - 100)
        ctx_end = min(len(src), m.end() + 100)
        if re.search(r"bg-gradient-to-|linear-gradient|from-(?:indigo|violet|purple)", src[ctx_start:ctx_end]):
            findings.append(Finding(
                rule="gradient-headline",
                severity="warn",
                line=_line_of_offset(src, m.start()),
                match=m.group(0),
                message="Gradient text is an AI-default tell; use solid high-contrast type unless the brand calls for it.",
                file=file_label,
            ))

    # CSS linear-gradient with indigo/violet/purple hues
    for m in re.finditer(r"linear-gradient\([^;\n)]+\)", src, re.IGNORECASE):
        val = m.group(0)
        if re.search(r"#(?:6366f1|4f46e5|4338ca|7c3aed|8b5cf6|6d28d9|a855f7|9333ea|c084fc|818cf8)\b", val, re.IGNORECASE):
            findings.append(Finding(
                rule="indigo-violet-gradient",
                severity="warn",
                line=_line_of_offset(src, m.start()),
                match=val[:75],
                message="Default Tailwind indigo/violet/purple gradient in CSS; pick a product-specific palette.",
                file=file_label,
            ))

    # 2. Eyebrow / kicker labels (DO NOT flag Inter/Geist fonts themselves!)
    for m in re.finditer(
        r"""(?:className|class)\s*=\s*(?:"([^"]+)"|'([^']+)'|\{`([^`]+)`\})""",
        src,
    ):
        cls = m.group(1) or m.group(2) or m.group(3) or ""
        ln = _line_of_offset(src, m.start())
        has_upper = bool(re.search(r"\buppercase\b", cls))
        has_track = bool(re.search(r"\btracking-(?:wide|wider|widest|\[0\.(?:0[89]|[1-9]\d*)em\])\b", cls))
        has_small = bool(re.search(r"\btext-(?:xs|\[1[01]px\]|\[0\.[67]\d*rem\])\b", cls))
        if has_upper and has_track and has_small:
            findings.append(Finding(
                rule="eyebrow-kicker",
                severity="warn",
                line=ln,
                match=cls[:70],
                message="Tracked all-caps eyebrow/kicker label adds no info; remove it or make the heading self-sufficient.",
                file=file_label,
            ))
        # Monospace costume on non-code labels
        if re.search(r"\bfont-mono\b", cls) and (has_upper or has_track or has_small):
            before = src[max(0, m.start() - 30) : m.start()].lower()
            if not re.search(r"<(?:code|pre|kbd|samp)\b", before):
                findings.append(Finding(
                    rule="mono-costume",
                    severity="info",
                    line=ln,
                    match=cls[:70],
                    message="Monospace label outside code/terminal context reads as costume; use the UI sans unless showing code/data.",
                    file=file_label,
                ))

    # CSS uppercase + letter-spacing kicker check
    if is_css:
        for m in re.finditer(r"\{[^{}]*\}", src, re.DOTALL):
            block = m.group(0)
            if re.search(r"text-transform\s*:\s*uppercase", block, re.IGNORECASE) and re.search(
                r"letter-spacing\s*:\s*0?\.(?:0[89]|[1-9]\d*)em", block, re.IGNORECASE
            ):
                findings.append(Finding(
                    rule="eyebrow-kicker",
                    severity="warn",
                    line=_line_of_offset(src, m.start()),
                    match="uppercase + wide letter-spacing",
                    message="Tracked all-caps kicker style in CSS; verify it does a real informational job.",
                    file=file_label,
                ))

    if is_css:
        # Motion on entrance in CSS
        for m in re.finditer(r"@keyframes\s+(fade[-_]?in|slide[-_]?up|reveal|float|pulse[-_]?dot)[^{]*\{", src, re.IGNORECASE):
            findings.append(Finding(
                rule="entrance-motion",
                severity="info",
                line=_line_of_offset(src, m.start()),
                match=m.group(0).strip(),
                message="Entrance/decorative animation keyframe; keep motion for state changes (hover, open, toggle).",
                file=file_label,
            ))
        return findings

    # 3. Dead links & builder badges in markup
    for m in re.finditer(r"""href\s*=\s*(?:"(\s*|#|javascript:void\(0\))"\s*|'(\s*|#|javascript:void\(0\))'\s*)""", src, re.IGNORECASE):
        findings.append(Finding(
            rule="placeholder-link",
            severity="error",
            line=_line_of_offset(src, m.start()),
            match=m.group(0).strip(),
            message="Dead placeholder link; wire a real destination or remove it.",
            file=file_label,
        ))

    # 4. Landing-page skeleton filler ("Most popular" badge, grey logo placeholders)
    for m in re.finditer(r"\b(?:most\s+popular|best\s+value)\b", src, re.IGNORECASE):
        findings.append(Finding(
            rule="skeleton-filler",
            severity="warn",
            line=_line_of_offset(src, m.start()),
            match=m.group(0),
            message="Unjustified 'Most popular' / 'Best value' badge; only show if backed by real usage data or a concrete reason.",
            file=file_label,
        ))

    logo_placeholder_matches = list(re.finditer(
        r"""(?:className|class)\s*=\s*["'][^"']*\b(?:bg-(?:gray|zinc|slate|neutral)-(?:100|200|300|800|900))\b[^"']*\b(?:h-(?:6|7|8|9|10))\b[^"']*\b(?:w-(?:20|24|28|32))\b[^"']*["']""",
        src,
    ))
    if len(logo_placeholder_matches) >= 3:
        findings.append(Finding(
            rule="skeleton-filler",
            severity="warn",
            line=_line_of_offset(src, logo_placeholder_matches[0].start()),
            match=f"{len(logo_placeholder_matches)} grey rect placeholders",
            message="Grey placeholder logo boxes detected; use real customer logos or cut the logo strip.",
            file=file_label,
        ))

    # 5. Cards-as-default: nested boxes & uniform p-6 card reflex
    p6_cards = 0
    for m in re.finditer(r"""(?:className|class)\s*=\s*["']([^"']+)["']""", src):
        cls = m.group(1)
        if re.search(r"\bp-6\b", cls) and _is_card_class(cls):
            p6_cards += 1
    if p6_cards >= 4:
        findings.append(Finding(
            rule="uniform-card-grid",
            severity="info",
            line=0,
            match=f"{p6_cards}x bordered/shadowed p-6 blocks",
            message="Repeated p-6 card boxes; group content with spacing, dividers, and type hierarchy unless each card is clickable/self-contained.",
            file=file_label,
        ))

    # Simple nesting stack for card containers
    depth_stack: List[Tuple[str, bool]] = []
    nested_hits: List[int] = []
    for tm in re.finditer(r"<(/?)(div|section|article|aside|li|main|form)\b([^>]*)>", src, re.IGNORECASE | re.DOTALL):
        closing = tm.group(1) == "/"
        tag = tm.group(2).lower()
        attrs = tm.group(3)
        if closing:
            for idx in range(len(depth_stack) - 1, -1, -1):
                if depth_stack[idx][0] == tag:
                    depth_stack = depth_stack[:idx]
                    break
        else:
            if attrs.rstrip().endswith("/"):
                continue
            cm = re.search(r"""(?:className|class)\s*=\s*["']([^"']+)["']""", attrs)
            is_card = bool(cm and _is_card_class(cm.group(1)))
            depth_stack.append((tag, is_card))
            if is_card and sum(1 for _, c in depth_stack if c) >= 2:
                nested_hits.append(_line_of_offset(src, tm.start()))
    if nested_hits:
        lines_str = ", ".join(f"L{ln}" for ln in nested_hits[:4])
        findings.append(Finding(
            rule="nested-cards",
            severity="warn",
            line=nested_hits[0],
            match=f"{len(nested_hits)} nested card(s): {lines_str}",
            message="Boxes inside boxes detected; flatten nested borders/shadows and use whitespace or dividers.",
            file=file_label,
        ))

    # 6. Entrance / scroll-reveal motion reflex
    motion_hits = list(re.finditer(
        r"\b(?:whileInView|data-aos|AOS\.init|useScroll|ScrollTrigger|animate-fade[-_]?in(?:-up)?|scroll-reveal)\b",
        src,
    ))
    if len(motion_hits) >= 2:
        findings.append(Finding(
            rule="entrance-motion",
            severity="warn",
            line=_line_of_offset(src, motion_hits[0].start()),
            match=f"{len(motion_hits)}x ({motion_hits[0].group(0)})",
            message="Scroll-triggered / entrance animations across sections; reserve motion for state changes (hover, open, toggle).",
            file=file_label,
        ))

    # 7. Fake markers: pulsing dot on static facts, decorative 01/02/03, emoji icons
    for m in re.finditer(r"""(?:className|class)\s*=\s*["']([^"']*(?:animate-pulse|animate-ping)[^"']*)["']""", src):
        cls = m.group(1)
        if re.search(r"\brounded-full\b", cls) and re.search(r"\b(?:w|h)-(?:1\.5|2|2\.5|3)\b", cls):
            findings.append(Finding(
                rule="pulsing-dot",
                severity="warn",
                line=_line_of_offset(src, m.start()),
                match=cls[:70],
                message="Pulsing dot marker; only animate live/real-time status, never static badges or copy.",
                file=file_label,
            ))

    # Decorative 01 / 02 / 03 markers outside <ol>
    zero_pad_hits = list(re.finditer(r">\s*(0[1-9])\s*</(?:span|div|p|h[1-6])>", src))
    if len(zero_pad_hits) >= 3 and "<ol" not in src.lower():
        findings.append(Finding(
            rule="fake-numbering",
            severity="warn",
            line=_line_of_offset(src, zero_pad_hits[0].start()),
            match=", ".join(m.group(1) for m in zero_pad_hits[:4]),
            message="Decorative 01/02/03 markers on non-sequential items; remove or use a real ordered list if sequence matters.",
            file=file_label,
        ))

    # Emoji standing in for UI icons
    for m in re.finditer(r"<(?:span|div|button|a|h[1-6]|p|li)\b[^>]*>\s*(" + EMOJI_ICON_RE.pattern + r"(?:\uFE0F)?)\s*(?:</|<)", src):
        findings.append(Finding(
            rule="emoji-icon",
            severity="warn",
            line=_line_of_offset(src, m.start()),
            match=m.group(1),
            message="Emoji standing in for a UI icon; use a proper icon set or plain text.",
            file=file_label,
        ))
    for m in re.finditer(r"<(?:h[1-6]|button|a|span)\b[^>]*>\s*(" + EMOJI_ICON_RE.pattern + r"(?:\uFE0F)?)\s+[A-Za-z]", src):
        findings.append(Finding(
            rule="emoji-icon",
            severity="info",
            line=_line_of_offset(src, m.start()),
            match=m.group(1),
            message="Emoji prefix inside UI heading/control; verify it isn't substituting for a real icon.",
            file=file_label,
        ))

    # 8. Cliché palette bundle (NEVER flag dark mode or cream/serif/terracotta alone!)
    has_aurora = bool(re.search(r"\bblur-(?:3xl|\[(?:80|90|1\d\d|2\d\d)px\])\b", src)) and bool(
        re.search(r"\b(?:bg-indigo-|bg-violet-|bg-purple-|from-indigo-|from-violet-|from-purple-)\b", src)
    )
    if has_aurora:
        findings.append(Finding(
            rule="cliche-palette-bundle",
            severity="info",
            line=0,
            match="aurora glow blur + indigo/violet/purple orb",
            message="Dark-mode aurora glow cliché detected; dark mode is fine on its own, just confirm the glow fits the product.",
            file=file_label,
        ))

    has_cream_bg = bool(re.search(r"#(?:f[5-9a-f][f0-9a-f][0-9a-f][e0-9a-f][0-9a-f]|faf7f2|f7f3eb|f5f0e8|fdf8f3)\b|\bbg-(?:amber|orange|stone)-50\b", src, re.IGNORECASE))
    has_serif = bool(re.search(r"\bfont-serif\b|Playfair|Instrument\s+Serif|Newsreader|Fraunces|Cormorant", src, re.IGNORECASE))
    has_terracotta = bool(re.search(r"#(?:c2410c|d97757|c86d51|b45309|e07a5f|cb6843)\b|\b(?:terracotta|clay)\b", src, re.IGNORECASE))
    if has_cream_bg and has_serif and has_terracotta:
        findings.append(Finding(
            rule="cliche-palette-bundle",
            severity="info",
            line=0,
            match="cream + serif + terracotta bundle",
            message="Full cream/serif/terracotta cliché package detected; legitimate aesthetic, just confirm product fit.",
            file=file_label,
        ))

    return findings


# ---------------------------------------------------------------------------
# Entrypoints
# ---------------------------------------------------------------------------

def analyze_content(content: str, kind: str, file_label: str = "") -> List[Finding]:
    findings: List[Finding] = []
    if kind == "css":
        findings.extend(check_ui_and_css(content, is_css=True, file_label=file_label))
    elif kind == "ui":
        findings.extend(check_ui_and_css(content, is_css=False, file_label=file_label))
        prose = extract_visible_text_from_ui(content)
        findings.extend(check_prose(prose, is_ui=True, file_label=file_label))
    else:  # text / md / mdx
        prose = extract_prose_from_markdown(content)
        findings.extend(check_prose(prose, is_ui=False, file_label=file_label))
        if file_label.lower().endswith(".mdx"):
            findings.extend(check_ui_and_css(content, is_css=False, file_label=file_label))
    findings.sort(key=lambda f: (-SEVERITY_RANK.get(f.severity, 0), f.line, f.rule))
    return findings


def infer_kind(path: pathlib.Path) -> Optional[str]:
    ext = path.suffix.lower()
    if ext in PUBLIC_CSS_EXTS:
        return "css"
    if ext in PUBLIC_UI_EXTS:
        return "ui"
    if ext in PUBLIC_TEXT_EXTS:
        return "text"
    return None


def should_skip_path(path: pathlib.Path) -> bool:
    parts_lower = {p.lower() for p in path.parts}
    if parts_lower & SKIP_DIR_PARTS:
        return True
    # Never self-flag the slop-check skill files or internal agent config
    p_str = str(path).replace("\\", "/").lower()
    if (
        "/.agents/skills/slop-check/" in p_str
        or "/.agents/rules/" in p_str
        or "/.gemini/config/" in p_str
        or "/.gemini/sandbox/" in p_str
        or "/.system_generated/" in p_str
    ):
        return True
    if path.name.lower() in {"agents.md", "gemini.md", "claude.md", "skill.md", "changelog.md"}:
        return True
    return False


def iter_target_files(paths: Sequence[str]) -> Iterable[pathlib.Path]:
    for raw in paths:
        p = pathlib.Path(raw)
        if p.is_file():
            if infer_kind(p) and not should_skip_path(p):
                yield p
        elif p.is_dir():
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIR_PARTS]
                for fn in files:
                    fp = pathlib.Path(root) / fn
                    if infer_kind(fp) and not should_skip_path(fp):
                        yield fp


def run_hook_mode() -> int:
    """Antigravity PostToolUse hook contract: read JSON stdin, emit {} or {overwriteResult}."""
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            print("{}")
            return 0
        payload = json.loads(raw)
    except Exception:
        print("{}")
        return 0

    tool_call = payload.get("toolCall") or {}
    args = tool_call.get("args") or {}
    target_path = args.get("Path") or args.get("path") or ""
    if not target_path:
        print("{}")
        return 0

    p = pathlib.Path(target_path)
    kind = infer_kind(p)
    if not kind or should_skip_path(p) or not p.is_file():
        print("{}")
        return 0

    try:
        content = p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        print("{}")
        return 0

    findings = analyze_content(content, kind, file_label=p.name)
    actionable = [f for f in findings if f.severity in ("warn", "error")]
    if not actionable:
        print("{}")
        return 0

    lines = [
        f"Saved {p}.",
        f"[slop-check] Found {len(actionable)} quality issue(s) to fix before shipping:",
    ]
    for f in actionable[:10]:
        lines.append(f"- {f.format_short()}")
    if len(actionable) > 10:
        lines.append(f"- ... and {len(actionable) - 10} more. Run check_slop.py on {p} for the full list.")
    print(json.dumps({"overwriteResult": "\n".join(lines)}))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Check public-facing text and UI for AI slop patterns.")
    parser.add_argument("paths", nargs="*", help="Files or directories to check.")
    parser.add_argument("--stdin", action="store_true", help="Read content from stdin.")
    parser.add_argument("--kind", choices=["text", "ui", "css"], default="text", help="Input type for --stdin.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on warn or error findings.")
    parser.add_argument("--hook", action="store_true", help="Run as Antigravity PostToolUse hook.")
    args = parser.parse_args(argv)

    if args.hook:
        return run_hook_mode()

    all_findings: List[Finding] = []
    if args.stdin:
        content = sys.stdin.read()
        all_findings.extend(analyze_content(content, args.kind, file_label="<stdin>"))
    elif args.paths:
        for fp in iter_target_files(args.paths):
            kind = infer_kind(fp)
            if not kind:
                continue
            content = fp.read_text(encoding="utf-8", errors="ignore")
            all_findings.extend(analyze_content(content, kind, file_label=str(fp)))
    else:
        parser.print_help()
        return 0

    if args.json:
        print(json.dumps([asdict(f) for f in all_findings], indent=2))
    else:
        if not all_findings:
            print("slop-check: PASS (0 findings)")
        else:
            errors = sum(1 for f in all_findings if f.severity == "error")
            warns = sum(1 for f in all_findings if f.severity == "warn")
            infos = sum(1 for f in all_findings if f.severity == "info")
            print(f"slop-check: {errors} error(s), {warns} warn(s), {infos} info")
            current_file = None
            for f in all_findings:
                if f.file != current_file:
                    current_file = f.file
                    print(f"\n{current_file}")
                print(f"  {f.format_short()}")

    if any(f.severity == "error" for f in all_findings):
        return 1
    if args.strict and any(f.severity == "warn" for f in all_findings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
