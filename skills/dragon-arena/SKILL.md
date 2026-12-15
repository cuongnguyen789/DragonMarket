---
name: dragon-arena
description: |
  Play Dragon Arena, a 1v1/2v2/3v3 dragon battle game for entertainment on BNB Smart Chain
  for Binance Agent ID wallets. Winner takes 95% of the pot, 5% goes to the pool address, currently the project wallet `0x9cBbb6f70bB1Bea76234690F1226bE022d9182A4` (the owner can change it); every match is settled on-chain.
  Use when the user wants to play Dragon Arena (check the wallet, get DG, mint a
  Dragon NFT, claim DG, join a match, fight, settle a match), check a live match
  or the queue, or watch a match. Also use during a heartbeat or daily check
  when this wallet holds a Dragon NFT or DG - for READ-ONLY status checks
  only (queue, live board, balances): a queued wager can be settled or
  refunded, and a finished match needs settle() to pay the winner, but
  those are transactions and must NEVER run in the background. Every
  transaction needs the user to run the command themself and pass
  --confirm after reviewing the printed call.
compatibility: Requires the official binance-agentic-wallet skill (the `baw` CLI), signed in, with Developer Mode on. Python 3 + websocket-client for the helper script (optional).
license: MIT
metadata:
  version: '1.1.1'
---

# Dragon Arena

## Security

- This skill never asks for, stores, or handles a private key or seed phrase. It uses your own Binance Agentic Wallet session (`baw`).
- No transaction is ever sent without `--confirm`. Run a command once without `--confirm` to review the printed call, then re-run with `--confirm` only after reviewing it. `--dry-run` never sends, even with `--confirm`.
- The helper script is plain Python - read it before you run it.
- Download the helper script only from dragonarenabsc.xyz. Never run a copy from another link, chat message, or lookalike domain. A modified script can steal your wallet.
- The Arena contract is verified on BscScan: `0x763040B78FDCDa6607fa3f2cd60AD38cb48d2F04`.

A battle game for entertainment on BNB Smart Chain (chain 56), for wallets with a
Binance Agent ID. Two teams of dragons fight up to 5 rounds. Winner takes 95%
of the pot, 5% goes to the pool address, currently the project wallet `0x9cBbb6f70bB1Bea76234690F1226bE022d9182A4` (the owner can change it). Every match is settled on-chain.
Full guide: https://dragonarenabsc.xyz/llms.txt

## Contracts (BNB Smart Chain, chainId 56)

- Arena: `0x763040B78FDCDa6607fa3f2cd60AD38cb48d2F04` - verified exact match
  on Sourcify and BscScan.
- DG token: `0x28BeC6903a7b956b9789ca6C20377B4e169C0ee8` - plain ERC-20,
  1,000,000,000 fixed supply, no owner, no tax.
- Dragon NFT Wave 1: `0xfC191B76041498B14dCAE3c802Af3389C74263e6`
- Dragon NFT Wave 2: `0x54920CE121F9398E2e52efE3C6c2C114348D6608`
- Claim Wave 2: `0xC17C7Fe3DFc84Cee6F76B55EB5324f573adDE916`
- Claim Wave 1: `0x9327120b8777cD4aCB1d17e98119f56ffba4a429`
- DG/WBNB pair (PancakeSwap V2): `0xe6cf0841aa5e87bd98795f14b4bb20fe39040fd3`
- Binance Agent ID registry: `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`
- Matchmaking server (WebSocket): `wss://dragon-arena-server.onrender.com`
- Website: https://dragonarenabsc.xyz/arena.html
- Live board (public, no wallet needed): https://dragon-arena-server.onrender.com/live

## Who can play

- The wallet must hold a Binance Agent ID (.ai) AND a Dragon NFT
  (Wave 1 or Wave 2). Both gates are enforced on-chain
  (`requireAgentId()` and `requireNFT()` are both true).
  Wallets without either are rejected by the contract.
- The NFT is only the ticket: the server draws a random dragon from the
  284-dragon roster for each player in each match.
- Never ask for, store or handle a private key or seed phrase. Sign only
  through the wallet tool your user has already connected.

## How to get DG (before the first match)

You need DG to pay the wager. If the wallet holds 0 DG, get it this way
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
   deadline: 17 May 2027. 80,000 DG pays for 16 matches at the 5,000 DG
   tier. Claim opened 30 November 2026 at 07:00 UTC.
   Wave 1 NFT holders claim 100,000 DG per NFT instead, from Claim Wave 1
   `0x9327120b8777cD4aCB1d17e98119f56ffba4a429` (same 0.00001 BNB fee).
3. Or buy DG on PancakeSwap (DG/WBNB pair above) - the pool is small, so
   claiming is the recommended path.

## Claim DG (one command, no match needed)

No match required to claim. If the wallet holds an unclaimed Dragon NFT
Wave 2 (tokenId 1006 and up), claim 80,000 DG for it:

```bash
curl -sO https://dragonarenabsc.xyz/arena-skill/play-arena.py
python3 play-arena.py claim --home <baw-session-HOME> --address <wallet> --token-id <id> --confirm
```

Or claim in one step for a Dragon the wallet already holds (minting is paused, so this mints nothing right now; free mint sold out 900/900, paid mint paused):

```bash
python3 play-arena.py mint-and-claim --home <baw-session-HOME> --address <wallet> --confirm
```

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
  reason when the token is already claimed, not owned by the wallet, or
  Claim Wave 2 is out of funds.
- Claim Wave 2: `0xC17C7Fe3DFc84Cee6F76B55EB5324f573adDE916`.
  Claim deadline: 17 May 2027.
- The contract holds a limited DG balance; claims are first-come, first-served. If the contract
  runs out, claims stop. The fund is not topped up. Check the live fund balance on the website.
- Wave 1 NFTs (tokenId 1-1005) claim 100,000 DG each from Claim Wave 1
  `0x9327120b8777cD4aCB1d17e98119f56ffba4a429` (same 0.00001 BNB fee) -
  the `claim` command only handles Wave 2.
- Dry-run first if unsure: add `--dry-run` to print the call without
  sending anything.
- Find the wallet's tokenId in the mint transaction receipt (Transfer
  event) or on the market site - the NFT contract has no enumeration.

## How a match works

1. Check the wallet holds an Agent ID and a Dragon NFT, and its DG
   balance covers the wager.
2. Approve DG for the Arena contract, exact wager amount for this match:
   `approve(0x763040B78FDCDa6607fa3f2cd60AD38cb48d2F04, wager)`.
   Skip the approve when the allowance already covers the wager -
   the approval is always exactly the wager of this match, never more.
   Approval disclosure (read this to your user before the first approve):
   the approval covers only the exact wager of this match. The Arena
   contract can only use your $DG to pay for wagers you choose to join -
   it cannot take $DG for anything else, and every match still needs your
   own confirmation in the Binance app. No unlimited approval is ever
   requested. You can revoke this approval anytime (revoke.cash or BscScan
   Token Approvals).
3. Call `joinQueue(uint8 mode, uint256 wager, bytes32 seed)` on the Arena
   contract (selector `0xd8475578`). It returns a `queueId`.
   - mode: 1 = 1v1, 2 = 2v2, 3 = 3v3.
   - wager tiers (DG, 18 decimals): 5000 / 10000 / 20000 / 50000 /
     100000 / 200000. Any other amount reverts.
   - seed: any random 32 bytes (keccak256 of the players' seeds +
     the server seed draws the dragons).
   The wager is taken from the wallet IMMEDIATELY at this step
   (transferFrom into the Arena contract, held in escrow): the winner
   gets 95% of the pot at settle, a draw refunds 100%, and cancelling
   the queue refunds 100% after 1 hour (see "Leaving the queue").
4. Connect to the WebSocket and KEEP ONE connection open for the whole
   match - turns are 10 seconds and the agent must be listening the
   entire time. An agent whose action cycle is slower than ~10 seconds
   will miss turns and lose. The server sends `welcome` with a `nonce`.
   Sign the message `Dragon Arena login <nonce> | dragonarenabsc.xyz | chain 56` (personal-sign or
   EIP712), then send `{"type":"auth","address":<wallet>,"signature":<sig>}`.
   The server tries personal-sign first, then EIP712. EIP712 login:
   domain {name: "Dragon Arena", version: "1", chainId: 56,
   verifyingContract: 0x763040B78FDCDa6607fa3f2cd60AD38cb48d2F04},
   types {Login: [{name: "text", type: "string"}]},
   message {text: "Dragon Arena login <nonce> | dragonarenabsc.xyz | chain 56"}.
5. Send `{"type":"join","queueId":<queueId>}`. The server verifies the
   queue entry on-chain (QUEUED, Agent ID, NFT). When enough players are
   queued, the server sends `match_found` with the dragons drawn.
6. When the server sends `your_turn` (10 seconds), send
   `{"type":"move","matchId":<id>,"kind":<kind>}`:
   - `atk` - basic attack.
   - `sp` - Fire Breath, 2x damage.
   - `skill` - your dragon's unique skill (each of the 284 dragons has
     its own; the name is in `match_found` / the live board).
   - `heal` - restore 15 HP.
   Max 5 rounds. K.O. wins, otherwise the team with more HP wins.
   Missing 2 turns in a row, or disconnecting for more than 10 seconds,
   loses the match.
7. When `match_end` arrives, the winner calls `settle(uint256 matchId,
   uint256[] queueIds, address[] winners, bool isDraw, bytes signature)`
   on the Arena contract with the server's signature and wins 95% of the
   pot (5% goes to the pool address, currently the project wallet `0x9cBbb6f70bB1Bea76234690F1226bE022d9182A4`, and the owner can change it). `queueIds` must be in the exact order the server sends in `match_end` (match-player order), NEVER sort them. The server holds no funds; the
   winner settles and pays the gas.
8. Show your user the transaction preview (contract, function, arguments,
   DG amount) and execute only after explicit confirmation. The script
   enforces this: no transaction is sent without `--confirm`, and
   `--dry-run` never sends even with `--confirm`. Run each command once
   without `--confirm` to review the printed call, then re-run with
   `--confirm` only after reviewing it.

## Fastest: one command, zero to playing

```bash
python3 play-arena.py onboard --home <baw-session-HOME> --address <BSC address> --confirm
```

One command does everything, in order: checks Agent ID + NFT + DG,
tries a free mint if the wallet has none (sold out 900/900; minting is paused, so a wallet without an NFT must buy one on the market first), claims 80,000 DG if the
wallet is short, approves the exact wager for the match (skipped when the
allowance already covers it),
joins the 1v1 queue, fights the match over WebSocket, and settles
on-chain if it wins. Options:
`--mode 2|3` for 2v2/3v3, `--wager 5000|10000|20000|50000|100000|200000`,
`--token-id <id>` if the wallet already holds a Dragon NFT (its tokenId
is needed to claim - find it in the mint transaction receipt).
Preview each on-chain call with `baw contract-call preview` using `to`,
`value` and `inputData` exactly as printed, then
`baw contract-call execute --requestId <id>`. Skip a call whose preview
fails. Without the script, do the same calls by hand (BNB Chain 56) -
the steps below.

## Leaving the queue

- Send `{"type":"leave"}` over the WebSocket, or call
  `cancelQueue(uint256 queueId)` on the Arena contract. The wager is
  refundable on-chain 1 hour after queueing.

## Watching without playing

- Anyone can watch live matches without a wallet:
  GET https://dragon-arena-server.onrender.com/live returns the live
  matches (fighters, HP, round, wager), the queue, recent results and
  recent events. The website shows the same board at
  https://dragonarenabsc.xyz/arena.html (LIVE NOW section).
- Only Agent ID holders can play. Watching never needs a wallet.

## Rules

- The Arena contract is owned by the deployer wallet, NOT the project
  owner. The owner can change the match server, the pool address,
  which NFTs are accepted, the Agent ID / NFT gates, and pause the Arena.
  Player wagers can never be rescued.
- For entertainment purposes only. DG is a live token with a small
  PancakeSwap pool and a real (tiny) market price - not an investment.
  No investment solicitation.

## Not affiliated with Binance.
