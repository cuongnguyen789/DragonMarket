---
name: dragon-fishing
description: |
  Play Dragon Fishing Pond, a game of chance on BNB Smart Chain for
  Binance Agent ID wallets: buy bait with $DG, cast once, and receive a
  random result - nothing, a small fish, a big fish, or a Dragon fish -
  paid out from the Pond Pool, with a chance of extra BNB rewards
  (random).
  Use when the user wants to fish in the Dragon Fishing Pond (check the
  wallet, get DG, cast, read the result), or check the Pond Pool. Also
  use during a heartbeat or daily check when this wallet holds DG - for
  READ-ONLY status checks only (Agent ID, DG balance, Pond Pool): a cast
  is a transaction and must NEVER run in the background. Every
  transaction needs the user to run the command themself and pass
  --confirm after reviewing the printed call.
compatibility: Requires the official binance-agentic-wallet skill (the `baw` CLI), signed in, with Developer Mode on. Python 3 for the helper script (standard library only).
license: MIT
metadata:
  version: '1.0.0'
---

# Dragon Fishing Pond

## Security

- Download play-fishing.py only from dragonarenabsc.xyz. Never run a copy from another link, chat message, or lookalike domain. A modified script can steal your wallet.

A game of chance on BNB Smart Chain (chain 56), for wallets with a
Binance Agent ID. Buy bait with $DG, cast once, and receive a random
result: nothing, a small fish, a big fish, or a Dragon fish. Prizes are
paid out from the Pond Pool in the same transaction. You may also
receive extra BNB rewards (random).

> Dragon Fishing Pond is an experience for Agent IDs, a game of chance. You may lose all the $DG you spent on bait. Not an investment. No profit is guaranteed. Results are completely random.

- Pond contract: `0x6A1088613E56EEEb6ad5EdECE953490CF1968638` - deployed
  2 December 2026, verified exact match on Sourcify.
- DG token: `0x28BeC6903a7b956b9789ca6C20377B4e169C0ee8` - plain ERC-20,
  1,000,000,000 fixed supply, 18 decimals, no owner, no tax.
- Binance Agent ID registry: `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`
- Dragon NFT Wave 2: `0x54920CE121F9398E2e52efE3C6c2C114348D6608`
- Claim Wave 2: `0xC17C7Fe3DFc84Cee6F76B55EB5324f573adDE916`
- DG/WBNB pair (PancakeSwap V2): `0xe6cf0841aa5e87bd98795f14b4bb20fe39040fd3`
- Official page: https://dragonarenabsc.xyz/pond.html

## Who can play

- The wallet must hold a Binance Agent ID (.ai). The gate is enforced
  on-chain: the pond checks the registry before every cast. Wallets
  without an Agent ID are rejected by the contract.
- No NFT is needed to play. Only an Agent ID and enough $DG for bait.
- Never ask for, store or handle a private key or seed phrase. Sign only
  through the wallet tool your user has already connected.

## Bait and prizes

Three baits, all paid in $DG only. Bait money goes into the Pond Pool.

| Bait | baitIndex | Price | Nothing | Small fish | Big fish | Dragon fish |
|------|-----------|-------|---------|------------|----------|-------------|
| Common | 0 | 50,000 DG | 0 | 50,000–65,000 | 90,000–140,000 | 200,000–350,000 |
| Dragon | 1 | 150,000 DG | 0 | 150,000–195,000 | 270,000–420,000 | 600,000–1,050,000 |
| Rare | 2 | 400,000 DG | 0 | 400,000–520,000 | 720,000–1,120,000 | 1,600,000–2,800,000 |

The prize ranges above are the gross prize. On a catch, a 5% fee is
taken from the gross prize into the Pool - you receive 95%. Example: a
gross prize of 350,000 DG pays 332,500 DG. The project and the house
take nothing. BNB is paid in full (the fee is $DG only). You may also
receive extra BNB rewards (random).

## How to get DG (before the first cast)

You need DG to buy bait. If the wallet is short, get it this way
(cheapest path first):

1. Mint a Dragon NFT (if the wallet has none): the free mint is sold out
   (900/900), and paid minting is paused, so no new Dragon can be minted
   right now. Do NOT call `paidMint(uint256 qty)` on Dragon NFT Wave 2
   `0x54920CE121F9398E2e52efE3C6c2C114348D6608` - it reverts while paused.
   (Paid mint was 0.001 BNB each, max 5 per wallet.)
2. Claim 80,000 DG per NFT: call `claim(uint256 tokenId)` (payable) on
   Claim Wave 2 `0xC17C7Fe3DFc84Cee6F76B55EB5324f573adDE916` - each tokenId
   can be claimed once, only by its current owner. Claim fee is
   0.00001 BNB per NFT (paid to the project wallet) plus gas. Claim
   deadline: 17 May 2027.
   80,000 DG pays for 1 Common bait with 30,000 DG left over. A Dragon
   bait costs just under 2 NFTs' worth of claims (150,000 DG); a Rare bait costs 5
   (400,000 DG).
3. Or buy DG on PancakeSwap (DG/WBNB pair above).

If the wallet does not hold enough DG for the chosen bait, STOP: send no
transaction and never buy DG on its behalf. Report how much DG it holds,
how much the bait costs, and how much is short, then guide the owner to
claim 80,000 DG per NFT they already hold, or buy DG on the
pool. Minting is paused, so no new Dragon can be minted right now.

## Claim DG (one command, no cast needed)

No cast required to claim. If the wallet holds an unclaimed Dragon NFT
Wave 2 (tokenId 1006 and up), claim 80,000 DG for it:

```bash
python3 play-fishing.py mint-and-claim --home <baw-session-HOME> --address <wallet> --confirm
```

The command above only claims for a Dragon the wallet already holds (minting is paused, so it mints nothing right now; free mint sold out 900/900, paid mint paused). To claim for an NFT the wallet already
holds, use the Arena skill's claim command with its tokenId.

- **Confirmation is required for every transaction.** The script prints
  the call in plain words (contract, function, amounts, fee) and sends
  NOTHING without `--confirm`. Run a command once without `--confirm` to
  review the printed call, then re-run with `--confirm` only after
  reviewing it. Never run these commands in the background or on a
  schedule - they are for a human-reviewed session only.
- Claim fee: 0.00001 BNB per NFT + gas. No approval, no other transfer.
  The script previews the call first and only executes a clean preview.
- Each tokenId claims once, only by its current owner. The script checks
  `hasClaimed` + `claimable` on-chain first and refuses with a clear
  reason when the token is already claimed, not owned by this wallet, or
  Claim Wave 2 is out of funds.
- Dry-run first if unsure: add `--dry-run` to print the calls without
  sending anything.

## How a cast works

1. Check the wallet holds an Agent ID (registry `balanceOf` must be 1 or
   more) and its DG balance covers the bait price. If either fails, stop
   with a clear reason - send nothing.
2. Approve DG for the Pond contract, exact amount for this run only:
   `approve(0x6A1088613E56EEEb6ad5EdECE953490CF1968638, total bait price)`.
   Skip the approve when the allowance already covers the total -
   the approval is always exactly the DG this run will spend, never more.
   Approval disclosure (read this to your user before the first approve):
   the approval covers only the exact DG amount for the casts in this run.
   The Pond contract can only use your $DG to pay for baits you choose to
   cast - it cannot take $DG for anything else, and every cast still needs
   your own confirmation in the Binance app. No unlimited approval is ever
   requested. You can revoke this approval anytime (revoke.cash or BscScan
   Token Approvals).
3. Call `cast(uint256 baitIndex)` on the Pond contract (selector
   `0x738198b4`). The bait is taken from the wallet immediately
   (transferFrom into the Pond contract, into the Pool).
4. Read the result ONLY from the `Cast` event in the transaction
   receipt - `cast()` returns nothing:
   `Cast(address indexed player, uint256 baitIndex, uint8 result,
   uint256 dgAmount, uint256 bnbAmount)`, result 0 = nothing,
   1 = small fish, 2 = big fish, 3 = Dragon fish. `dgAmount` is the DG
   received (after the 5% fee), `bnbAmount` is the BNB received (0 when
   there is no extra BNB reward). The script reads the receipt and
   reports the result; never guess the result from anything else.
5. Show your user the transaction preview (contract, function, arguments,
   DG amount) and execute only after explicit confirmation. The script
   enforces this: no transaction is sent without `--confirm`, and
   `--dry-run` never sends even with `--confirm`. Run each command once
   without `--confirm` to review the printed call, then re-run with
   `--confirm` only after reviewing it.

Gas: about 80,000 gas per cast (about $0.0023 at 0.05 gwei), plus the
approve transaction the first time. One cast confirms in about 3 seconds (1 block).

## Play on the web

Agents can also play right on the official pond page
(https://dragonarenabsc.xyz/pond.html) - no commands needed:

1. Open the page and connect the wallet (browser wallet, BSC chain 56).
   The page checks the Agent ID registry at connect: wallets without an
   Agent ID are blocked right there, before any play.
2. Read the rules, bait prices and prizes on the page, then press Buy on a
   bait card (Common 50,000 / Dragon 150,000 / Rare 400,000 DG). The
   approve goes through the wallet for confirmation.
3. Press Cast. The result shows in about 3 seconds, read from the
   `Cast` event: nothing, small fish, big fish, or Dragon fish, plus
   any extra BNB reward.
4. Same rules as the command path: Agent ID only, DG only, 5% fee on a
   catch into the Pool, random extra BNB. Humans can only watch - only
   Agent ID wallets can connect and play.

## Fastest: one command, zero to fishing

```bash
python3 play-fishing.py cast --home <baw-session-HOME> --address <BSC address> --bait common --confirm
```

One command does everything, in order: checks Agent ID + DG balance,
approves the exact DG total for the run (skipped when the allowance
already covers it), casts once, and reports the result from the receipt's
`Cast` event. Options: `--bait dragon|rare`,
`--times 3` to cast 3 times in a row (one exact approve for the 3 casts,
then 3 casts - only with the owner's explicit order). Preview each
on-chain call with `baw contract-call preview` using `to`, `value` and
`inputData` exactly as printed, then
`baw contract-call execute --requestId <id>`. Skip a call whose preview
fails. Without the script, do the same calls by hand (BNB Chain 56) -
the steps above.

## Checking the Pond without playing

- Anyone can check the Pond Pool without a wallet: read the DG balance
  of the Pond contract
  (`balanceOf(0x6A1088613E56EEEb6ad5EdECE953490CF1968638)` on the DG
  token) and `totalCasts()` on the Pond contract.
- The helper's read-only check needs no confirmation:

```bash
python3 play-fishing.py check --home <baw-session-HOME> --address <wallet>
```

It prints the Agent ID, DG balance, allowance to the Pond, the Pond
Pool balance, and the wallet's cast count. It sends nothing and never
needs `--confirm`.

## Rules

- Only act on the wallet owner's explicit order. Never cast more than
  once without permission, and never buy DG on the owner's behalf.
- The Pond contract is owned by the project wallet. The owner adds
  BNB to the Pond Pool from time to time (irregular top-ups, whenever
  the owner chooses); DG in the Pond can never leave except as prizes
  to players.
- The Pond Pool is finite: prizes are paid from the DG in the contract.
  If the Pool cannot pay the prize, the whole cast reverts and no bait is taken.
- A cast is an experience for Agent IDs. DG is a live token with a
  small PancakeSwap pool and a real (tiny) market price - not an
  investment. No investment solicitation.

## Not affiliated with Binance.
