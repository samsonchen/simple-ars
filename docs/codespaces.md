# Run simple-ars in GitHub Codespaces

simple-ars needs a computer to run on. If you don't have one with you, GitHub can lend you one: a **codespace** is a Linux machine that GitHub runs for you and that you use from a web browser. You can create it and start simple-ars from a phone or tablet.

The presenter screen then opens in any browser: the projector computer at the venue, or a tablet connected to the projector. Phones join through the QR code, as usual.

## Read this first: the codespace stops by itself

A codespace stops after a time without **you typing in it** (the idle timeout, at most 240 minutes). Votes and the presenter screen don't count: they reach simple-ars through the tunnel, not through the codespace editor. In a test with a 10-minute timeout, the codespace stopped about 10 minutes after the last command, while a simulated phone was still polling every 2 seconds.

So:

- Set the idle timeout to the maximum before your first talk (below).
- Start simple-ars **shortly before the talk**. The whole talk must end within 240 minutes of the last time you typed in the codespace.
- For a long event, type anything in the codespace terminal during a break: that starts the 240 minutes again.

## What you need

- A GitHub account. Personal accounts get some free Codespaces use every month, and a talk uses one or two hours of it. How much is free: [GitHub's billing page](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces).
- A phone, tablet or any computer with a browser. On a phone, the browser's **desktop site** option makes the codespace editor easier to use.
- A Claude account, only if you want AI grouping of text answers or want Claude Code to do the setup. Polls and quizzes work without it.

## Before the first talk (once)

On GitHub, open **Settings → Codespaces → Default idle timeout** and set it to the maximum (240 minutes). It applies to codespaces you create after that.

## 1. Make your question file

Make it before you create the codespace, with the [make-ars-questions skill](user-manual.md#2-write-your-question-file) on claude.ai or in the Claude app, or by hand. You will paste it into the codespace in step 3. You can also start with a sample, such as `questions/sample.yaml`.

## 2. Create the codespace

1. Open https://github.com/samsonchen/simple-ars (or your fork of it).
2. Tap **Code → Codespaces → Create codespace on main**.
3. Wait a minute or two. The editor opens with a terminal at the bottom.

You don't need to own the repo or fork it. The codespace belongs to your account.

## 3. Start simple-ars

In the editor, make a new file `questions/my-talk.yaml` and paste your question file into it. Then paste this into the terminal (change `my-talk.yaml` if your file has another name):

```bash
sudo apt-get update -qq && sudo apt-get install -y -qq tmux
curl -LsSf https://astral.sh/uv/install.sh | sh
mkdir -p ~/.local/bin && curl -fsL -o ~/.local/bin/cloudflared \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \
  && chmod +x ~/.local/bin/cloudflared
export PATH="$HOME/.local/bin:$PATH"
tmux new -s ars
```

The last line opens a tmux session. In it, run:

```bash
uv run simple-ars questions/my-talk.yaml --no-browser --new-session
```

The codespace doesn't come with tmux, uv or cloudflared; the first lines install them (about a minute). simple-ars runs inside tmux, so it keeps running when you close the browser tab, and if it stops with an error, the message stays on screen. After 10 to 30 seconds it prints the `Presenter Remote` and `Audience` links.

Test before the talk: open `Audience` on your phone with Wi-Fi turned off (mobile data), and send a test vote.

### AI grouping, or letting Claude Code do the setup

To group text answers with AI, Claude Code must be logged in inside the codespace before you start simple-ars:

```bash
curl -fsSL https://claude.ai/install.sh | bash
claude
```

Follow the login steps. You can then also ask Claude Code to do step 3 for you: "Install tmux, uv and cloudflared and start simple-ars as in docs/codespaces.md, with questions/my-talk.yaml. Show me the Presenter Remote and Audience links." It has to run simple-ars outside its sandbox, because the Cloudflare tunnel needs the network.

Claude Code on the web (claude.ai/code, or Code in the Claude app) **can't** create or connect to a codespace for you: its network only reaches the repository the session is for. It can still write your question file and push it to a branch of your fork; then pick that branch when you create the codespace in step 2.

## 4. Present

1. Open the `Presenter Remote` link on the computer or tablet connected to the projector, and make it full screen.
2. Phones scan the QR code on that screen, as with any simple-ars run.

**Keep the `Presenter Remote` link private.** Anyone who has it controls the screen.

To get back to the terminal later, open https://github.com/codespaces, tap your codespace, and run `tmux attach -t ars` in the terminal.

## 5. After the talk

1. In the terminal, `tmux attach -t ars`, then press Ctrl-C to stop simple-ars. It saves the results in `runs/<date-time>/` (user manual, section 6) and asks whether to make a PDF report.
2. Download the results: in the editor's file list, right-click the `runs/<date-time>` folder and choose **Download**.
3. On https://github.com/codespaces, **delete** the codespace. This also removes the answers and your Claude login from GitHub's machine. A stopped codespace still uses your free storage.

## Limits

- The idle timeout above. If the codespace stops, the tunnel stops too, the presenter screen shows "Server not responding…" and phones show "Reconnecting…".
- If you restart the codespace, start simple-ars again with `--resume-last` instead of `--new-session`. The Quick Tunnel then gets a new address, so phones have to scan the new QR code.
- The answers stay on GitHub's machine until you delete the codespace. If there are rules about where your audience's answers may be stored, check them first.
- Every phone's traffic goes through the codespace in a GitHub data center (you can pick the region in your Codespaces settings). It adds a little delay, which polling hides well.

Tested on 2026-12-11: a 2-core codespace (Ubuntu 24.04), the Quick Tunnel, a vote sent through the public address, and the idle timeout. Not tested yet: Claude Code login inside a codespace, and downloading a folder from the browser editor on a phone.
