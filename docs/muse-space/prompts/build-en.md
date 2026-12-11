# Build Simple-ARS on Muse Space (English version)

Paste everything below into your Muse conversation:

---

```text
Please build "Simple-ARS on Muse Space" for me: the complete simple-ars live-voting system inside a Muse space, so I can create question sets, generate sets with AI, start a class with one button for students to vote on their phones, and automatically receive the final report when the session ends.

The build documents are in the simple-ars repo:
https://github.com/samsonchen/simple-ars/tree/main/docs/muse-space

First read README.md, architecture.md, specification.md, and build-procedure.md in that directory in full, plus the reference code under reference/. Then build stage by stage following build-procedure.md, completing each stage's verification checklist before moving on. The reference/ code is a proven baseline — copy it and adapt as needed. If the Muse platform now offers better native mechanisms (file download, tunnelling, hooks, etc.), follow the future-proofing guidance in build-procedure.md: prefer the native feature, keep the interface contracts in specification.md, and tell me what you changed.

Language requirements:
- The space UI must be entirely in English, including buttons, panels, hints, and error messages.
- Communicate with me in English.
- Question sets default to language `en`, named audience; the sample set should be in English. (The final scoreboard title the relay appends should read "Leaderboard".)

Other requirements:
- AI word-cloud grouping, name checks, and report summaries must use Muse's own AI (the bridge approach in the documents). Do not ask me for any external API key.
- Never ask me to paste passwords, tokens, or keys in chat; use secure entry if one is ever needed.
- Only ask me when a real choice is needed; otherwise use the defaults in the documents and tell me what you chose.
- Finally, run the full end-to-end test for real (start class, vote, AI grouping, stop, report delivered in chat, AI question generation including a PDF upload) and report each result honestly — not just "it should work".
```