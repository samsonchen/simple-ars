# simple_ars — Tunnel Setup

How phones reach the server on your laptop. simple_ars has no server or domain of its own: phones use either a temporary Cloudflare address or an address on your own domain. Pick **one** mode.

| Mode | Command | Account / domain | URL | Use when |
|---|---|---|---|---|
| **Quick Tunnel** (default) | `uv run simple-ars q.yaml` | none | random `*.trycloudflare.com`, new on every start | almost always |
| **Your own public URL** | `uv run simple-ars q.yaml --public-url https://vote.example.com` | depends on the tunnel you run | stable | you want a short, typeable URL |
| **Same Wi-Fi only** | `uv run simple-ars q.yaml --no-tunnel` | none | `http://<laptop LAN IP>:8000` | testing at home |

## 1. Quick Tunnel (default)

### One-time install

```bash
brew install cloudflared                        # macOS
winget install --id Cloudflare.cloudflared -e   # Windows (then open a new terminal)
cloudflared --version                           # check it runs
```

Linux and other downloads: https://developers.cloudflare.com/tunnel/downloads/

No Cloudflare account and no login are needed.

### What the app does

1. Starts `cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8000`.
2. Reads the `https://….trycloudflare.com` URL that cloudflared prints.
3. Checks `<url>/healthz`, then puts the URL in every QR code and on the presenter screen.
4. If cloudflared dies, the app restarts it. **The URL changes**: the presenter screen and QR codes update automatically, but phones on the old URL must rescan.

### Known limits (from Cloudflare's docs)

- Meant for testing and demos, with no uptime guarantee.
- At most 200 HTTP requests waiting for a response at the same moment, per tunnel. Requests beyond that are refused (HTTP 429), not queued. Plenty for 100 phones polling every 2s.
- No Server-Sent Events. simple_ars uses polling, so this does not matter.
- Will not start if `~/.cloudflared/config.yaml` exists. Rename that file while presenting, or use mode 2.

## 2. Your own public URL (optional, later)

simple_ars does not care how the public URL is made. Start any tunnel that forwards `https://<your-host>` to `http://127.0.0.1:8000`, then run:

```bash
uv run simple-ars q.yaml --public-url https://vote.example.com
```

The app starts no tunnel of its own and checks `<public-url>/healthz` at startup.

### Option A: Cloudflare named tunnel (free, needs a domain on Cloudflare DNS)

A named tunnel needs the hostname to be in a Cloudflare DNS zone. On the free plan, that means the **whole domain** uses Cloudflare nameservers. Subdomain-only delegation is Enterprise only, and CNAME (partial) setup needs a paid plan.

Any domain works, bought anywhere and with any TLD, once its DNS is on Cloudflare: add it to a free Cloudflare account and switch its nameservers to Cloudflare's. Cloudflare provides the HTTPS certificate. A cheap second domain used only for this leaves your main domain untouched.

Choosing a domain:

- **A domain can be very cheap.** Some TLDs cost about USD 1 for the first year (for example `.site` at Namecheap, at the time of writing). The renewal price is usually much higher. Nothing in simple_ars is tied to the domain, so you can buy another cheap one next year instead of renewing: add it to Cloudflare, route the tunnel to it, and pass the new `--public-url`. Only addresses you printed or put on slides need changing.
- **Prefer a mainstream TLD** (`.com`, `.net`, `.org`, or a country one such as `.tw`). School, company and public Wi-Fi filters sometimes block the cheapest TLDs as a group, and then phones on the venue's Wi-Fi can't join. If you pick an unusual one, test it from a phone on the venue's network.
- **Add it to Cloudflare first**, before building anything on it. Cloudflare accepts almost any domain, but some TLDs may be restricted on the free plan.
- **Keep it renewed, or move before it lapses.** When the domain expires, the address stops working.

For a one-off talk, the Quick Tunnel is simpler. A domain makes sense if you present often or want a short address people can type.

Steps, once the domain is on Cloudflare:

```bash
cloudflared tunnel login                         # opens browser, pick the domain
cloudflared tunnel create simple-ars             # creates credentials JSON
cloudflared tunnel route dns simple-ars vote.example.com
cat > ~/.cloudflared/simple-ars.yml <<'EOF'
tunnel: simple-ars
credentials-file: /Users/<you>/.cloudflared/<tunnel-id>.json
ingress:
  - hostname: vote.example.com
    service: http://127.0.0.1:8000
  - service: http_status:404
EOF
cloudflared tunnel --config ~/.cloudflared/simple-ars.yml run simple-ars
# in another terminal:
uv run simple-ars q.yaml --public-url https://vote.example.com
```

Name the config `simple-ars.yml`, not `config.yaml`, so Quick Tunnel mode still works on the same machine.

#### Sharing one domain with a group

One domain can serve a whole group. Each person gets their own hostname, such as `alice.example.site` and `bob.example.site`, and their own tunnel. One person (the domain owner) sets it up in the Cloudflare dashboard (Zero Trust → Networks → Tunnels):

1. Create a tunnel for each person.
2. Give it a public hostname, for example `alice.example.site`, pointing to `http://127.0.0.1:8000`.
3. Send that person the tunnel's token.

Each person installs `cloudflared` and runs, with no Cloudflare account of their own:

```bash
cloudflared tunnel run --token <their token>
# in another terminal:
uv run simple-ars q.yaml --public-url https://alice.example.site
```

Things to know:

- **One tunnel per person.** If two laptops run the same tunnel at the same time, Cloudflare splits the phones' requests between them, and the votes end up split across two laptops.
- **The token is a password.** Anyone who has it can put their own laptop behind that hostname. Send it privately, never commit it to a repository. To take it back, the owner deletes that tunnel in the dashboard.
- **Everyone depends on the owner.** If the domain lapses or its DNS changes, every address stops working.

The Quick Tunnel needs none of this: any number of people can use it at the same time, each with their own random address.

### Option B: other tunnels

Anything that gives an HTTPS URL to the laptop works, for example Tailscale Funnel or a paid ngrok plan. Don't use **ngrok free**. It shows a warning page to every phone browser and caps you at 20,000 requests a month, which 100 phones polling every 2s use up in about 7 minutes.

## 3. Same Wi-Fi only (`--no-tunnel`)

The server listens on all interfaces, and the QR codes point to `http://<LAN IP>:8000`. Use it for home testing. On venue Wi-Fi, client isolation often blocks phone-to-laptop traffic, so don't rely on it at a talk.

## 4. Before every talk (10 minutes)

1. `claude -p "Reply OK" --model haiku` answers (you're logged in).
2. `uv run simple-ars questions/<talk>.yaml` and open the presenter URL on the projector.
3. Turn Wi-Fi **off** on your own phone and scan the first QR code over 4G/5G. Vote, Stop, Clear.
4. Check the presenter status line says the public URL is ready and AI is available.
5. Plug in the laptop's power and keep its lid open. simple_ars keeps the laptop awake on macOS (`caffeinate`) and Windows, but check the display won't sleep.
6. If the venue network is bad, tether the laptop to your phone. The tunnel only needs outbound internet.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `cloudflared: command not found` | macOS: `brew install cloudflared`. Windows: `winget install --id Cloudflare.cloudflared -e`, then open a new terminal. |
| Quick Tunnel error mentioning `config.yaml` | Rename `~/.cloudflared/config.yaml` while presenting |
| Phones get 502/530 | The tunnel is reconnecting. Wait 10s, and watch the presenter status line. If the URL changed, people must rescan. |
| Phones get 429 | More than 200 HTTP requests were waiting for a response at once. Not expected under 100 phones; use a named tunnel for bigger rooms. |
| QR scans open a LINE/Instagram in-app browser and votes fail | Make sure the localStorage fallback build is in (design-plan §7). Otherwise ask people to open in Safari or Chrome. |
