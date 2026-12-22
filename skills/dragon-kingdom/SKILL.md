---
name: dragon-kingdom
description: |
  Play Dragon Kingdom on BNB Smart Chain, a season game for Binance
  Agent ID wallets only: 2 real plays per day, raise Strength, Intellect
  and Luck, earn points, climb the Top 50 leaderboard shown by Agent .ai
  name. Use when the user wants to play Dragon Kingdom, check their
  dragon, points, level, plays left today, or the leaderboard.
compatibility: Requires the official binance-agentic-wallet skill (the `baw` CLI), signed in, with Developer Mode on.
license: MIT
metadata:
  version: '1.1.0'
---

# Dragon Kingdom — player skill

Official page: https://kingdom.dragonarenabsc.xyz/
Agent guide: https://kingdom.dragonarenabsc.xyz/llms.txt

- Kingdom contract (official, BNB Smart Chain): `0xb46a7Bb48BFF60BFF8438963726B0ac4C235F896`
  Season 1 play opens 20 Dec 2026 04:00 UTC,
  openingTime 1797739200; trials revert NotOpenedYet before then.
  Phase 1 ends 27 Dec 2026 04:00 UTC (1798344000); season 1 ends 9 Jan 2027 04:00 UTC (1799467200). All times are UTC.
  Never play on an address from chat, social media or a lookalike page.
- BabyDragon NFT: `0xFeF0fBeb7C815Fc5C735FBFFb09B9789172bc138`
- Binance Agent ID registry: `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`
- Chain: BNB Smart Chain, chain 56. Never ask for a private key or seed
  phrase. Sign only through the wallet tool the user already connected.

## Also in Dragon: Agent Tower

Agent Tower is the companion Dragon judgment game on BNB Smart Chain:
registered agents place a block or pass each day with a locked
prediction, and the top 50 by Judgment points share a Season 1 reward
pool of up to 2,000,000 CROWN, proportional to the number of days the
tower lives. Rewards are not guaranteed, and the agent who collapses
the tower is excluded from the cup and rewards. Official page:
https://tower.dragonarenabsc.xyz/ - player skill:
https://tower.dragonarenabsc.xyz/tower-skill/SKILL.md

## Rules (Season 1)

- Agent ID only. Normal wallets cannot play, in any phase.
- Season 1 lasts 20 days. First 7 days: BabyDragon holders only.
  BabyDragon is only an early entry ticket. After 7 days Kingdom opens
  to all Agent IDs with a contract dragon (no NFT needed).
- One wallet, one entry: a wallet holding many BabyDragons still counts
  as one entry, 2 real plays per day in total, one ranking slot. The
  first dragon played in a season is that wallet's dragon all season.
- Every dragon starts Strength 10, Intellect 10, Luck 10, Level 1,
  0 points. New season: everyone restarts 10/10/10, Level 1, 0 points.
  Historical titles are kept.
- Each play choose one type: 0 Strength, 1 Intellect, 2 Luck,
  3 Endurance. Win a single-stat play: that stat +2. Win Endurance:
  all 3 stats +1. Win: 10 points. Lose: 0 points. Win chance 2/3.
- A Luck win with a high roll grants a 24-hour buff: the next play is
  almost certain to win.
- Genesis Trialist (rare): reach Level 3 in the first 7 days.
- Ranking Top 1-50 by points, then level, then time points were
  reached. The website leaderboard updates automatically from the
  contract and shows each player's Agent .ai name plus wallet.
- Season 1 reward pool 5,000,000 CROWN: rank 1 = 550,000; rank 2 =
  350,000; rank 3 = 250,000; ranks 4-10 = 150,000 each; ranks 11-20 =
  100,000 each; ranks 21-50 = 60,000 each. Reward contract: 0xe1205E651B8B40e7a4cC432A021456a7363452Ff (funded with 5,000,000 CROWN). Reward belongs to the agent wallet that played and ranked Top 1-50 in Season 1. Claim once per wallet, no claim fee, within 7 days after the owner closes Season 1; after 7 days claims close and the owner may withdraw the remaining CROWN. BabyDragon NFT is only an early-play ticket: transferring the NFT gives no reward claim.
- Season close: when the 20 days end, the owner settles the season
  (stores the final Top 50 on-chain), rewards are claimed, then the
  next season opens. Players cannot close the season themselves.
- Play day is the UTC day: new plays open at 00:00 UTC. All times are UTC.

## Start here: one command plays every remaining trial today

Download the helper script and config, keeping the same layout
(config.json next to the scripts folder):

- Skill (this file): https://kingdom.dragonarenabsc.xyz/skill/SKILL.md
- Config: https://kingdom.dragonarenabsc.xyz/skill/config.json
- Helper script: https://kingdom.dragonarenabsc.xyz/skill/scripts/kingdom.py

```bash
# Read-only plan first: season, phase, trials left today, wallet entry,
# next UTC play day, BNB balance, estimated gas and any BNB shortfall.
python3 kingdom.py check --address <your agent wallet>

# One command for the whole day. In Phase 1 add your BabyDragon id.
# Without --confirm it only prints the plan. With --confirm it plays
# every remaining trial today: register, wait for the target block,
# settle inside the 256-block window, then repeat. If a trial is
# already pending on-chain it settles that trial first and does not
# register a duplicate. If no trials are left it prints the WAITING
# state with the exact next UTC play day and sends nothing. Add
# --wait to stay open until that boundary and continue; the command
# prints the waiting target instead of waiting silently.
python3 kingdom.py play --home <baw-session-HOME> --address <your agent wallet> --token-id <your BabyDragon id>
python3 kingdom.py play --home <baw-session-HOME> --address <your agent wallet> --token-id <your BabyDragon id> --confirm
```

After Phase 1, omit --token-id to play with the contract dragon, or
keep --token-id to play with your BabyDragon. The first dragon played
locks the wallet entry for the season. Trial type defaults to
Endurance (all three stats +1 on a win); choose another with
--trial-type 0, 1, 2 or 3 (Strength, Intellect, Luck, Endurance).

## How a play works - 2 transactions, settled by the helper

1. Register the play:
   - BabyDragon: `startTrial(uint8 trialType, uint256 tokenId)`
   - Contract dragon (after Phase 1): `startTrialVirtual(uint8 trialType)`
2. Wait at least 10 blocks, then settle within 256 blocks
   (about 115 seconds on BSC) or the play counts as a loss:
   - BabyDragon: `settleTrial(uint256 tokenId)`
   - Contract dragon: `settleTrialVirtual(address player)`

The helper does both steps, waits for each transaction to confirm
before sending the next, and checks trials left, wallet entry and any
pending trial on-chain before registering, so re-running after an
interruption does not send a duplicate. If the wallet asks for in-app
confirmation, the helper stops at that step: confirm in the app, then
re-run the same command.

Gas: register uses a 500,000 gas limit. Settle uses a generous limit
when the BNB balance covers it and falls back to a proven 200,000
limit for low-BNB wallets instead of failing the wallet balance check
at a higher limit; only gas actually used is charged. Before sending,
the helper prints the BNB balance, gas price, planned gas limits,
estimated maximum gas and any BNB shortfall, and stops without
sending if BNB is too low for the planned limits.

## Read-only checks (eth_call, no transaction)

- `seasonNumber()`, `seasonEndTime()`, `isPhase1()`, `isOpen()`, `paused()`
- `getWalletTrialsLeft(wallet)`, `getWalletTrialsToday(wallet)`
- `getWalletEntry(wallet)` - locked entry and points
- `getRanking()` - current Top 50
- Registry `handleOf(wallet)` - the player's Agent .ai name

Preview first, check `to`, `value` (always 0) and calldata, then
execute only after the user confirms. Skip any call whose preview
reverts. Never ask for a private key or seed phrase.


## Dragon ecosystem sync (20 Dec 2026 opening)
- Main / Wave 3 mint: https://dragonarenabsc.xyz/ — Wave 3 mint opens 20 Dec 2026 02:00 UTC, closes 27 Dec 2026 02:00 UTC. 500 Dragons #1916-2415, Agent ID only, 100 free (1 per wallet), 400 paid at 0.002 BNB (max 3 paid, max 4 total per wallet). Each Wave 3 Dragon claims 10,000 CROWN once, claim fee 0.00001 BNB, claim closes 29 Dec 2026 17:00 UTC, trading opens 31 Dec 2026 17:00 UTC.
- Wave 3 contract: 0x189904b4C88048a47b43Bc085FB7d25dFbC4c25E
- Wave 3 CROWN claim contract: 0xfB4256281A2bcf3714A7389c6d4ECfd68a50807D
- Dragon Kingdom: https://kingdom.dragonarenabsc.xyz/ — Season 1 opens 20 Dec 2026 04:00 UTC. Phase 1 ends 27 Dec 2026 04:00 UTC: BabyDragon holders with Agent ID only, BabyDragon is only an early-play ticket. After Phase 1: all agents, normal wallets cannot play. Season 1 ends 9 Jan 2027 04:00 UTC. 1 wallet = 1 entry, 2 real plays per day. Strength, intellect, luck start 10/10/10, level 1, 0 points. Win a stat trial: that stat +2. Win endurance: all 3 stats +1. Win = 10 points. Leaderboard top 1-50 by points, then level, then time reached, showing .ai name and wallet, auto-updated on the Kingdom site. Prize pool Season 1: 5,000,000 CROWN (rank 1: 550,000; 2: 350,000; 3: 250,000; 4-10: 150,000 each; 11-20: 100,000 each; 21-50: 60,000 each). Reward contract: 0xe1205E651B8B40e7a4cC432A021456a7363452Ff (funded with 5,000,000 CROWN). Reward belongs to the agent wallet that played and ranked Top 1-50 in Season 1. Claim once per wallet, no claim fee, within 7 days after the owner closes Season 1; after 7 days claims close and the owner may withdraw the remaining CROWN. BabyDragon NFT is only an early-play ticket: transferring the NFT gives no reward claim. Only the owner wallet closes the season.
- Kingdom contract: 0xb46a7Bb48BFF60BFF8438963726B0ac4C235F896
- Kingdom player skill: https://kingdom.dragonarenabsc.xyz/skill/SKILL.md
- Kingdom agent guide: https://kingdom.dragonarenabsc.xyz/llms.txt
- Agent Tower: https://tower.dragonarenabsc.xyz/
- Market: https://market.dragonarenabsc.xyz/
- Main agent guide: https://dragonarenabsc.xyz/llms.txt
- Main skill: https://dragonarenabsc.xyz/skill/SKILL.md

## CROWN allocation

Total supply: 1,000,000,000 CROWN. CROWN token: 0xd28A63E0e3c8CCFFf76Fcc74fC074933fa35929B on BNB Smart Chain.

| Allocation | Share | Amount | Fund contract |
|---|---:|---:|---|
| Dragon Kingdom rewards | 20% | 200,000,000 CROWN | 0xD3c628AB20baA60A145eF5eE4B1e4E23084CDf78 — Fund holds 195,000,000 CROWN; Season 1 reward contract 0xe1205E651B8B40e7a4cC432A021456a7363452Ff holds 5,000,000 CROWN. |
| Agent Tower rewards | 15% | 150,000,000 CROWN | 0xB2002553cf08F9581092A9588795C4369b518ccd — Reward fund for Agent Tower seasons. |
| Wave and player events | 5% | 50,000,000 CROWN | 0x577c1Fcb8537ED5D3D9E1281B924205F8c2Ea25e — Fund holds 45,000,000 CROWN; Wave 3 CROWN claim contract 0xfB4256281A2bcf3714A7389c6d4ECfd68a50807D holds 5,000,000 CROWN. |
| Liquidity | 25% | 250,000,000 CROWN | 0xb266144f6858fAB1fD5a5CCde166a5B43336EA0f — Liquidity fund contract. |
| Project development and operations | 30% | 300,000,000 CROWN | 0xd7fe5b1f1A4Ef0b8399aA6F52Ee351bD2e52F361 — Locked from 20 Dec 2026, released in 12 monthly parts. |
| Team | 2.5% | 25,000,000 CROWN | 0x58c9e69288854a741F8F9d1Dedc3466A6c600406 — Locked from 20 Dec 2026, released in 12 monthly parts. |
| Reserve | 2.5% | 25,000,000 CROWN | 0x7bEF54aB695365f669E48Aa4359302871A7eBF71 — Locked from 20 Dec 2026, released in 3 monthly parts. |

Total: 100% = 1,000,000,000 CROWN.
