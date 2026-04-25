# oracle-bot

> A tiny retry loop that claims an Oracle Cloud **Ampere A1.Flex** instance the second capacity opens in your region — plus an optional Telegram bot that pings you when it lands.

If you're here, you probably know the feeling: you sign up for Oracle's Always Free tier for that glorious **4 OCPU / 24 GB ARM VM**, you click *Create Instance*, and Oracle says:

> `Out of host capacity.`

You try again in 10 minutes. Same thing. An hour later. Same thing. A day later. Same thing. You start refreshing the console at 3 AM like a cursed slot machine.

**This bot is for you.** It hammers the `oci compute instance launch` API at a polite interval, logs every attempt, stops the instant it succeeds, and (optionally) sends a Telegram notification with the public IP and the exact SSH command so you can log in from your phone.

It's ~60 lines of bash and ~100 lines of Python. No dependencies beyond the OCI CLI and the Python standard library. You own your data; nothing phones home.

---

## How it works

- `launch.sh` loops forever, calling `oci compute instance launch` every `SLEEP_SEC` seconds.
- On `Out of host capacity` it logs and retries.
- On hard errors (quota, auth, bad OCIDs) it **stops immediately** so you can fix them instead of burning API calls.
- On success it writes `SUCCESS.json` (the full instance payload from OCI) and exits cleanly.
- `watcher-bot.py` (optional) watches for `SUCCESS.json` and pings your Telegram the moment it appears. While waiting, you can DM it `/status` and it'll tell you how many attempts in.

That's the whole thing. No queues, no databases, no cron. Just a while-loop with good manners.

---

## Prerequisites

1. **An Oracle Cloud account.** Always Free works. If you've upgraded to Pay-As-You-Go, double-check that **4 OCPU / 24 GB of A1.Flex** is still inside the Always Free quota for your tenancy (it is, as of 2026), otherwise you'll be billed for the overage.
2. **The OCI CLI**, installed and authenticated:
   ```bash
   bash -c "$(curl -L https://raw.githubusercontent.com/oracle/oci-cli/master/scripts/install/install.sh)"
   oci setup config
   ```
   Verify with: `oci iam region-subscription list`
3. **A VCN with a public subnet** in the region where you want the instance. If you don't have one, the easiest path is OCI Console → Networking → Virtual Cloud Networks → *Start VCN Wizard* → "Create VCN with Internet Connectivity". Grab the public subnet's OCID afterward.
4. **An SSH keypair.** If you don't have one: `ssh-keygen -t ed25519`.
5. A machine to run the bot on. This can be a laptop, but Oracle capacity tends to open at unpredictable hours — a cheap always-on box (another free-tier micro VM, a Raspberry Pi, whatever) works better. Uses basically zero CPU and RAM.

---

## Setup

```bash
git clone https://github.com/<your-user>/oracle-bot.git
cd oracle-bot
cp config.env.example config.env
# Open config.env in your editor and fill in the 4 OCIDs + AD.
# Comments in the file explain where to find each one.
```

If you want the Telegram notifier:

```bash
cp tg.env.example tg.env
# Follow the comments in the file — takes about 2 minutes via @BotFather.
```

---

## Run it

Use `tmux` (or `screen`, or `systemd` if you're fancy) so it keeps running after you log out:

```bash
tmux new -s oracle-bot
./launch.sh
# Ctrl+b then d to detach. Come back with: tmux attach -t oracle-bot
```

If you set up Telegram, open a second pane/window and also run:

```bash
./watcher-bot.py
```

Then go to sleep. You'll wake up to a Telegram message like:

> 🎉 **CAPACITY SECURED**
>
> ✅ **GOT IT** — `Daedalus` is up
>
> Public IP: `xxx.xxx.xxx.xxx`
> SSH: `ssh -i ~/.ssh/id_ed25519 ubuntu@xxx.xxx.xxx.xxx`

---

## The log

Every attempt is timestamped and appended to `launch.log`:

```
[2026-04-24 14:27:38] === retry loop starting (interval=180s, shape=A1.Flex 4ocpu/24GB) ===
[2026-04-24 14:27:39] attempt #1
[2026-04-24 14:29:23] capacity unavailable (retrying)
...
[2026-04-24 17:21:35] attempt #38
[2026-04-24 17:21:59] SUCCESS — capacity secured
```

Tail it with `tail -f launch.log` if you like watching paint dry.

---

## Common errors and what they mean

| Message | What happened | Fix |
|---|---|---|
| `Out of host capacity` | Normal. Oracle just doesn't have free ARM capacity right now. | Nothing — keep waiting. |
| `LimitExceeded` / quota | You already have A1 resources eating the 4/24 quota, or your tenancy has a zero-quota hold. | Check Governance → Limits, Quotas, and Usage. Delete stale A1 instances. |
| `NotAuthorizedOrNotFound` | OCI CLI auth problem, or one of the OCIDs in `config.env` is wrong / from the wrong region. | Run `oci iam region-subscription list`. Confirm every OCID starts with your region slug. |
| `InvalidParameter: image` | The `IMAGE_ID` isn't compatible with A1.Flex (e.g. it's an x86 image). | Pick an `aarch64` image: `oci compute image list --compartment-id <TENANCY> --shape VM.Standard.A1.Flex`. |

The bot **hard-stops** on quota and auth errors so you don't DoS Oracle while misconfigured. It only retries on genuine capacity errors.

---

## Please don't tune `SLEEP_SEC` below 60

180 seconds is deliberate. A polite interval:

- Is more than fast enough — capacity windows last minutes, not seconds.
- Keeps you well clear of OCI's API rate limits.
- Means that when *many* people run this bot, Oracle isn't getting DDoSed by us collectively.

If everyone races to 10-second intervals, Oracle will add rate limits and the whole strategy stops working for everyone. Be cool.

---

## Stopping

When you've got your instance:

```bash
tmux kill-session -t oracle-bot
```

`launch.sh` also exits itself on success, so often you'll just have the watcher left to kill.

---

## FAQ

**Does this cost money?** No, if you stay inside Always Free (4 OCPU + 24 GB A1, 200 GB block storage total, 2 E2.1.Micro). The bot itself makes API calls, which are free. The config ships with the exact Always Free maxima for A1.Flex.

**Will I get banned?** Not for polite retries. Oracle has been publicly fine with the "keep trying for capacity" pattern for years. Rate-limit-slamming is what gets noticed.

**Why ARM?** Because 4 OCPU / 24 GB RAM for free is insane value. A comparable x86 instance would cost ~$50/month. The Ampere Altra chips are genuinely good — this is the most generous free tier in public cloud, full stop.

**Why is capacity so hard to get?** Because (a) it's an incredible deal so everyone wants one, and (b) Oracle dedicates finite hardware to Always Free. Some regions are easier than others — if you're stuck in a hot region for months, consider opening a second home region in a quieter one (Home Region is a one-time choice but you can *subscribe* to others).

**What if I want different specs?** Edit `config.env`. Just remember the Always Free cap is 4 OCPU + 24 GB *total* across all A1 instances in your tenancy.

---

## License

MIT. Go wild. If it helped you, a GitHub star is nice but not required.

---

*Hang in there. You'll get your VM.* 🏴‍☠️
