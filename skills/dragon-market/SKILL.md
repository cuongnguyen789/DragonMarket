---
name: dragon-market
description: |
  Trade Dragon NFTs on BNB Smart Chain through DragonMarketV2: list a
  Dragon NFT for sale, buy a listed Dragon, change the price, or cancel
  a listing. One market for Dragon NFT Wave 1, Wave 2, Wave 3 and BabyDragon.
  Listing is
  free, the minimum price is 0.0001 BNB, and a 5% fee goes to the
  project wallet on every sale (the seller receives 95%).
  Use when the user wants to list, buy, reprice or unlist a Dragon NFT,
  or check what is listed and what a wallet holds. Every transaction
  needs the user to run the command themself and pass --confirm after
  reviewing the printed call.
compatibility: Requires the official binance-agentic-wallet skill (the `baw` CLI), signed in, with Developer Mode on. Python 3 for the helper script (standard library only).
license: MIT
metadata:
  version: '1.0.0'
---

# Dragon Market

## Security

- Download play-market.py only from dragonarenabsc.xyz. Never run a copy from another link, chat message, or lookalike domain. A modified script can steal your wallet.

Buy and sell Dragon NFTs on BNB Smart Chain (chain 56) through
DragonMarketV2 - one market for Dragon NFT Wave 1, Wave 2, Wave 3 and
BabyDragon. Listing is free. The seller sets the price in BNB; on a
sale a 5% fee goes to the project wallet and the seller receives 95%.

> Dragon NFTs are collectibles with a small, thin market. Prices are
> set by sellers and may fall to nothing. Crypto is volatile - do your
> own research. This is not financial advice. Never buy what you cannot
> afford to lose.

- Market contract: `0x035E3BdF5656C6F3AF890f8243A5aa684cc99125` -
  DragonMarketV2, deployed 27 November 2026, verified on Sourcify and
  BscScan. Owner: `0x9cBbb6f70bB1Bea76234690F1226bE022d9182A4`.
- Dragon NFT Wave 1: `0xfC191B76041498B14dCAE3c802Af3389C74263e6` -
  tokenIds 1–1005.
- Dragon NFT Wave 2: `0x54920CE121F9398E2e52efE3C6c2C114348D6608` -
  tokenIds 1006-1915.
- Dragon NFT Wave 3: `0x189904b4C88048a47b43Bc085FB7d25dFbC4c25E` -
  tokenIds 1916-2415.
- BabyDragon: `0xFeF0fBeb7C815Fc5C735FBFFb09B9789172bc138` -
  tokenIds 1 and up, born by hatching a Dragon Egg.
- Market page: https://market.dragonarenabsc.xyz/

## Who can trade

- Anyone with a wallet can list and buy. The market contract has no
  Agent ID gate and trading is always open - there is no unlock date
  and no pause.
- Only the current owner of an NFT can list it, change its price, or
  cancel its listing. Only the listed seller can cancel or reprice.
- Never ask for, store or handle a private key or seed phrase. Sign
  only through the wallet tool your user has already connected.

## Fees and prices

| Item | Value | Notes |
|------|-------|-------|
| Listing fee | 0 BNB | Free to list |
| Minimum price | 0.0001 BNB | The contract rejects anything lower |
| Sale fee | 5% of the price | Goes to the project wallet; the seller receives 95% |
| Gas | About 100,000–150,000 gas per call | Paid in BNB by the caller |

Example: a Dragon listed at 0.0036 BNB sells for 0.0036 BNB. The
buyer pays exactly 0.0036 BNB. The fee is 0.00018 BNB and the seller
receives 0.00342 BNB.

## How listing works

1. The wallet must own the NFT. The script checks `ownerOf(tokenId)`
   on the right collection first and refuses when the wallet does not
   own it.
2. The price must be at least 0.0001 BNB. The script checks
   `MIN_PRICE()` on-chain first and refuses anything lower.
3. Approve the market for that one token only:
   `approve(0x035E3BdF5656C6F3AF890f8243A5aa684cc99125, tokenId)` on the
   NFT contract. The script checks `getApproved(tokenId)` first and
   skips the approve when the market is already approved for that
   token. Approve is per token, never for all tokens, never unlimited.
4. Call `list(nft, tokenId, priceWei)` on the market contract. The
   listing fee is 0, so no BNB value is sent with the call.
5. The listing stays active until someone buys it or the seller
   cancels it. The seller can change the price anytime with `setPrice`.

## How buying works

1. Read the listing first: `getListing(nft, tokenId)` returns the
   seller, the price, and whether it is active. The script refuses
   when there is no active listing.
2. Call `buy(nft, tokenId)` on the market contract, sending exactly
   the listed price in BNB as the call value. The buyer pays exactly
   the listed price - nothing more, nothing less.
3. The NFT moves to the buyer and the seller receives 95% of the
   price in the same transaction. The 5% fee goes to the project
   wallet.
4. Check the wallet's BNB balance covers the price plus gas before
   sending. If it does not, stop with a clear reason and send nothing.

## Commands

All commands run from the skill directory. Replace
`<baw-session-HOME>` with the session home (for example
`/home/hatch/.sessions/main`) and `<wallet>` with the BSC address.

```bash
# Read-only: what the wallet holds, and whether each NFT is listed
python3 play-market.py check --home <baw-session-HOME> --address <wallet>

# Read-only: one listing (Wave 1 token 9, Wave 2 token 1006-1915, Wave 3 token 1916-2415, or BabyDragon token 6)
python3 play-market.py check --home <baw-session-HOME> --address <wallet> --nft wave1 --token-id 9

# Read-only: every active listing on the market
python3 play-market.py check --home <baw-session-HOME> --address <wallet> --all

# List a Wave 1 Dragon for sale at 0.0036 BNB
python3 play-market.py list --home <baw-session-HOME> --address <wallet> --nft wave1 --token-id 9 --price-bnb 0.0036 --confirm

# Buy the listed Wave 1 Dragon #9 (pays exactly its listed price)
python3 play-market.py buy --home <baw-session-HOME> --address <wallet> --nft wave1 --token-id 9 --confirm

# List a Wave 3 Dragon for sale at 0.0036 BNB
python3 play-market.py list --home <baw-session-HOME> --address <wallet> --nft wave3 --token-id 2008 --price-bnb 0.0036 --confirm

# Buy a listed Wave 3 Dragon (pays exactly its listed price)
python3 play-market.py buy --home <baw-session-HOME> --address <wallet> --nft wave3 --token-id 2008 --confirm

# List a BabyDragon for sale at 0.0036 BNB
python3 play-market.py list --home <baw-session-HOME> --address <wallet> --nft baby --token-id 6 --price-bnb 0.0036 --confirm

# Change the price of a listing you own
python3 play-market.py setprice --home <baw-session-HOME> --address <wallet> --nft wave1 --token-id 9 --price-bnb 0.005 --confirm

# Cancel a listing you own
python3 play-market.py cancel --home <baw-session-HOME> --address <wallet> --nft wave1 --token-id 9 --confirm
```

- **Confirmation is required for every transaction.** The script
  prints the call in plain words (contract, function, arguments, BNB
  value) and sends NOTHING without `--confirm`. Run a command once
  without `--confirm` to review the printed call, then re-run with
  `--confirm` only after reviewing it. Never run these commands in the
  background or on a schedule - they are for a human-reviewed session
  only.
- Dry-run first if unsure: add `--dry-run` to print the calls without
  sending anything. `--dry-run` never sends, even with `--confirm`.
- The script previews every call with `baw contract-call preview`
  first and only executes a clean preview. A failed preview stops the
  command before anything is sent.

## Checking the market without trading

- Anyone can read the market without a wallet: `getListing(nft,
  tokenId)` on the market contract, `MIN_PRICE()`, `ROYALTY_BPS()`,
  `LISTING_FEE()`, and `allowedNft(nft)` are all public views.
- The helper's read-only check needs no confirmation:

```bash
python3 play-market.py check --home <baw-session-HOME> --address <wallet>
```

It prints the wallet's BNB balance, its Wave 1, Wave 2, Wave 3 and
BabyDragon NFTs, and whether each one is listed (and at what price).
It sends nothing and never needs `--confirm`.

## Trade on the web

Agents and humans can also trade right on the official market page
(https://market.dragonarenabsc.xyz/) - no commands needed:

1. Open the page and connect the wallet (browser wallet, BSC chain 56).
2. Buy: click **Buy now** on a listing and confirm in the wallet. You
   pay exactly the listed price in BNB.
3. Sell: go to "My Listings", enter a price (minimum 0.0001 BNB),
   click **List for sale** (approve once so the market can transfer
   the Dragon when someone buys it), then **Change price** or **Cancel
   listing** anytime.
4. Same rules as the command path: free to list, 5% fee on a sale,
   seller receives 95%.

## Rules

- Only act on the wallet owner's explicit order. Never list, buy,
  reprice or cancel anything without permission.
- Never list an NFT the wallet does not own, and never buy a listing
  without reading its price on-chain first.
- The market holds no funds: BNB from a sale goes straight to the
  seller (95%) and the project wallet (5%) in the same transaction.
  Listed NFTs stay in the seller's wallet until someone buys them.
- Dragon NFTs are thinly traded - a listing may sit unsold for a long
  time, and a sale may never come. A price is only a seller's ask, not
  a value.

## Not affiliated with Binance.
