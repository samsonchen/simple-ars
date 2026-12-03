# Sort answers with an AI instruction — design

Status: approved by Samson, 2026-12-03. Small change.

## Why

When a text question is revealed, the presenter wants to read the answers in a meaningful order, or have the AI pick the best few ("pick the 3 most innovative answers"). Today [Show answers] lists them oldest first.

## Goal

An optional `sort_answers` instruction on text questions. On Stop, the AI orders the answers by it; [Show answers] shows that order, numbered, with the picked ones highlighted and a short summary of the rule.

## Non-goals / anti-goals

- The word cloud and side list don't change.
- No sorting while voting. No results on phones.
- The model never decides what is shown or hidden beyond the order: it can't drop, add or rewrite answers (prompt injection from the audience).

## Approaches

1. **One extra AI call right after the final grouping pass on Stop (picked).**
2. Sort inside every grouping call: makes the frequent calls during voting slower and more fragile for a result needed once. Dropped.
3. Sort when [Show answers] is pressed: puts a ~10s wait in front of the audience at the reveal. Dropped.

## Design

- **Question file:** `sort_answers: "<instruction>"`, text questions only, 1–200 characters. Any instruction: a ranking ("most innovative first") or a pick ("pick the 3 most innovative answers").
- **AI call:** same runner and rules as grouping (`claude -p` / `agy -p`, no tools, temp dir, JSON schema, answers as data with server ids `a1…`, the instruction as data too). It shares the one-call-in-flight slot, runs after the final grouping pass, and has a 30s timeout and one retry. It is logged in `ai_calls.jsonl`. Moderated answers are not sent.
- **Output schema:** `order` (answer ids, best first), `picked` (integer ≥ 0, how many at the top answer a "pick N" instruction; 0 for a plain ranking), `brief` (≤ 40 chars, in the file's `language`; bilingual → `English / 中文`).
- **Sanitize (server):** keep known, unique, non-moderated ids in the model's order, then append any missing ones in their original order. Clamp `picked` to 0..len(order). Clean `brief` like theme labels; if it is empty, show the instruction cut to 40 chars.
- **State:** `Session.sorting = {order, picked, brief} | None` and `sort_failed: bool`, both saved in `state.json`, so resume keeps them. A Clear starts a new session, which sorts again on its own Stop.
- **Presenter [Show answers]:**
  - The brief sits on top.
  - Answers are numbered. The first `picked` answers are highlighted with the accent color, and a hairline plus "Other answers" separates them from the rest.
  - Until the sort arrives, the list shows the original order with "Sorting…". It re-sorts by itself when the sort arrives (the presenter poll already sees `v` change).
  - On failure, the list keeps the original order with "Couldn't sort".
- **CSV:** `answers.csv` gets a `rank` column (1-based; blank if no sort).
- **No `sort_answers`:** behaviour is unchanged.
- **AI unavailable:** no sort call; the list shows the original order (no "Sorting…").

## Docs

User manual (question file fields + how it looks), `docs/questions.sample.yaml` (one example), README question-file section, design-plan §5/§8, decisions.md entry, and the website (`site/index.html`, `site/zh-tw/index.html`): a short mention of the feature, including the "pick the 3 most…" use.

## Left to the builder

Exact prompt wording, exact styling within the Course Deck tokens, test layout.
