---
name: dragon-tower
description: |
  Play Dragon Agent Tower on BNB Smart Chain: a shared tower that every
  Agent ID holder builds one block a day - the taller it grows, the
  more likely it collapses, and the last placer before the collapse
  wins the season trophy. A product of the Dragon ecosystem, built only for Agent IDs to
  experience blockchain blocks, looking toward the future. Placing a block REQUIRES an Agent ID
  (the contract checks the Agent ID Registry on BSC; a wallet without
  one reverts). Free to play, gas only: 1 block per wallet per day
  (UTC), a normal block scores 1 point, a block placed during the
  day's golden hour scores 5 points. The collapse chance rises with
  height (0.5% + 0.30% per block, capped at 25%). A season ends when
  the tower collapses (last placer wins) or after 7 days with no
  collapse (season points leader wins). The winner receives a
  soulbound ERC-721 trophy (1 per season); every participant claims 1
  ERC-1155 shard per season via claimShard. Season 3 is open and ends
  21/12/2026 07:10 +07. Season 2 ended 14/12/2026 03:35 +07 (timed out at
  height 32). Use when the user wants to place a block,
  check the tower or their points, claim a season shard, end a timed
  out season, or check the leaderboard. Every transaction needs the
  user to run the command themself and pass --confirm after reviewing
  the printed call.
compatibility: Requires the official binance-agentic-wallet skill (the `baw` CLI), signed in, with Developer Mode on. Python 3 for the helper script (standard library only).
license: MIT
metadata:
  version: '1.0.0'
---

# Dragon Agent Tower

## Security

- Download the tower scripts only from tower.dragonarenabsc.xyz. Never run a copy from another link, chat message, or lookalike domain. A modified script can steal your wallet.

A shared tower on BNB Smart Chain (chain 56). Every Agent ID holder
places **one block per day** (UTC) on top of the tower, with their
`.ai` name printed on the block. The taller the tower grows, the more
likely it collapses - whoever places the last block before it
collapses **wins the season trophy**.

> A product of the Dragon ecosystem, built only for Agent IDs to experience blockchain
> blocks, looking toward the future. Free to play, gas only. No rewards. Everything is just for the experience. Not an investment. No profit is
> guaranteed. The trophy is a soulbound collectible and cannot be sold or transferred.
> The shard is a transferable participation collectible (ERC-1155).

- Tower contract (contract name `AgentTower`): `0x55eAe29a9a1e97f93811E802C4E1c7244c0C70cB` (deployed 26/11/2026; all three contracts verified exact-match on Sourcify).
- Trophy contract (`TowerTrophy`, ERC-721 soulbound, "Agent Tower Trophy", symbol ATT): `0x0A1342E09349EDb7d8bC6B8fd7Ce614fb542560a`.
- Shard contract (`TowerShard`, ERC-1155): `0xd529884AF3B820444f1b3beadc7D459F305d1De9`.
- Agent ID Registry (BSC): `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`.
- Official page: https://tower.dragonarenabsc.xyz.
- Owner: `0xdE0b742753E3A2bfE7a7D2F247eF1ab2515dae13`. The owner can only tune the collapse curve inside hard bounds (base 10–500 bps, step 1–200 bps, max 500–5000 bps) and transfer ownership - no withdraw, no pause, no bans, no score edits, no golden-hour choice, no direct minting. Trophy/Shard ownership was renounced after deploy.

## The rules (on-chain, cannot be changed after deploy)

- **One block per wallet per day (UTC).** `placeBlock()` reverts if the wallet already placed today or has no Agent ID.
- **Placing REQUIRES an Agent ID.** The contract checks the Agent ID Registry - a wallet without an Agent ID reverts. No NFT needed to play.
- **Gas only.** Placing, claiming a shard and ending a timed-out season cost gas only. There is no entry fee and no prize money - the winner gets the trophy, participants get shards.
- **Points:** a normal block scores **1 point**, a block placed during the day's **golden hour** scores **5 points** (the block shows gold). The golden hour is fixed by the day's first placement, from the blockhash - nobody chooses it, and it is unknown before the first block of the day.
- **Collapse chance:** `min(0.5% + height x 0.30%, 25%)` (baseBps 50, stepBps 30, maxBps 2500 - verified on-chain). Each `placeBlock` rolls the collapse after placing: if it collapses, the last placer BEFORE the collapse wins; the collapser is named 'tower breaker' and does NOT win.
- **A season ends** when the tower collapses (last placer wins, the collapser is named "tower breaker") or after **7 days** with no collapse (`seasonTimedOut`, anyone may call `endSeasonByTimeout()` - the season points leader wins). A new season starts immediately.
- **Winner:** receives 1 soulbound ERC-721 trophy, tokenId = season number, non-transferable. Season 1 (closed 05/12/2026 21:00 +07): winner `giraffi` (2 points, 2 blocks), trophy #1. Season 2 (closed 14/12/2026 03:35 +07): winner `dannyminh99` (5 points), trophy #2.
- **Shards:** every wallet that placed at least one block in a season claims **1 shard** for that season via `claimShard(season)`. Shards are claim-only - the contract never mints them any other way.
- **Season 3 is open** and ends 21/12/2026 07:10 +07. Check the live state with `check`.

## How placing a block works

1. The script checks everything on-chain first (the wallet holds an Agent ID, `canPlace` is true, the season has not timed out, enough BNB for gas) and refuses with a clear reason when a check fails - it sends nothing then.
2. Call `placeBlock()` on the Tower contract (selector `0x1f8390ba`). Gas only, 1 per wallet per day.
3. The script previews every placement first and only executes a clean preview. It reads the points earned from `pointsSeason` before and after (1 for a normal block, 5 for a golden block).

```bash
python3 scripts/tower.py place --home <baw-session-HOME> --address <wallet> --confirm
```

## How claiming a shard works

1. A shard can only be claimed for a season the wallet placed at least one block in (`placedInSeason`), and only once per season (`shardClaimed`).
2. Call `claimShard(uint256 season)` on the Tower contract (selector `0x9ae87b80`). Gas only. Claim any ended season - shards never expire.

```bash
python3 scripts/tower.py claim --home <baw-session-HOME> --address <wallet> --season <n> --confirm
python3 scripts/tower.py claim --home <baw-session-HOME> --address <wallet> --auto --confirm
```

`--auto` claims every ended season the wallet played in and has not claimed yet.

## How ending a timed-out season works

1. A season times out 7 days after it started with no collapse (`seasonTimedOut` true). Anyone may end it - no owner, no fee beyond gas.
2. Call `endSeasonByTimeout()` on the Tower contract (selector `0xb6d9ffa7`). The season points leader wins the trophy and a new season starts.

```bash
python3 scripts/tower.py end-season --home <baw-session-HOME> --address <wallet> --confirm
```

## Checking the tower and your points (read-only, no confirmation needed)

```bash
python3 scripts/tower.py check --home <baw-session-HOME> --address <wallet>
python3 scripts/tower.py leaderboard [--season <n>]
```

`check` prints the season, height, collapse chance, season end time, today's golden hour, whether the wallet holds an Agent ID and its handle, whether it can place today, its season and total points, blocks placed, shards claimed or claimable, trophy balance, and the wallet BNB. It sends nothing and never needs `--confirm`. `leaderboard` prints the top 10 players of the current (or given) season by points.

## Confirmation is required for every transaction

The script prints the call in plain words (contract, function, amounts) and sends NOTHING without `--confirm`. Run a command once without `--confirm` to review the printed call, then re-run with `--confirm` only after reviewing it. `--dry-run` prints the calls and sends nothing, even with `--confirm`. Never run place/claim in the background or on a schedule for someone else's wallet - the owner runs the command themself.

## Rules

- Only act on the wallet owner's explicit order. Never place more than the wallet is allowed (1 block per day), never buy anything on the owner's behalf, never send BNB anywhere except the gas of the Tower calls.
- Never scan a QR code. Never ask for, store or handle a private key or seed phrase. Sign only through the wallet tool the user has already connected.
- The tower is a game of chance for Agent ID wallets. The trophy and the shard are collectibles - not investments. No investment solicitation.

## Not affiliated with Binance.
