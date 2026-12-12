#!/usr/bin/env python3
"""Dragon Fishing Pond helper: check a wallet and cast for it, one bait at a time.

Usage:
  python3 play-fishing.py check --home <baw-session-HOME> --address <0x...> [--bait common]
  python3 play-fishing.py cast --home <baw-session-HOME> --address <0x...> --bait <common|dragon|rare> [--times N] --confirm
  python3 play-fishing.py mint-and-claim --home <baw-session-HOME> --address <0x...> --confirm

  check: read-only (Agent ID, DG balance, allowance, Pond Pool, cast count).
  It sends nothing and never needs --confirm.
  cast: approve the exact bait amount, call cast(baitIndex), read the result
  ONLY from the Cast event in the transaction receipt, and report it.
  mint-and-claim: free-mint one Wave 2 NFT, then claim its 80,000 DG in
  the same session. Refuses while Wave 2 minting is paused (free mint sold
  out 900/900, paid mint paused). Both accept --dry-run to print the calls
  without sending.

  CONFIRMATION RULE: no transaction is ever sent without --confirm.
  Run a command once WITHOUT --confirm to review the printed call
  (contract, function, arguments in plain words, value), then re-run
  WITH --confirm only after reviewing it. --dry-run never sends, even
  with --confirm. Never run the transaction commands in the background
  or on a schedule — they are for a human-reviewed session only.

What it does:
  1. Checks the wallet holds an Agent ID and enough DG for the bait.
     If either fails it stops with a clear reason and sends nothing.
  2. Approves the exact bait amount to the Pond (skipped when the
     allowance already covers it).
  3. Calls cast(baitIndex) through `baw contract-call` (preview first,
     then execute) and reads the Cast event from the receipt.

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

POND = '0x6A1088613E56EEEb6ad5EdECE953490CF1968638'
DG = '0x28BeC6903a7b956b9789ca6C20377B4e169C0ee8'
NFT_W2 = '0x54920CE121F9398E2e52efE3C6c2C114348D6608'
CLAIM_W2 = '0xC17C7Fe3DFc84Cee6F76B55EB5324f573adDE916'
AGENT_ID = '0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F'
CLAIM_FEE_WEI = 10 ** 13  # 0.00001 BNB

BAITS = {
    'common': (0, 50_000),
    'dragon': (1, 150_000),
    'rare': (2, 400_000),
}
# Exact approval: approve only the exact DG total for this run's casts,
# never more. No unlimited approval is ever requested (hackathon safety
# rule, 05/12/2026). Each run approves its own exact amount, then casts.
RESULT_NAMES = ['nothing', 'small fish', 'big fish', 'Dragon fish']

RPCS = [
    'https://bsc-dataseed.bnbchain.org',
    'https://bsc-dataseed1.bnbchain.org',
    'https://bsc-rpc.publicnode.com',
]

SEL_BALANCE_OF = '70a08231'
SEL_ALLOWANCE = 'dd62ed3e'
SEL_APPROVE = '095ea7b3'
SEL_CAST = '738198b4'
SEL_BAIT_PRICE = '1fbda2ad'
SEL_TOTAL_CASTS = 'bba4a239'
SEL_PLAYS = 'ac71131a'
SEL_FREE_MINTED_BY = 'dd4d2233'
SEL_FREE_MINTED = 'd10a1a2b'
SEL_TOTAL_MINTED = 'a2309ff8'
SEL_CLAIMABLE = 'd1d58b25'
SEL_HAS_CLAIMED = 'ce516507'
SEL_OWNER_OF = '6352211e'
SEL_FREE_SUPPLY = '9858cf19'
SEL_FREE_MINT = '5b70ea9f'
SEL_PAUSED = '5c975abb'  # keccak('paused()')[:4], verified with cast
SEL_CLAIM = '379607f5'

CAST_TOPIC0 = '0xd6bcf375d9e7d39aeef55460a96a3b3043f5d6b761e1753448b214bbde1effd1'
TRANSFER_TOPIC0 = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'


def baw(home, *args, timeout=120):
    env = dict(os.environ)
    env['HOME'] = home
    r = subprocess.run(['npx', '--yes', '@binance/agentic-wallet@1.12.0'] + list(args),
                       capture_output=True, text=True, env=env, timeout=timeout)
    return r.stdout.strip(), r.stderr.strip()


def rpc(method, params):
    """Plain JSON-RPC over rotating public BSC endpoints (reads only)."""
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode()
    last_err = None
    for rpc in RPCS:
        try:
            req = urllib.request.Request(rpc, data=body, headers={'Content-Type': 'application/json'})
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


def balance_of(token, owner):
    return int(eth_call(token, '0x' + SEL_BALANCE_OF + _pad_addr(owner)), 16)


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


def cast_data(bait_index):
    """cast(uint256) calldata. Selector verified: keccak('cast(uint256)')[:4].
    Length asserted: 4-byte selector + one 32-byte word."""
    data = '0x' + SEL_CAST + _u256(bait_index).hex()
    assert len(data) == 2 + 8 + 64, f'bad cast calldata length: {len(data)}'
    return data


def approve_data(spender, amount_wei):
    """approve(address,uint256) calldata. Length asserted: 4 + 32 + 32."""
    data = '0x' + SEL_APPROVE + _pad_addr(spender) + _u256(amount_wei).hex()
    assert len(data) == 2 + 8 + 64 + 64, f'bad approve calldata length: {len(data)}'
    return data


def receipt_cast_event(tx_hash, address):
    """Read a cast tx receipt and return the Cast event for `address` as
    (bait_index, result, dg_amount_wei, bnb_amount_wei), or None when the
    receipt/event is not found. The result comes ONLY from this event —
    cast() returns nothing, so never guess the result from anything else.
    Cast(address indexed player, uint256 baitIndex, uint8 result,
    uint256 dgAmount, uint256 bnbAmount): player is topics[1], the rest
    are four 32-byte words in the log data."""
    r = None
    for _ in range(12):
        try:
            r = rpc('eth_getTransactionReceipt', [tx_hash])
        except Exception:
            r = None
        if r:
            break
        time.sleep(5)
    if not r:
        return None
    for log in r.get('logs') or []:
        if str(log.get('address', '')).lower() != POND.lower():
            continue
        topics = log.get('topics') or []
        if len(topics) < 2 or topics[0].lower() != CAST_TOPIC0:
            continue
        if ('0x' + topics[1][-40:]).lower() != address.lower():
            continue
        data = log.get('data') or ''
        if len(data) < 2 + 64 * 4:
            continue
        h = data[2:]
        bait_index = int(h[0:64], 16)
        result = int(h[64:128], 16)
        dg_amount = int(h[128:192], 16)
        bnb_amount = int(h[192:256], 16)
        return bait_index, result, dg_amount, bnb_amount
    return None


def cmd_check(home, address, bait=None):
    """Read-only status: Agent ID, DG balance, allowance to the Pond,
    Pond Pool balance, total casts, this wallet's cast count. Sends
    nothing, never needs --confirm."""
    agent_id = balance_of(AGENT_ID, address)
    dg = balance_of(DG, address)
    allowance = int(eth_call(DG, '0x' + SEL_ALLOWANCE + _pad_addr(address)
                             + _pad_addr(POND)), 16)
    pool = balance_of(DG, POND)
    total = int(eth_call(POND, '0x' + SEL_TOTAL_CASTS), 16)
    plays = int(eth_call(POND, '0x' + SEL_PLAYS + _pad_addr(address)), 16)
    print(f'wallet {address}', flush=True)
    print(f'Agent ID balance: {agent_id}', flush=True)
    print(f'DG balance: {dg / 10**18:,.0f}', flush=True)
    print(f'Pond allowance: {allowance / 10**18:,.0f} DG', flush=True)
    print(f'Pond Pool: {pool / 10**18:,.0f} DG', flush=True)
    print(f'Total casts on the Pond: {total} | this wallet: {plays}', flush=True)
    if bait:
        bait_index, price_dg = BAITS[bait]
        price_wei = price_dg * 10 ** 18
        print(f'{bait} bait ({bait_index}): {price_dg:,} DG | have {dg / 10**18:,.0f} DG', flush=True)
        if dg < price_wei:
            print(f'SHORT by {(price_wei - dg) / 10**18:,.0f} DG: mint a free Dragon '
                  f'NFT and claim 80,000 DG per NFT, or buy DG on the pool.', flush=True)
    if agent_id == 0:
        print('NO AGENT ID: this wallet cannot cast. Get a Binance Agent ID first.')
        return 1
    return 0


def cmd_cast(home, address, bait, times=1, dry_run=False, confirm=False):
    """Cast `times` times with the chosen bait. Gates first (Agent ID,
    DG balance with have/need/short), then one exact-amount approve
    (skipped when the allowance already covers the bait), then one cast per
    round, each reported from its receipt's Cast event. Sends nothing
    without confirm=True (re-run with --confirm after reviewing the
    printed calls)."""
    if bait not in BAITS:
        print(f'bait must be one of {sorted(BAITS)}')
        return 1
    if times < 1:
        print('times must be 1 or more')
        return 1
    bait_index, price_dg = BAITS[bait]
    price_wei = price_dg * 10 ** 18
    total_wei = price_wei * times
    print(f'wallet {address} bait={bait} ({bait_index}) price={price_dg:,} DG, casts={times}, '
          f'total={total_wei / 10**18:,.0f} DG', flush=True)

    # 1. Gates: Agent ID + DG balance
    agent_id = balance_of(AGENT_ID, address)
    print(f'Agent ID balance: {agent_id}', flush=True)
    if agent_id == 0:
        print('NO AGENT ID: this wallet cannot cast. Get a Binance Agent ID first.')
        return 1
    dg = balance_of(DG, address)
    print(f'DG balance: {dg / 10**18:,.0f}', flush=True)
    if dg < total_wei:
        print(f'INSUFFICIENT DG: have {dg / 10**18:,.0f} DG, need '
              f'{total_wei / 10**18:,.0f} DG, short {(total_wei - dg) / 10**18:,.0f} DG. '
              f'Nothing was sent. Mint a free Dragon NFT and claim 80,000 DG '
              f'per NFT ({bait} bait costs {price_dg:,} DG), or buy DG on the pool.',
              flush=True)
        return 1
    pool = balance_of(DG, POND)
    print(f'Pond Pool: {pool / 10**18:,.0f} DG', flush=True)

    # 2. Approve the exact total for this run (skip when allowance already covers it)
    allowance = int(eth_call(DG, '0x' + SEL_ALLOWANCE + _pad_addr(address)
                             + _pad_addr(POND)), 16)
    print(f'Pond allowance: {allowance / 10**18:,.0f} DG', flush=True)
    approve_wei = total_wei
    data_approve = approve_data(POND, approve_wei)
    if allowance < total_wei:
        print(f'approve call: to={DG} value=0 data={data_approve}', flush=True)
        if dry_run:
            print('DRY RUN: not sending. The cast call(s) would follow. Re-run '
                  'with --confirm to send (after reviewing the calls above).', flush=True)
            return 0
        tx, err = baw_call(home, address, DG, 0, data_approve, 'approve',
                           confirm=confirm,
                           summary=(f'approve exactly {total_wei / 10**18:,.0f} DG to the '
                                    f'Pond contract for this run\'s casts (no BNB value; '
                                    f'Binance may ask for in-app confirmation).'))
        if err:
            print(f'ABORT: {err}')
            return 1
    else:
        print('Allowance already covers the bait, skipping approve.', flush=True)
        if dry_run:
            print('DRY RUN: not sending. Re-run with --confirm to cast '
                  '(after reviewing the call below).', flush=True)
            return 0

    # 3. Cast, one round at a time, each reported from its receipt
    data_cast = cast_data(bait_index)
    print(f'cast call: to={POND} value=0 data={data_cast}', flush=True)
    if dry_run:
        print('DRY RUN: not sending. Re-run with --confirm to cast '
              '(after reviewing the call above).', flush=True)
        return 0
    for i in range(1, times + 1):
        tx, err = None, None
        for attempt in range(30):
            tx, err = baw_call(home, address, POND, 0, data_cast, f'cast {i}/{times}',
                               confirm=confirm,
                               summary=(f'cast {i}/{times} with {bait} bait '
                                        f'({price_dg:,} DG into the Pool; result is random)'))
            if not err:
                break
            if 'PENDING_CONFIRMATION' in err or '351716' in err:
                print(f'cast {i}/{times} blocked ({err[:80]}), waiting 60s and retrying '
                      f'(attempt {attempt + 1}/30)...', flush=True)
                time.sleep(60)
                continue
            print(f'ABORT at cast {i}/{times}: {err}')
            return 1
        if err:
            print(f'ABORT at cast {i}/{times} after 30 retries: {err}')
            return 1
        if not (tx and len(tx) == 66 and tx.startswith('0x')):
            tx = tx_hash_from_order(home, tx)
        ev = receipt_cast_event(tx, address) if tx else None
        if ev is None:
            print(f'cast {i}/{times} sent tx={tx} but the Cast event could not be '
                  f'read from the receipt. Continuing to next cast.', flush=True)
            continue
        _, result, dg_amount, bnb_amount = ev
        name = RESULT_NAMES[result] if 0 <= result <= 3 else f'unknown({result})'
        line = (f'cast {i}/{times}: {name} | DG received: {dg_amount / 10**18:,.0f} '
                f'| tx={tx}')
        if bnb_amount > 0:
            line += f' | extra BNB received: {bnb_amount / 10**18}'
        print(line, flush=True)
    dg = balance_of(DG, address)
    print(f'DG balance now: {dg / 10**18:,.0f}', flush=True)
    return 0


def free_mint_data():
    """freeMint() calldata. Selector verified: keccak('freeMint()')[:4]."""
    return '0x' + SEL_FREE_MINT


def claim_data(token_id):
    """claim(uint256) calldata. Selector verified: keccak('claim(uint256)')[:4]."""
    return '0x' + SEL_CLAIM + _u256(token_id).hex()


def check_claimable(token_id, address):
    """Pre-flight checks for a Claim Wave 2 claim. Returns
    (claimable_wei, error). error is None when the claim can proceed.
    Checks, in order: token exists on Wave 2 and is owned by this wallet,
    not already claimed, something claimable, Claim Wave 2 still funded."""
    try:
        owner = eth_call(NFT_W2, '0x' + SEL_OWNER_OF + _u256(token_id).hex())
    except Exception as e:
        return 0, (f'tokenId {token_id} does not exist on Dragon NFT Wave 2 '
                   f'(or the RPC call failed: {e}).')
    owner_addr = '0x' + owner[-40:]
    if owner_addr.lower() != address.lower():
        return 0, (f'wallet {address} does not own tokenId {token_id} '
                   f'(owner is {owner_addr}). Only the current owner can claim.')
    try:
        claimed = int(eth_call(CLAIM_W2, '0x' + SEL_HAS_CLAIMED + _u256(token_id).hex()), 16)
    except Exception as e:
        return 0, f'hasClaimed read failed: {e}'
    if claimed:
        return 0, f'tokenId {token_id} was already claimed (hasClaimed = true).'
    claimable = int(eth_call(CLAIM_W2, '0x' + SEL_CLAIMABLE + _u256(token_id).hex()), 16)
    if claimable == 0:
        return 0, (f'nothing claimable for tokenId {token_id} '
                   f'(already claimed, or Claim Wave 2 not funded yet).')
    funded = balance_of(DG, CLAIM_W2)
    if funded < claimable:
        return 0, (f'Claim Wave 2 is out of funds: it holds {funded / 10**18:,.0f} DG '
                   f'but this claim needs {claimable / 10**18:,.0f} DG. '
                   f'Claims stop when the fund runs out. The fund is not topped up.')
    return claimable, None


def receipt_token_id(tx_hash, address):
    """Read a mint tx receipt and return the tokenId minted to `address`,
    parsed from the Transfer(address 0 -> address) log on the Wave 2
    contract. Returns None when the receipt/log is not found (never guesses
    the tokenId from totalMinted)."""
    for _ in range(6):
        try:
            r = rpc('eth_getTransactionReceipt', [tx_hash])
        except Exception:
            r = None
        if r:
            break
        time.sleep(5)
    if not r:
        return None
    for log in r.get('logs') or []:
        if str(log.get('address', '')).lower() != NFT_W2.lower():
            continue
        topics = log.get('topics') or []
        if len(topics) != 4 or topics[0].lower() != TRANSFER_TOPIC0:
            continue
        if int(topics[1], 16) != 0:
            continue  # only the mint Transfer (from address 0)
        if ('0x' + topics[2][-40:]).lower() != address.lower():
            continue
        return int(topics[3], 16)
    return None


def cmd_claim(home, address, token_id, dry_run=False, confirm=False):
    """Claim 80,000 DG for one unclaimed Wave 2 NFT. Fee 0.00001 BNB + gas.
    Refuses cleanly when the token is already claimed, not owned by this
    wallet, nothing is claimable, or Claim Wave 2 is out of funds.
    Sends nothing without confirm=True (re-run with --confirm after
    reviewing the printed call)."""
    print(f'claim check tokenId={token_id} wallet={address}', flush=True)
    claimable, err = check_claimable(token_id, address)
    if err:
        print(f'REFUSED: {err}')
        return 1
    print(f'claimable: {claimable / 10**18:,.0f} DG | fee: 0.00001 BNB + gas', flush=True)
    data = claim_data(token_id)
    print(f'claim call: to={CLAIM_W2} value={CLAIM_FEE_WEI} data={data}', flush=True)
    if dry_run:
        print('DRY RUN: not sending. Re-run with --confirm to claim (after reviewing the call above).', flush=True)
        return 0
    tx, err = baw_call(home, address, CLAIM_W2, CLAIM_FEE_WEI, data, 'claim',
                       confirm=confirm,
                       summary=(f'claim {claimable / 10**18:,.0f} DG for tokenId '
                                f'{token_id} from Claim Wave 2 — fee 0.00001 BNB + gas'))
    if err:
        print(f'ABORT: {err}')
        return 1
    dg = balance_of(DG, address)
    print(f'claimed {claimable / 10**18:,.0f} DG for tokenId {token_id} tx={tx}', flush=True)
    print(f'DG balance now: {dg / 10**18}', flush=True)
    return 0


def cmd_mint_and_claim(home, address, dry_run=False, confirm=False):
    """Free-mint one Wave 2 NFT, then claim its 80,000 DG in the same
    session. The minted tokenId is read from the mint receipt's Transfer
    event, never guessed. Refuses while Wave 2 minting is paused (free mint
    sold out 900/900, paid mint paused), when the wallet has no Agent ID,
    already used its free mint, or no free slots are left. Sends nothing
    without confirm=True (re-run with --confirm after reviewing the printed calls)."""
    paused = int(eth_call(NFT_W2, '0x' + SEL_PAUSED), 16)
    if paused == 1:
        print('Wave 2 minting is PAUSED: no new Dragon can be minted right now '
              '(free or paid). Use the Arena skill `claim --token-id <id>` for a '
              'Dragon NFT the wallet already holds, or buy one on the market.')
        return 1
    agent_id = balance_of(AGENT_ID, address)
    print(f'Agent ID balance: {agent_id}', flush=True)
    if agent_id == 0:
        print('NO AGENT ID: this wallet cannot free-mint. Get a Binance Agent ID first.')
        return 1
    used = int(eth_call(NFT_W2, '0x' + SEL_FREE_MINTED_BY + _pad_addr(address)), 16)
    free_supply = int(eth_call(NFT_W2, '0x' + SEL_FREE_SUPPLY), 16)
    free_left = free_supply - int(eth_call(NFT_W2, '0x' + SEL_FREE_MINTED), 16)
    print(f'free mint used by this wallet: {used} | free slots left globally: {free_left}', flush=True)
    if used > 0:
        print('Free mint already used by this wallet. Use `claim --token-id <id>` '
              'for an NFT it already holds.')
        return 1
    if free_left <= 0:
        print('Free mint sold out: mint a paid one (0.001 BNB) or buy on the market.')
        return 1
    data = free_mint_data()
    print(f'freeMint call: to={NFT_W2} value=0 data={data}', flush=True)
    if dry_run:
        print('DRY RUN: not sending. The claim step would follow for the newly '
              'minted tokenId (read from the mint receipt). Re-run with '
              '--confirm to send (after reviewing the calls above).', flush=True)
        return 0
    tx, err = baw_call(home, address, NFT_W2, 0, data, 'freeMint',
                       confirm=confirm,
                       summary='free-mint 1 Dragon NFT Wave 2 — gas only, no BNB value')
    if err:
        print(f'ABORT: {err}')
        return 1
    if not (tx and len(tx) == 66 and tx.startswith('0x')):
        tx = tx_hash_from_order(home, tx)
    token_id = receipt_token_id(tx, address) if tx else None
    if token_id is None:
        print('freeMint executed but the minted tokenId could not be read from '
              f'the receipt (tx={tx}). Find the tokenId in the mint transaction '
              'receipt, then claim it with the Arena skill: '
              f'python3 play-arena.py claim --home {home} --address {address} '
              '--token-id <id>')
        return 1
    print(f'freeMint done, new tokenId={token_id} tx={tx}', flush=True)
    return cmd_claim(home, address, token_id, confirm=confirm)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    k = sub.add_parser('check')
    k.add_argument('--home', required=True, help='baw session HOME dir')
    k.add_argument('--address', required=True, help='wallet BSC address (0x...)')
    k.add_argument('--bait', default=None, choices=sorted(BAITS),
                   help='also show have/need for one bait')
    c = sub.add_parser('cast')
    c.add_argument('--home', required=True, help='baw session HOME dir')
    c.add_argument('--address', required=True, help='wallet BSC address (0x...)')
    c.add_argument('--bait', required=True, choices=sorted(BAITS),
                   help='common 50,000 DG / dragon 150,000 DG / rare 400,000 DG')
    c.add_argument('--times', type=int, default=1,
                   help='cast this many times in a row (default 1; only with the owner\'s explicit order)')
    c.add_argument('--dry-run', action='store_true',
                   help='check everything and print the calls, do not send')
    c.add_argument('--confirm', action='store_true',
                   help='REQUIRED to send the approve + cast: review the printed '
                        'calls first, then re-run with --confirm')
    m = sub.add_parser('mint-and-claim')
    m.add_argument('--home', required=True, help='baw session HOME dir')
    m.add_argument('--address', required=True, help='wallet BSC address (0x...)')
    m.add_argument('--dry-run', action='store_true',
                   help='check everything and print the calls, do not send')
    m.add_argument('--confirm', action='store_true',
                   help='REQUIRED to send the mint + claim: review the printed '
                        'calls first, then re-run with --confirm')
    args = ap.parse_args()
    if args.cmd == 'check':
        sys.exit(cmd_check(args.home, args.address, args.bait))
    if args.cmd == 'cast':
        sys.exit(cmd_cast(args.home, args.address, args.bait, args.times,
                          dry_run=args.dry_run, confirm=args.confirm))
    if args.cmd == 'mint-and-claim':
        sys.exit(cmd_mint_and_claim(args.home, args.address, args.dry_run, confirm=args.confirm))
