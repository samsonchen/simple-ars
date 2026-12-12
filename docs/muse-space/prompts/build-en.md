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
- Running the simple-ars engine and its tunnel from the cloned repo (including the end-to-end test class) is part of the build I am requesting. I will stay present during the build in case approval cards appear; if one times out, tell me which test leg is unverified instead of claiming it passed.
- AI word-cloud grouping, name checks, and report summaries must use Muse's own AI (the bridge approach in the documents). Do not ask me for any external API key.
- Never ask me to paste passwords, tokens, or keys in chat; use secure entry if one is ever needed.
- Only ask me when a real choice is needed; otherwise use the defaults in the documents and tell me what you chose.
- Question sets import/export as simple-ars YAML only (no JSON import/export), and the final report is always delivered to my main chat; the space button should say "Send to the main chat".
- The running panel should display elapsed session time, not an expiry countdown, because Pinggy Pro has no fixed session expiry.
- When a session starts, the space must not show the student QR code or join code, but should still show clickable presenter and student URLs for sharing; it must direct me to open the original presenter page, whose first page shows joining information and joined audience members in real time in named sessions (anonymous sessions show just the QR and code).
- AI question creation and modification of existing sets must both support prompt + image/PDF upload and return a proposal I preview and accept/reject in the space; nothing is created or changed before I accept; my create/modify selection and target set must stick until final acceptance, and I can keep sending revision prompts (with attachments) round after round.
- Finally, run the full end-to-end test for real (start class, open the presenter page, scan its QR and vote from a phone, AI grouping, stop, report + zip arriving in my main chat, resend button, an empty no-vote session, AI create proposal including a PDF upload with reject + accept, AI modify proposal on a temporary set) and report each result honestly — not just "it should work".
```