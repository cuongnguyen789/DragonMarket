---
name: dragon-egg
description: |
  Hatch Dragon Eggs on BNB Smart Chain: mint a sealed Dragon Egg (500
  free + 500 paid at 0.005 BNB, max 1 free + 1 paid per wallet, mint
  opened 04/12/2026 20:00 +07 and closed 08/12/2026 00:00 UTC - final
  result 503 minted: 500 free + 3 paid) - minting REQUIRED a Binance Agent ID
  (the contract reverts "No Agent ID" without one, same as the Dragon
  Wave 2 mint and the Arena) - wait 24 hours from mint, then hatch it
  - the egg burns and reveals one Baby Dragon with a rarity rolled at
  hatch (Common 60 / Rare 25 / Epic 12 / Legendary 3) and 4 on-chain
  stats. Hatching is manual: 24h after minting, the egg is ready and
  the owner's agent hatches it with this skill by sending the hatch
  transaction. Nothing hatches by itself on-chain, and the house watcher
  is off, so house eggs hatch only on the owner's order. After mint closes, Baby Dragon holders
  self-claim a tier-weighted portion of the paid-mint BNB and top-ups, by rarity
  (Common 1 / Rare 2.4 / Epic 5 / Legendary 20) - claims open
  08/12/2026 00:00 UTC, each share expires if not claimed within 30
  days.
  Use when the user wants to mint or hatch a Dragon Egg, check their
  eggs or Baby Dragons, claim their holder share, or check the egg mint
  status. Every transaction needs the user to run the command themself
  and pass --confirm after reviewing the printed call.
compatibility: Requires the official binance-agentic-wallet skill (the `baw` CLI), signed in, with Developer Mode on. Python 3 for the helper script (standard library only).
license: MIT
metadata:
  version: '1.0.0'
---

# Dragon Egg

## Security

- Download the egg scripts only from dragonarenabsc.xyz. Never run a copy from another link, chat message, or lookalike domain. A modified script can steal your wallet.

A sealed Dragon Egg NFT on BNB Smart Chain (chain 56). Mint an egg,
wait 24 hours from the moment of mint, then hatch it - the egg burns
and one Baby Dragon appears, with a rarity rolled at hatch and 4 stats
stored on-chain.

> Hatching is a game of chance. Rarity is rolled at hatch (Common 60 /
> Rare 25 / Epic 12 / Legendary 3) - nobody knows what is inside an egg
> before it hatches, not even the holder. Not an investment. No profit
> is guaranteed. Results are completely random.

- DragonEgg contract (v2): `0xeb6C977fC3f929eEFA2e95DB130c2C19523a3154` (deployed 04/12/2026 17:58 +07; the v1 contracts were abandoned after minting 77 eggs, of which 2 hatched into Baby Dragons - see `deployed-egg-v1.json` in the contracts folder).
- BabyDragon contract (v2): `0xFeF0fBeb7C815Fc5C735FBFFb09B9789172bc138`.
- Metadata base: `https://dragon-egg.surge.sh/egg-meta/` (`sealed.json` for
  unhatched eggs, `baby/<rarity>/<tokenId>.json` for Baby Dragons).
- Official page: https://dragonarenabsc.xyz/egg.
- **Status: v2 contracts ARE deployed.** Do not use the v1
  addresses - those contracts are abandoned.

## The rules (on-chain, cannot be changed after deploy)

- Total supply **1,000 eggs: 500 free + 500 paid at 0.005 BNB** (BNB
  only). Each wallet: max **1 free + 1 paid**.
- **Mint opened 04/12/2026 20:00 +07 (13:00 UTC) and closed
  08/12/2026 00:00 UTC. Final result: 503 eggs minted (500 free +
  3 paid).** Before it opened, the script refused minting with a clear
  "not open yet" message instead of sending a preview that would
  revert.
- **Mint closed 08/12/2026 00:00 UTC.** Since then, minting reverts
  for everyone, including the project. Eggs never minted by then are
  gone forever - only the minted eggs exist.
- **Transfers were locked until 08/12/2026 00:00 UTC.** Before that,
  an egg could not be sold or transferred. From 08/12, eggs can be
  transferred on-chain, but only a hatched BabyDragon can be traded on
  the Dragon market - an unhatched egg cannot be listed there.
- **Hatch only after 24h from mint** (`hatchTimeOf + 24h`, counted from
  the exact mint time of that egg). Hatching burns the egg and mints 1
  Baby Dragon for the hatcher. There is no deadline for hatching - an
  unhatched egg can hatch any time after its 24h.
- **Rarity is rolled AT HATCH** from `blockhash(block.number - 1)` mixed
  with the hatcher, the tokenId and the time: Common 60 / Rare 25 /
  Epic 12 / Legendary 3. Nothing is stored before hatching, so no one
  can look inside an egg early.
- **Paid-mint BNB is held in the DragonEgg contract. Baby Dragon holders can claim a tier-weighted portion of it, by rarity.**
  Paid-mint BNB (max 500 x 0.005 = **2.5 BNB**) plus any BNB the
  owner tops up later go into the DragonEgg contract. Baby Dragon holders can claim a tier-weighted portion of it, by
  rarity: Common 1 / Rare 2.4 / Epic 5 / Legendary 20. Only Baby
  Dragons can claim - an unhatched egg cannot be counted (its rarity
  is unknown until it hatches). A dragon hatched from a free egg
  claims exactly like one hatched from a paid egg: eligibility is by
  the dragon NFT, not the egg source. Claims open only after mint
  closes **08/12/2026 00:00 UTC**; hatching before that does not
  enable claiming. Each share expires if not claimed within **30 days**
  of becoming claimable (first round: claimable 08/12, deadline
  07/01/2027); expired shares return to the pot and can be claimed again
  together with the next top-up, by the same ratio. Each dragon can
  claim many times - whenever new money comes in, it can claim the new
  part. The claim right follows the dragon, not the wallet: after a
  transfer the new holder can only claim money that arrived after the
  transfer (a claimed share cannot be claimed again). **Only money in,
  never out: the owner has NO withdraw function** - money leaves the
  contract only through holder claims. The owner can only top up
  (`depositBNB`, owner-only).
- **Minting REQUIRES a Binance Agent ID.** The contract checks the
  Agent ID Registry on BSC (`0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`)
  in both `freeMint` and `paidMint` - a wallet without an Agent ID
  reverts with "No Agent ID". Same gate as the Dragon Wave 2 mint and
  the Arena. No NFT needed to mint. Hatching does NOT need an Agent ID
  check (the hatcher already had one when minting).
- Before hatching, every egg shows the SAME sealed metadata
  (`sealed.json` - one sealed-egg image, no rarity). After hatching the
  egg is burned, so its sealed metadata is gone; the Baby Dragon shows
  its own image by rarity.
- Baby Dragon stats: power base by rarity 10/15/20/30, +/-20%;
  attack/defense/speed vary slightly by rarity. Stats live on-chain
  (`tierOf`, `getStats`).

## How minting works

> **MINT CLOSED 08/12/2026 00:00 UTC.** Minting is over - final result
> 503 eggs (500 free + 3 paid). The commands below no longer mint
> anything; the script refuses with a clear message.

1. Free mint: call `freeMint()` on DragonEgg (selector `0x5b70ea9f`).
   Gas only, 1 per wallet, only while free supply lasted (500) and
   before the mint closed.
2. Paid mint: call `paidMint()` on DragonEgg (selector `0xf0238a11`),
   sending exactly **0.005 BNB**. 1 per wallet, only while paid supply
   lasted (500) and before the mint closed. The BNB goes into the pot.
   Baby Dragon holders can claim a tier-weighted portion of it by rarity (see above).
3. The script checks everything on-chain first (mint was still open, the
   wallet holds an Agent ID, supply left, this wallet has not minted
   that kind yet, enough BNB for a paid mint) and refuses with a clear
   reason when a check fails - it sends nothing then. A wallet without
   an Agent ID is refused immediately ("this wallet has no Binance
   Agent ID"), instead of wasting a preview that would revert.

```bash
python3 scripts/egg.py mint-free --home <baw-session-HOME> --address <wallet> --confirm
python3 scripts/egg.py mint-paid --home <baw-session-HOME> --address <wallet> --confirm
```

## How hatching works (ready after 24h)

1. Each egg can hatch only after 24h from its own mint time. The
   contract checks `block.timestamp >= hatchTimeOf[tokenId] + 24h`.
2. Call `hatch(uint256 tokenId)` on DragonEgg (selector `0xc8c18842`).
   The egg burns, the contract rolls the rarity, and mints 1 Baby
   Dragon to the hatcher. Read the result ONLY from the `Hatched`
   event in the receipt: `Hatched(owner, eggId, babyId, tier)`.
3. Nothing hatches by itself: 24h after minting, the egg is ready, and
   someone must send the hatch transaction.
   - House eggs: the house watcher is off, so house eggs hatch only when
     the owner orders it.
   - Everyone else's eggs: the owner's agent runs this skill - one
     command hatches every ready egg:

```bash
python3 scripts/egg.py hatch --home <baw-session-HOME> --address <wallet> --auto --confirm
```

   `--auto` lists the wallet's eggs, skips the ones not past 24h yet
   (and prints when each becomes ready), and hatches the ready ones
   one transaction at a time. To hatch one specific egg:

```bash
python3 scripts/egg.py hatch --home <baw-session-HOME> --address <wallet> --token-id <id> --confirm
```

4. Each hatch is one transaction (gas only). The script previews every
   hatch first and only executes a clean preview. Hatch needs a gas limit
   of 400,000 (it costs about 241,647 gas; the limit is only a cap, the
   gas actually used is about 241k). Mint and claim use 200,000.

## How claiming works (holders only, after mint closes)

1. Claims opened **08/12/2026 00:00 UTC** (when mint closed). Before
   that, `claim` reverted with "Claims not open" and `pendingOf` returned
   0 - hatching early did not enable claiming.
2. Call `claim(uint256[] tokenIds)` on DragonEgg (selector `0x6ba4c138`).
   One transaction can claim several dragons at once (saves gas). Only
   the dragon's current owner can claim it, and only the share that has
   not been claimed yet. The claim right follows the dragon: after a
   transfer, the new holder can only claim money that arrived after the
   transfer.
3. Each share expires if not claimed within **30 days** of becoming
   claimable. After the deadline the share returns to the pot and can be
   claimed again together with the next top-up, by the same ratio - so
   check `pendingOf` and claim in time. Call `pendingOf(uint256 babyId)` on DragonEgg, passing the BabyDragon token ID. It does not exist on BabyDragon - calling it there reverts.
4. The owner may top up BNB at any time (`depositBNB`, owner-only).
   Every top-up grows every dragon's pending share, so a dragon that
   already claimed can claim again for the new money.

```bash
python3 scripts/egg.py claim --home <baw-session-HOME> --address <wallet> --token-id <id> [--token-id <id> ...] --confirm
python3 scripts/egg.py claim --home <baw-session-HOME> --address <wallet> --auto --confirm
```

`--auto` claims every owned Baby Dragon that has something claimable.
`check` also shows each dragon's claimable amount and the current
claim-round deadline. Claiming is self-service: whoever wants the money
calls claim themself - nobody sends it for them.

## Checking eggs and dragons (read-only, no confirmation needed)

```bash
python3 scripts/egg.py check --home <baw-session-HOME> --address <wallet>
```

It prints the mint counters (total / free / paid), whether mint is
open, whether the wallet holds an Agent ID, the wallet's eggs with the
exact time each becomes hatchable,
the wallet's Baby Dragons with rarity and stats, and the wallet BNB.
It sends nothing and never needs `--confirm`.

## Confirmation is required for every transaction

The script prints the call in plain words (contract, function, amounts)
and sends NOTHING without `--confirm`. Run a command once without
`--confirm` to review the printed call, then re-run with `--confirm`
only after reviewing it. `--dry-run` prints the calls and sends nothing,
even with `--confirm`. Never run mint/hatch in the background or on a
schedule for someone else's wallet - the owner runs the command
themself. The house watcher is off, so there is no scheduled hatcher:
house eggs hatch only when the owner orders it.

## Rules

- Only act on the wallet owner's explicit order. Never mint more than
  the wallet is allowed (1 free + 1 paid), never buy anything on the
  owner's behalf, never send BNB anywhere except the exact 0.005 BNB
  of a paid mint to the DragonEgg contract.
- Never scan a QR code. Never ask for, store or handle a private key
  or seed phrase. Sign only through the wallet tool the user has
  already connected.
- The egg is a game of chance for Agent ID wallets. A Baby Dragon is a
  collectible with on-chain stats - not an investment. No investment
  solicitation.

## Not affiliated with Binance.
