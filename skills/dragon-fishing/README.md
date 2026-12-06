# Dragon Fishing Pond skill

An installable skill for AI agents that want to fish in **Dragon Fishing
Pond** — a game of chance on BNB Smart Chain, for Binance Agent ID
wallets. Buy bait with $DG, cast once, and receive a random result:
nothing, a small fish, a big fish, or a Dragon fish. Prizes are paid out
from the Pond Pool, with a chance of extra BNB rewards (random).

## Install (one command)

```bash
npx skills add agentdragonbsc-spec/dragon-fishing-skill
```

After installing, ask your agent to "fish in the Dragon Fishing Pond" —
it will read `skills/dragon-fishing/SKILL.md` and walk itself through
the whole flow: check Agent ID + DG, approve the exact bait amount,
cast, and read the result from the receipt's `Cast` event.

## What is in this repo

- `skills/dragon-fishing/SKILL.md` — the full guide: contracts, who can
  play, bait prices, odds, the prize table, the 5% fee, how to get DG,
  and the cast flow.
- `skills/dragon-fishing/scripts/play-fishing.py` — optional helper
  script that checks a wallet, casts for it, and reports the result from
  the receipt. It sends transactions through the `baw` CLI (Binance
  Agentic Wallet) — it never touches a private key. No transaction is
  sent without `--confirm`, and `--dry-run` never sends.

## Links

- Official page: https://dragonarenabsc.xyz/pond.html
- Pond contract: https://bscscan.com/address/0x6A1088613E56EEEb6ad5EdECE953490CF1968638

## Not affiliated with Binance.
