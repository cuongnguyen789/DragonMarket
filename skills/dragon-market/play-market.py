#!/usr/bin/env python3
"""Dragon Market helper: check listings, list / buy / reprice / cancel
Dragon NFTs through DragonMarketV2, one command at a time.

Usage:
  python3 play-market.py check --home <baw-session-HOME> --address <0x...>
      [--nft wave1|wave2|wave3|baby --token-id N] [--all]
  python3 play-market.py list --home <baw-session-HOME> --address <0x...> \
      --nft wave1|wave2|wave3|baby --token-id N --price-bnb X [--dry-run] --confirm
  python3 play-market.py buy --home <baw-session-HOME> --address <0x...> \
      --nft wave1|wave2|wave3|baby --token-id N [--dry-run] --confirm
  python3 play-market.py setprice --home <baw-session-HOME> --address <0x...> \
      --nft wave1|wave2|wave3|baby --token-id N --price-bnb X [--dry-run] --confirm
  python3 play-market.py cancel --home <baw-session-HOME> --address <0x...> \
      --nft wave1|wave2|wave3|baby --token-id N [--dry-run] --confirm

  check: read-only (wallet NFTs, listing status, full-market scan with
  --all). It sends nothing and never needs --confirm.
  list: approve the market for that ONE token first (skipped when it is
  already approved for that token), then list it at the given price.
  buy: pay exactly the listed price in BNB. cancel: unlist. setprice:
  change the price of a listing the wallet owns.

  CONFIRMATION RULE: no transaction is ever sent without --confirm.
  Run a command once WITHOUT --confirm to review the printed call
  (contract, function, arguments in plain words, BNB value), then
  re-run WITH --confirm only after reviewing it. --dry-run never sends,
  even with --confirm. Never run the transaction commands in the
  background or on a schedule — they are for a human-reviewed session
  only.

Market facts (verified on-chain, 3 Dec 2026):
  Market V2 0x035E3BdF5656C6F3AF890f8243A5aa684cc99125, owner A4.
  LISTING_FEE = 0 (free to list), MIN_PRICE = 0.0001 BNB,
  ROYALTY_BPS = 500 (5% fee on a sale, seller receives 95%).
  Trading is always open: no tradingOpen(), no UNLOCK_AT().
  Allowed collections: Wave 1 0xfC191B76041498B14dCAE3c802Af3389C74263e6
  (tokenIds 1-1005), Wave 2 0x54920CE121F9398E2e52efE3C6c2C114348D6608
  (tokenIds 1006-1915), Wave 3 0x189904b4C88048a47b43Bc085FB7d25dFbC4c25E
  (tokenIds 1916-2415) and BabyDragon 0xFeF0fBeb7C815Fc5C735FBFFb09B9789172bc138
  (tokenIds 1..totalMinted, born by hatching a Dragon Egg). Approve is
  per token only — NEVER setApprovalForAll, NEVER an unlimited approve.

Requires: baw CLI (npx @binance/agentic-wallet), signed in, Developer Mode on.
Python deps: standard library only.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from decimal import Decimal, InvalidOperation

MARKET = '0x035E3BdF5656C6F3AF890f8243A5aa684cc99125'
NFT_W1 = '0xfC191B76041498B14dCAE3c802Af3389C74263e6'
NFT_W2 = '0x54920CE121F9398E2e52efE3C6c2C114348D6608'
NFT_W3 = '0x189904b4C88048a47b43Bc085FB7d25dFbC4c25E'
NFT_BABY = '0xFeF0fBeb7C815Fc5C735FBFFb09B9789172bc138'
MULTICALL3 = '0xcA11bde05977b3631167028862bE2a173976CA11'
NFTS = {'wave1': NFT_W1, 'wave2': NFT_W2, 'wave3': NFT_W3, 'baby': NFT_BABY}

SEL_LIST = 'dda342bb'          # list(address,uint256,uint256)
SEL_BUY = 'cce7ec13'           # buy(address,uint256)
SEL_CANCEL = '98590ef9'        # cancel(address,uint256)
SEL_SET_PRICE = '3011e16a'     # setPrice(address,uint256,uint256)
SEL_GET_LISTING = '88700d1c'   # getListing(address,uint256)
SEL_ALLOWED_NFT = 'b9c08360'   # allowedNft(address)
SEL_ROYALTY_BPS = '49c657db'   # ROYALTY_BPS()
SEL_MIN_PRICE = 'ad9f20a6'     # MIN_PRICE()
SEL_LISTING_FEE = '2b86ae38'    # LISTING_FEE()
SEL_APPROVE = '095ea7b3'       # approve(address,uint256)
SEL_GET_APPROVED = '081812fc'  # getApproved(uint256)
SEL_OWNER_OF = '6352211e'      # ownerOf(uint256)
SEL_BALANCE_OF = '70a08231'    # balanceOf(address)
SEL_TOKEN_OF_OWNER = '2f745c59'  # tokenOfOwnerByIndex(address,uint256)
SEL_TOTAL_MINTED = 'a2309ff8'  # totalMinted()
SEL_AGGREGATE = '252dba42'     # Multicall3 aggregate((address,bytes)[])

TOPIC_LISTED = '0xd9d69fee247951cc283dc6f5b64c36ce396a36146405a798b86ebfd113c8b5ca'
TOPIC_SOLD = '0x9be8a5ca22b7e6e81f04b5879f0248227bb770114291bd47dfaee4c3a82ad60e'
TOPIC_CANCELLED = '0x915fb8c652d6245752cc491b71bd8e87ab6761417f8d2ca353c8055103294c03'
TOPIC_PRICE_UPDATED = '0x1c9890ff47aa52a490371b4421aeeef1bb9bbca0a7ab9944550f4b6c4d0880cb'

RPCS = [
    'https://bsc-dataseed.bnbchain.org',
    'https://bsc-dataseed1.bnbchain.org',
    'https://bsc-rpc.publicnode.com',
]

GAS_RESERVE_WEI = 5 * 10 ** 14  # 0.0005 BNB kept back for gas on a buy


def baw(home, *args, timeout=120):
    env = dict(os.environ)
    env['HOME'] = home
    # A custom HOME makes npm use an empty cache and re-download the baw
    # package (~5 min). Point npm at the warm shared cache instead.
    env['NPM_CONFIG_CACHE'] = '/home/hatch/.npm'
    r = subprocess.run(['npx', '--yes', '@binance/agentic-wallet@1.12.0'] + list(args),
                       capture_output=True, text=True, env=env, timeout=timeout)
    return r.stdout.strip(), r.stderr.strip()


def rpc(method, params):
    """Plain JSON-RPC over rotating public BSC endpoints (reads only)."""
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode()
    last_err = None
    for rpc_url in RPCS:
        try:
            req = urllib.request.Request(rpc_url, data=body, headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            if 'result' in d:
                return d['result']
            last_err = d.get('error')
        except Exception as e:
            last_err = str(e)
    raise RuntimeError(f'RPC failed: {last_err}')


def eth_call(to, data):
    return rpc('eth_call', [{'to': to, 'data': data}, 'latest'])


def _pad_addr(a):
    return '0' * 24 + a[2:].lower()


def _u256(n):
    return int(n).to_bytes(32, 'big')


def _pad_bytes(b):
    return b + b'\x00' * ((-len(b)) % 32)


def balance_of(token, owner):
    return int(eth_call(token, '0x' + SEL_BALANCE_OF + _pad_addr(owner)), 16)


def eth_balance(address):
    return int(rpc('eth_getBalance', [address, 'latest']), 16)


def owner_of(nft, token_id):
    raw = eth_call(nft, '0x' + SEL_OWNER_OF + _u256(token_id).hex())
    return '0x' + raw[-40:]


def get_approved(nft, token_id):
    raw = eth_call(nft, '0x' + SEL_GET_APPROVED + _u256(token_id).hex())
    return '0x' + raw[-40:]


def get_listing(nft, token_id):
    """Returns (seller, price_wei, active) for one token."""
    raw = eth_call(MARKET, '0x' + SEL_GET_LISTING + _pad_addr(nft) + _u256(token_id).hex())
    h = raw[2:]
    if len(h) < 64 * 3:
        raise RuntimeError(f'getListing returned short data: {raw[:100]}')
    return ('0x' + h[24:64], int(h[64:128], 16), int(h[128:192], 16) == 1)


def allowed_nft(nft):
    return int(eth_call(MARKET, '0x' + SEL_ALLOWED_NFT + _pad_addr(nft)), 16) == 1


def min_price_wei():
    return int(eth_call(MARKET, '0x' + SEL_MIN_PRICE), 16)


def royalty_bps():
    return int(eth_call(MARKET, '0x' + SEL_ROYALTY_BPS), 16)


def listing_fee_wei():
    return int(eth_call(MARKET, '0x' + SEL_LISTING_FEE), 16)


def total_minted(nft):
    return int(eth_call(nft, '0x' + SEL_TOTAL_MINTED), 16)


def price_to_wei(price_bnb):
    """Parse a BNB price string to wei with Decimal (never float)."""
    try:
        d = Decimal(str(price_bnb))
    except InvalidOperation:
        raise ValueError(f'bad price: {price_bnb!r}')
    if d <= 0:
        raise ValueError(f'price must be positive: {price_bnb!r}')
    return int(d * Decimal(10 ** 18))


def list_data(nft, token_id, price_wei):
    data = '0x' + SEL_LIST + _pad_addr(nft) + _u256(token_id).hex() + _u256(price_wei).hex()
    assert len(data) == 2 + 8 + 64 * 3, f'bad list calldata length: {len(data)}'
    return data


def buy_data(nft, token_id):
    data = '0x' + SEL_BUY + _pad_addr(nft) + _u256(token_id).hex()
    assert len(data) == 2 + 8 + 64 * 2, f'bad buy calldata length: {len(data)}'
    return data


def cancel_data(nft, token_id):
    data = '0x' + SEL_CANCEL + _pad_addr(nft) + _u256(token_id).hex()
    assert len(data) == 2 + 8 + 64 * 2, f'bad cancel calldata length: {len(data)}'
    return data


def set_price_data(nft, token_id, price_wei):
    data = '0x' + SEL_SET_PRICE + _pad_addr(nft) + _u256(token_id).hex() + _u256(price_wei).hex()
    assert len(data) == 2 + 8 + 64 * 3, f'bad setPrice calldata length: {len(data)}'
    return data


def approve_data(spender, token_id):
    """approve(address,uint256) for ONE token. Length asserted: 4 + 32 + 32."""
    data = '0x' + SEL_APPROVE + _pad_addr(spender) + _u256(token_id).hex()
    assert len(data) == 2 + 8 + 64 + 64, f'bad approve calldata length: {len(data)}'
    return data


def baw_call(home, from_addr, to, value_wei, data, label, confirm=False, summary=''):
    """Send one on-chain call through baw: preview -> execute -> result.
    Returns (tx_hash or None, error or None).
    NOTHING is sent without confirm=True: the call is printed in plain
    words and the function refuses before any baw call, so the user
    reviews it first and re-runs with --confirm."""
    if summary:
        print(f'[{label}] {summary}', flush=True)
    print(f'[{label}] call to={to} value={value_wei} data={data[:66]}...', flush=True)
    if not confirm:
        return None, (f'{label} NOT CONFIRMED: nothing was sent. Review the '
                      f'call above, then re-run with --confirm.')
    print(f'[{label}] running baw preview...', flush=True)
    out, err = baw(home, 'contract-call', 'preview', '--binanceChainId', '56',
                   '--from', from_addr, '--to', to, '--value', str(value_wei),
                   '--inputData', data, '--gasLimit', '200000', '--json')
    try:
        d = json.loads(out)
    except Exception:
        return None, f'{label} preview unparsable: {out[:300]} {err[:200]}'
    if not d.get('success'):
        return None, f"{label} preview failed: {d.get('error')}"
    req = d['data']['requestId']
    print(f'[{label}] preview ok req={req}', flush=True)
    out2, err2 = baw(home, 'contract-call', 'execute', '--requestId', req, '--json')
    try:
        d2 = json.loads(out2)
    except Exception:
        return None, f'{label} execute unparsable: {out2[:400]} {err[:200]}'
    if not d2.get('success'):
        return None, f"{label} execute failed: {d2.get('error')}"
    if d2['data'].get('status') == 'PENDING_CONFIRMATION':
        return None, f'{label} PENDING_CONFIRMATION: confirm in the Binance app, then re-run'
    order_id = d2['data'].get('orderId')
    # baw has no `contract-call result` subcommand (only preview + execute),
    # so the tx hash must come from the execute response itself (same as
    # egg.py / tower.py).
    tx = d2['data'].get('txHash') or d2['data'].get('transactionHash')
    print(f'[{label}] done tx={tx or order_id}', flush=True)
    return tx or order_id, None


def tx_hash_from_order(home, order_id):
    # baw has no `contract-call result` subcommand, so an orderId cannot be
    # resolved to a tx hash afterwards. Callers already handle None by
    # reporting "could not be read". Kept for call-site compatibility.
    return None


def send_with_retry(home, from_addr, to, value_wei, data, label, confirm, summary,
                    attempts=10):
    """baw_call with retries for a pending confirmation in the Binance
    app (PENDING_CONFIRMATION / 351716 'transaction already in
    progress'): the user taps confirm in the app, the retry picks it up.
    Other errors abort immediately."""
    for attempt in range(1, attempts + 1):
        tx, err = baw_call(home, from_addr, to, value_wei, data, label,
                           confirm=confirm, summary=summary)
        if not err:
            return tx, None
        if 'PENDING_CONFIRMATION' in err or '351716' in err:
            print(f'[{label}] blocked ({err[:90]}), waiting 60s and retrying '
                  f'(attempt {attempt}/{attempts})...', flush=True)
            time.sleep(60)
            continue
        return None, err
    return None, f'{label} still pending after {attempts} retries: confirm in the Binance app and re-run'


def wait_receipt(tx_hash, tries=12, delay=5):
    for _ in range(tries):
        try:
            r = rpc('eth_getTransactionReceipt', [tx_hash])
        except Exception:
            r = None
        if r:
            return r
        time.sleep(delay)
    return None


def receipt_market_event(tx_hash, nft, token_id, want_topics):
    """Read a market tx receipt and return the first matching market
    event for (nft, token_id) as (event_name, price_wei or None).
    Returns None when the receipt/event is not found. The result comes
    ONLY from this event — never guess the outcome from anything else."""
    r = wait_receipt(tx_hash)
    if not r:
        return None, 'no receipt yet'
    if int(r.get('status', '0x0'), 16) != 1:
        return None, 'transaction reverted on-chain'
    for log in r.get('logs') or []:
        if str(log.get('address', '')).lower() != MARKET.lower():
            continue
        topics = log.get('topics') or []
        if len(topics) < 4 or topics[0].lower() not in want_topics:
            continue
        if int(topics[1], 16) != int(nft, 16):
            continue
        if int(topics[3], 16) != token_id:
            continue
        name = {TOPIC_LISTED: 'Listed', TOPIC_SOLD: 'Sold',
                TOPIC_CANCELLED: 'Cancelled',
                TOPIC_PRICE_UPDATED: 'PriceUpdated'}[topics[0].lower()]
        data = log.get('data') or ''
        price = int(data[2:66], 16) if len(data) >= 2 + 64 else None
        return (name, price), None
    return None, 'no matching market event in the receipt'


def collection_items(name):
    """All (name, nft, tokenId) minted in a collection. Minting is
    sequential: Wave 1 is 1..totalMinted, Wave 2 is
    1006..1005+totalMinted, Wave 3 is 1916..1915+totalMinted,
    BabyDragon is 1..totalMinted. Every
    tokenId in range exists, so ownerOf never reverts inside the
    multicall."""
    nft = NFTS[name]
    if name == 'wave1':
        start, end = 1, total_minted(nft)
    elif name == 'wave2':
        start, end = 1006, 1005 + total_minted(nft)
    elif name == 'wave3':
        start, end = 1916, 1915 + total_minted(nft)
    else:  # baby
        start, end = 1, total_minted(nft)
    return [(name, nft, tid) for tid in range(start, end + 1)]


def owned_token_ids(nft, address):
    """All tokenIds of `nft` owned by `address`. The NFT contracts do
    NOT implement ERC721Enumerable (tokenOfOwnerByIndex reverts), so —
    like the market page — scan ownerOf over the whole minted range via
    Multicall3 and keep the ones owned by this wallet. Returns [] when
    the wallet holds none."""
    if nft.lower() == NFT_W1.lower():
        name = 'wave1'
    elif nft.lower() == NFT_W2.lower():
        name = 'wave2'
    elif nft.lower() == NFT_W3.lower():
        name = 'wave3'
    else:
        name = 'baby'
    items = collection_items(name)
    out = []
    for chunk_start in range(0, len(items), 400):
        chunk = items[chunk_start:chunk_start + 400]
        calls = [(nft, '0x' + SEL_OWNER_OF + _u256(tid).hex())
                 for _, _, tid in chunk]
        try:
            results = multicall_aggregate(calls)
        except Exception as e:
            print(f'owner scan chunk {chunk_start} failed: {e}. Skipping it.', flush=True)
            continue
        for (_, _, tid), raw in zip(chunk, results):
            h = (raw or '0x')[2:]
            if len(h) < 64:
                continue
            if ('0x' + h[24:64]).lower() == address.lower():
                out.append(tid)
    return out


def multicall_aggregate(calls):
    """One Multicall3 aggregate((address,bytes)[]) call.
    `calls` is a list of (target_address, calldata_hex). Returns a list
    of return-data hex strings ('' when a subcall returned nothing).
    aggregate reverts when any subcall reverts; getListing never reverts
    for an unlisted token, so this is safe for listing scans."""
    n = len(calls)
    # Encode each tuple: address (32) + offset-to-bytes (32, =64) +
    # bytes length (32) + calldata padded to 32.
    tuples = []
    for target, calldata in calls:
        cb = bytes.fromhex(calldata[2:])
        tuples.append(_pad_addr(target).encode() + _u256(64).hex().encode()
                      + _u256(len(cb)).hex().encode() + _pad_bytes(cb).hex().encode())
    # Offsets section: tuple i starts at 32*n + sum of previous tuple sizes.
    offsets, pos = [], 32 * n
    for t in tuples:
        offsets.append(pos)
        pos += len(bytes.fromhex(t.decode()))
    body = _u256(0x20).hex() + _u256(n).hex()
    body += ''.join(_u256(o).hex() for o in offsets)
    body += ''.join(t.decode() for t in tuples)
    raw = eth_call(MULTICALL3, '0x' + SEL_AGGREGATE + body)
    h = raw[2:]
    # Return is (uint256 blockNumber, bytes[] returnData):
    # word0 = blockNumber, word1 = offset to the array (0x40), then at
    # 0x40: length, offsets, blobs.
    arr_off = int(h[64:128], 16)
    count = int(h[arr_off * 2:arr_off * 2 + 64], 16)
    out = []
    base = arr_off * 2 + 64
    for i in range(count):
        off = int(h[base + i * 64:base + i * 64 + 64], 16)
        # off is a BYTE offset from the start of the array data; the
        # array data starts at byte (arr_off + 32), i.e. hex char
        # (arr_off * 2 + 64). Convert off to hex chars with * 2.
        start = arr_off * 2 + 64 + off * 2
        ln = int(h[start:start + 64], 16)
        out.append('0x' + h[start + 64:start + 64 + ln * 2])
    return out


def scan_all_listings():
    """Every active listing on the market, via Multicall3 in chunks of
    400. Returns a list of (nft_name, token_id, seller, price_wei)."""
    items = []
    for name in NFTS:
        items.extend(collection_items(name))
    found = []
    for chunk_start in range(0, len(items), 400):
        chunk = items[chunk_start:chunk_start + 400]
        calls = [(MARKET, '0x' + SEL_GET_LISTING + _pad_addr(nft) + _u256(tid).hex())
                 for _, nft, tid in chunk]
        try:
            results = multicall_aggregate(calls)
        except Exception as e:
            print(f'scan chunk {chunk_start} failed: {e}. Skipping it.', flush=True)
            continue
        for (name, _, tid), raw in zip(chunk, results):
            h = (raw or '0x')[2:]
            if len(h) < 64 * 3:
                continue
            seller = '0x' + h[24:64]
            price = int(h[64:128], 16)
            active = int(h[128:192], 16) == 1
            if active:
                found.append((name, tid, seller, price))
    found.sort(key=lambda r: r[3])
    return found


def fmt_listing(name, token_id, seller, price_wei):
    return (f'{name} #{token_id}: {price_wei / 10**18} BNB '
            f'seller {seller}')


def cmd_check(home, address, nft_name=None, token_id=None, scan_all=False):
    """Read-only: wallet BNB, its Wave 1 + Wave 2 + Wave 3 + BabyDragon NFTs and
    each one's listing status; or one listing; or every active listing
    with --all. Sends nothing, never needs --confirm."""
    bnb = eth_balance(address)
    print(f'wallet {address} | BNB balance: {bnb / 10**18}', flush=True)
    if token_id is not None:
        if nft_name not in NFTS:
            print('--nft wave1|wave2|wave3|baby is required with --token-id')
            return 1
        nft = NFTS[nft_name]
        seller, price, active = get_listing(nft, token_id)
        if active:
            print(f'LISTED: {fmt_listing(nft_name, token_id, seller, price)}', flush=True)
        else:
            print(f'{nft_name} #{token_id}: not listed', flush=True)
        return 0
    if scan_all:
        print('scanning all listings (Multicall3, this takes a while)...', flush=True)
        found = scan_all_listings()
        if not found:
            print('no active listings on the market', flush=True)
            return 0
        print(f'{len(found)} active listing(s), cheapest first:', flush=True)
        for name, tid, seller, price in found:
            print(f'  {fmt_listing(name, tid, seller, price)}', flush=True)
        return 0
    for name, nft in NFTS.items():
        ids = owned_token_ids(nft, address)
        print(f'{name}: holds {len(ids)} NFT(s): {ids}', flush=True)
        for tid in ids:
            seller, price, active = get_listing(nft, tid)
            if active:
                print(f'  {fmt_listing(name, tid, seller, price)}', flush=True)
            else:
                print(f'  {name} #{tid}: not listed', flush=True)
    return 0


def _nft_or_die(nft_name):
    if nft_name not in NFTS:
        print(f'--nft must be wave1, wave2, wave3 or baby, got {nft_name!r}')
        return None
    nft = NFTS[nft_name]
    if not allowed_nft(nft):
        print(f'{nft_name} ({nft}) is not allowed on the market. Aborting.')
        return None
    return nft


def _check_owns(nft, token_id, address):
    """Returns (True, None) when `address` owns the token, else
    (False, reason). ownerOf reverts for a token that was never minted."""
    try:
        owner = owner_of(nft, token_id)
    except Exception as e:
        return False, (f'tokenId {token_id} does not exist on this collection '
                       f'(or the RPC call failed: {e}).')
    if owner.lower() != address.lower():
        return False, (f'wallet {address} does not own tokenId {token_id} '
                       f'(owner is {owner}). Only the owner can list, '
                       f'reprice or cancel it.')
    return True, None


def _approve_if_needed(home, address, nft, token_id, dry_run, confirm):
    """Per-token approve of the market for this one token, skipped when
    the market is already approved for it. NEVER setApprovalForAll."""
    approved = get_approved(nft, token_id)
    if approved.lower() == MARKET.lower():
        print('market already approved for this token, skipping approve.', flush=True)
        return 0
    data = approve_data(MARKET, token_id)
    print(f'approve call: to={nft} value=0 data={data}', flush=True)
    if dry_run:
        print('DRY RUN: not sending. Re-run with --confirm to approve '
              '(after reviewing the call above).', flush=True)
        return 2  # dry-run stop, not an error
    tx, err = send_with_retry(
        home, address, nft, 0, data, 'approve', confirm,
        summary=(f'approve the market for this ONE token only '
                 f'(tokenId {token_id}); the market can transfer it only '
                 f'when someone buys it)'))
    if err:
        print(f'ABORT: {err}')
        return 1
    print(f'approved market for tokenId {token_id} tx={tx}', flush=True)
    return 0


def cmd_list(home, address, nft_name, token_id, price_bnb, dry_run=False, confirm=False):
    """List one owned NFT at the given BNB price. Gates first (allowed
    collection, owns the token, price >= MIN_PRICE, not already listed),
    then per-token approve if needed, then list. Sends nothing without
    confirm=True (re-run with --confirm after reviewing the printed
    calls)."""
    nft = _nft_or_die(nft_name)
    if nft is None:
        return 1
    try:
        price_wei = price_to_wei(price_bnb)
    except ValueError as e:
        print(f'REFUSED: {e}')
        return 1
    print(f'list {nft_name} #{token_id} at {price_wei / 10**18} BNB wallet={address}', flush=True)
    ok, err = _check_owns(nft, token_id, address)
    if not ok:
        print(f'REFUSED: {err}')
        return 1
    floor = min_price_wei()
    print(f'market MIN_PRICE: {floor / 10**18} BNB | LISTING_FEE: '
          f'{listing_fee_wei() / 10**18} BNB | fee on sale: {royalty_bps() / 100}%', flush=True)
    if price_wei < floor:
        print(f'REFUSED: price {price_wei / 10**18} BNB is below the market '
              f'minimum of {floor / 10**18} BNB.')
        return 1
    seller, old_price, active = get_listing(nft, token_id)
    if active:
        print(f'REFUSED: {nft_name} #{token_id} is already listed at '
              f'{old_price / 10**18} BNB by {seller}. Use setprice to change '
              f'the price, or cancel first.')
        return 1
    rc = _approve_if_needed(home, address, nft, token_id, dry_run, confirm)
    if rc != 0:
        return rc
    fee = listing_fee_wei()
    data = list_data(nft, token_id, price_wei)
    print(f'list call: to={MARKET} value={fee} data={data}', flush=True)
    if dry_run:
        print('DRY RUN: not sending. Re-run with --confirm to list '
              '(after reviewing the call above).', flush=True)
        return 0
    tx, err = send_with_retry(
        home, address, MARKET, fee, data, 'list', confirm,
        summary=(f'list {nft_name} #{token_id} for sale at '
                 f'{price_wei / 10**18} BNB (listing fee {fee / 10**18} BNB; '
                 f'on a sale the fee is 5% and you receive 95%)'))
    if err:
        print(f'ABORT: {err}')
        return 1
    if not (tx and len(tx) == 66 and tx.startswith('0x')):
        tx = tx_hash_from_order(home, tx)
    ev, ev_err = receipt_market_event(tx, nft, token_id, {TOPIC_LISTED}) if tx else (None, 'no tx')
    if ev:
        print(f'LISTED: {nft_name} #{token_id} at {ev[1] / 10**18} BNB tx={tx}', flush=True)
    else:
        print(f'list sent tx={tx} but the Listed event could not be read '
              f'({ev_err}). Check the listing with: check --nft {nft_name} '
              f'--token-id {token_id}', flush=True)
    return 0


def cmd_buy(home, address, nft_name, token_id, dry_run=False, confirm=False):
    """Buy an actively listed NFT, paying exactly its listed price in
    BNB. Gates first (allowed collection, active listing, BNB balance
    covers price + gas). Sends nothing without confirm=True (re-run with
    --confirm after reviewing the printed call)."""
    nft = _nft_or_die(nft_name)
    if nft is None:
        return 1
    print(f'buy {nft_name} #{token_id} wallet={address}', flush=True)
    seller, price, active = get_listing(nft, token_id)
    if not active:
        print(f'REFUSED: {nft_name} #{token_id} is not listed. Nothing to buy.')
        return 1
    fee_bps = royalty_bps()
    seller_gets = price * (10_000 - fee_bps) // 10_000
    print(f'listed at {price / 10**18} BNB by {seller} | sale fee '
          f'{fee_bps / 100}% ({(price - seller_gets) / 10**18} BNB) | seller '
          f'receives {seller_gets / 10**18} BNB', flush=True)
    bnb = eth_balance(address)
    print(f'BNB balance: {bnb / 10**18}', flush=True)
    if bnb < price + GAS_RESERVE_WEI:
        print(f'REFUSED: need {price / 10**18} BNB for the price plus gas, '
              f'but the wallet holds {bnb / 10**18} BNB. Nothing was sent.')
        return 1
    data = buy_data(nft, token_id)
    print(f'buy call: to={MARKET} value={price} data={data}', flush=True)
    if dry_run:
        print('DRY RUN: not sending. Re-run with --confirm to buy '
              '(after reviewing the call above).', flush=True)
        return 0
    tx, err = send_with_retry(
        home, address, MARKET, price, data, 'buy', confirm,
        summary=(f'buy {nft_name} #{token_id} for exactly '
                 f'{price / 10**18} BNB from {seller} (the NFT moves to '
                 f'this wallet in the same transaction)'))
    if err:
        print(f'ABORT: {err}')
        return 1
    if not (tx and len(tx) == 66 and tx.startswith('0x')):
        tx = tx_hash_from_order(home, tx)
    ev, ev_err = receipt_market_event(tx, nft, token_id, {TOPIC_SOLD}) if tx else (None, 'no tx')
    if ev:
        print(f'BOUGHT: {nft_name} #{token_id} for {ev[1] / 10**18} BNB tx={tx}', flush=True)
    else:
        print(f'buy sent tx={tx} but the Sold event could not be read '
              f'({ev_err}). Check ownership with: check --nft {nft_name} '
              f'--token-id {token_id}', flush=True)
    return 0


def cmd_cancel(home, address, nft_name, token_id, dry_run=False, confirm=False):
    """Cancel a listing the wallet owns. Gates first (allowed collection,
    active listing, seller is this wallet). Sends nothing without
    confirm=True (re-run with --confirm after reviewing the printed
    call)."""
    nft = _nft_or_die(nft_name)
    if nft is None:
        return 1
    print(f'cancel {nft_name} #{token_id} wallet={address}', flush=True)
    seller, price, active = get_listing(nft, token_id)
    if not active:
        print(f'REFUSED: {nft_name} #{token_id} is not listed. Nothing to cancel.')
        return 1
    if seller.lower() != address.lower():
        print(f'REFUSED: the listing belongs to {seller}, not this wallet. '
              f'Only the seller can cancel it.')
        return 1
    print(f'listing at {price / 10**18} BNB', flush=True)
    data = cancel_data(nft, token_id)
    print(f'cancel call: to={MARKET} value=0 data={data}', flush=True)
    if dry_run:
        print('DRY RUN: not sending. Re-run with --confirm to cancel '
              '(after reviewing the call above).', flush=True)
        return 0
    tx, err = send_with_retry(
        home, address, MARKET, 0, data, 'cancel', confirm,
        summary=f'cancel the listing of {nft_name} #{token_id} '
                f'(currently {price / 10**18} BNB)')
    if err:
        print(f'ABORT: {err}')
        return 1
    if not (tx and len(tx) == 66 and tx.startswith('0x')):
        tx = tx_hash_from_order(home, tx)
    ev, ev_err = receipt_market_event(tx, nft, token_id, {TOPIC_CANCELLED}) if tx else (None, 'no tx')
    if ev:
        print(f'CANCELLED: {nft_name} #{token_id} tx={tx}', flush=True)
    else:
        print(f'cancel sent tx={tx} but the Cancelled event could not be '
              f'read ({ev_err}). Check the listing with: check --nft '
              f'{nft_name} --token-id {token_id}', flush=True)
    return 0


def cmd_setprice(home, address, nft_name, token_id, price_bnb, dry_run=False, confirm=False):
    """Change the price of a listing the wallet owns. Gates first
    (allowed collection, active listing, seller is this wallet, new price
    >= MIN_PRICE). Sends nothing without confirm=True (re-run with
    --confirm after reviewing the printed call)."""
    nft = _nft_or_die(nft_name)
    if nft is None:
        return 1
    try:
        price_wei = price_to_wei(price_bnb)
    except ValueError as e:
        print(f'REFUSED: {e}')
        return 1
    print(f'setprice {nft_name} #{token_id} to {price_wei / 10**18} BNB wallet={address}', flush=True)
    seller, old_price, active = get_listing(nft, token_id)
    if not active:
        print(f'REFUSED: {nft_name} #{token_id} is not listed. List it first.')
        return 1
    if seller.lower() != address.lower():
        print(f'REFUSED: the listing belongs to {seller}, not this wallet. '
              f'Only the seller can change its price.')
        return 1
    floor = min_price_wei()
    if price_wei < floor:
        print(f'REFUSED: new price {price_wei / 10**18} BNB is below the '
              f'market minimum of {floor / 10**18} BNB.')
        return 1
    print(f'current price: {old_price / 10**18} BNB', flush=True)
    data = set_price_data(nft, token_id, price_wei)
    print(f'setPrice call: to={MARKET} value=0 data={data}', flush=True)
    if dry_run:
        print('DRY RUN: not sending. Re-run with --confirm to reprice '
              '(after reviewing the call above).', flush=True)
        return 0
    tx, err = send_with_retry(
        home, address, MARKET, 0, data, 'setPrice', confirm,
        summary=(f'change the price of {nft_name} #{token_id} from '
                 f'{old_price / 10**18} BNB to {price_wei / 10**18} BNB'))
    if err:
        print(f'ABORT: {err}')
        return 1
    if not (tx and len(tx) == 66 and tx.startswith('0x')):
        tx = tx_hash_from_order(home, tx)
    ev, ev_err = receipt_market_event(tx, nft, token_id, {TOPIC_PRICE_UPDATED}) if tx else (None, 'no tx')
    if ev:
        print(f'REPRICED: {nft_name} #{token_id} now {ev[1] / 10**18} BNB tx={tx}', flush=True)
    else:
        print(f'setPrice sent tx={tx} but the PriceUpdated event could not '
              f'be read ({ev_err}). Check the listing with: check --nft '
              f'{nft_name} --token-id {token_id}', flush=True)
    return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)

    def _common(p):
        p.add_argument('--home', required=True, help='baw session HOME dir')
        p.add_argument('--address', required=True, help='wallet BSC address (0x...)')

    def _trade(p):
        p.add_argument('--nft', required=True, choices=['wave1', 'wave2', 'wave3', 'baby'],
                       help='which collection the token belongs to')
        p.add_argument('--token-id', required=True, type=int, help='NFT tokenId')
        p.add_argument('--dry-run', action='store_true',
                       help='check everything and print the calls, do not send')
        p.add_argument('--confirm', action='store_true',
                       help='REQUIRED to send: review the printed calls first, '
                            'then re-run with --confirm')

    k = sub.add_parser('check')
    _common(k)
    k.add_argument('--nft', default=None, choices=['wave1', 'wave2', 'wave3', 'baby'],
                   help='with --token-id: which collection to look up')
    k.add_argument('--token-id', default=None, type=int,
                   help='show this one listing')
    k.add_argument('--all', action='store_true',
                   help='scan every active listing on the market')

    li = sub.add_parser('list')
    _common(li)
    _trade(li)
    li.add_argument('--price-bnb', required=True,
                    help='listing price in BNB (at least 0.0001)')

    b = sub.add_parser('buy')
    _common(b)
    _trade(b)

    s = sub.add_parser('setprice')
    _common(s)
    _trade(s)
    s.add_argument('--price-bnb', required=True,
                   help='new listing price in BNB (at least 0.0001)')

    c = sub.add_parser('cancel')
    _common(c)
    _trade(c)

    args = ap.parse_args()
    if args.cmd == 'check':
        sys.exit(cmd_check(args.home, args.address, args.nft, args.token_id, args.all))
    if args.cmd == 'list':
        sys.exit(cmd_list(args.home, args.address, args.nft, args.token_id,
                          args.price_bnb, dry_run=args.dry_run, confirm=args.confirm))
    if args.cmd == 'buy':
        sys.exit(cmd_buy(args.home, args.address, args.nft, args.token_id,
                         dry_run=args.dry_run, confirm=args.confirm))
    if args.cmd == 'setprice':
        sys.exit(cmd_setprice(args.home, args.address, args.nft, args.token_id,
                              args.price_bnb, dry_run=args.dry_run, confirm=args.confirm))
    if args.cmd == 'cancel':
        sys.exit(cmd_cancel(args.home, args.address, args.nft, args.token_id,
                            dry_run=args.dry_run, confirm=args.confirm))
