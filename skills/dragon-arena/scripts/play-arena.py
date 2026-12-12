#!/usr/bin/env python3
"""Dragon Arena helper: play one wallet through a full match and settle if won.

Usage:
  python3 play-arena.py play --home <baw-session-HOME> --address <0x...> --queue-id <N> --confirm
  python3 play-arena.py claim --home <baw-session-HOME> --address <0x...> --token-id <N> --confirm
  python3 play-arena.py mint-and-claim --home <baw-session-HOME> --address <0x...> --confirm

  claim: claim 80,000 DG for one unclaimed Wave 2 NFT (fee 0.00001 BNB + gas).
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
  1. Connects to wss://dragon-arena-server.onrender.com, signs the login
     with EIP712 through `baw sign-message` (no private keys here).
  2. Sends join {queueId}, waits for match_found, answers every your_turn
     with a move (atk; heal when own HP is low).
  3. On match_end, if this wallet won (or the match is a draw), builds the
     settle calldata and sends it through `baw contract-call` (preview first,
     then execute). queueIds are sent in the exact order the server gave them
     in match_end — never sorted, or the server signature fails on-chain.

Requires: baw CLI (npx @binance/agentic-wallet), signed in, Developer Mode on.
Python deps: websocket-client (pip install websocket-client).
"""
import argparse
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.request

# websocket-client is vendored next to this script (vendor/websocket).
# System-wide pip installs are wiped when the VM is replaced, so prefer
# the vendored copy: put vendor/ first on sys.path.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import websocket

WS_URL = os.environ.get('ARENA_WS', 'wss://dragon-arena-server.onrender.com')
ARENA = '0x763040B78FDCDa6607fa3f2cd60AD38cb48d2F04'
SETTLE_SELECTOR = 'a7f964d8'
DG = '0x28BeC6903a7b956b9789ca6C20377B4e169C0ee8'
NFT_W1 = '0xfC191B76041498B14dCAE3c802Af3389C74263e6'
NFT_W2 = '0x54920CE121F9398E2e52efE3C6c2C114348D6608'
CLAIM_W2 = '0xC17C7Fe3DFc84Cee6F76B55EB5324f573adDE916'
CLAIM_W1 = '0x9327120b8777cD4aCB1d17e98119f56ffba4a429'
AGENT_ID = '0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F'
CLAIM_FEE_WEI = 10 ** 13  # 0.00001 BNB
WAGER_TIERS = [5000, 10000, 20000, 50000, 100000, 200000]
TOKEN_ID_OFFSET = 1005  # first Wave 2 tokenId = 1006

RPCS = [
    'https://bsc-dataseed.bnbchain.org',
    'https://bsc-dataseed1.bnbchain.org',
    'https://bsc-rpc.publicnode.com',
]

SEL_BALANCE_OF = '70a08231'
SEL_FREE_MINTED_BY = 'dd4d2233'
SEL_FREE_MINTED = 'd10a1a2b'
SEL_TOTAL_MINTED = 'a2309ff8'
SEL_CLAIMABLE = 'd1d58b25'
SEL_HAS_CLAIMED = 'ce516507'
SEL_OWNER_OF = '6352211e'
SEL_FREE_SUPPLY = '9858cf19'
SEL_QUEUE_COUNTER = '61e13a15'
SEL_FREE_MINT = '5b70ea9f'
SEL_PAUSED = '5c975abb'  # keccak('paused()')[:4], verified with cast
SEL_CLAIM = '379607f5'
SEL_APPROVE = '095ea7b3'
SEL_ALLOWANCE = 'dd62ed3e'
SEL_JOIN_QUEUE = 'd8475578'

# Exact approval: approve only the exact wager of this match, never more.
# No unlimited approval is ever requested (hackathon safety rule, 05/12/2026).


def baw(home, *args, timeout=120):
    env = dict(os.environ)
    env['HOME'] = home
    r = subprocess.run(['npx', '--yes', '@binance/agentic-wallet@1.12.0'] + list(args),
                       capture_output=True, text=True, env=env, timeout=timeout)
    return r.stdout.strip(), r.stderr.strip()


def _full_sig(sig, recovery):
    """baw returns a 64-byte signature (r||s) + a separate signatureRecovery.
    A complete ECDSA signature needs 65 bytes: r||s||v, v = 27 + recovery."""
    s = sig if sig.startswith('0x') else '0x' + sig
    h = s[2:]
    if len(h) == 128:
        try:
            v = 27 + int(str(recovery), 16)
        except Exception:
            v = 28
        return s + format(v, '02x')
    return s


def sign_login(home, address, nonce):
    """Sign the Arena login with EIP712 (baw only signs EIP712).
    Domain + types must match the server exactly."""
    msg_text = f'Dragon Arena login {nonce} | dragonarenabsc.xyz | chain 56'
    typed = {
        'types': {
            'EIP712Domain': [
                {'name': 'name', 'type': 'string'},
                {'name': 'version', 'type': 'string'},
                {'name': 'chainId', 'type': 'uint256'},
                {'name': 'verifyingContract', 'type': 'address'},
            ],
            'Login': [{'name': 'text', 'type': 'string'}],
        },
        'primaryType': 'Login',
        'domain': {'name': 'Dragon Arena', 'version': '1', 'chainId': 56,
                   'verifyingContract': ARENA},
        'message': {'text': msg_text},
    }
    wrapper = {'jsonrpc': '2.0', 'id': 1, 'method': 'eth_signTypedData_v4',
               'params': [address, typed]}
    out, err = baw(home, 'sign-message', 'preview', '--binanceChainId', '56',
                   '--message', json.dumps(wrapper), '--signType', 'EIP712', '--json')
    try:
        d = json.loads(out)
    except Exception:
        return None, f'preview unparsable: {out[:300]} {err[:200]}'
    if not d.get('success'):
        return None, f"preview failed: {d.get('error')}"
    req = d['data']['requestId']
    print(f'  sign preview ok req={req} requireConfirmation={d["data"].get("requireConfirmation")}', flush=True)
    out2, err2 = baw(home, 'sign-message', 'execute', '--requestId', req, '--json')
    try:
        d2 = json.loads(out2)
    except Exception:
        return None, f'execute unparsable: {out2[:300]} {err2[:200]}'
    if not d2.get('success'):
        return None, f"execute failed: {d2.get('error')}"
    if d2['data'].get('status') == 'PENDING_CONFIRMATION':
        return None, 'PENDING_CONFIRMATION (needs tap in Binance app)'
    sig = d2['data'].get('signature')
    if sig:
        return _full_sig(sig, d2['data'].get('signatureRecovery')), None
    order_id = d2['data'].get('orderId')
    out3, err3 = baw(home, 'sign-message', 'result', '--order-id', order_id, '--json')
    try:
        d3 = json.loads(out3)
    except Exception:
        return None, f'result unparsable: {out3[:300]} {err3[:200]}'
    sig = d3.get('data', {}).get('signature')
    if not sig:
        return None, f'no signature in result: {out3[:400]}'
    return _full_sig(sig, d3.get('data', {}).get('signatureRecovery')), None


def settle_calldata(match_id, queue_ids, winners, is_draw, signature):
    """Build settle(uint256,uint256[],address[],bool,bytes) calldata by hand.
    Head = 5 slots: matchId, offset(queueIds), offset(winners), isDraw,
    offset(signature). Offsets are measured from the start of the args.
    queueIds MUST stay in the exact order the server sent them (match-player
    order) — the server signs the digest over that order, so sorting them
    breaks the signature ("bad server sig")."""
    def u256(n):
        return int(n).to_bytes(32, 'big')
    def addr(a):
        a = a[2:] if a.startswith('0x') else a
        return bytes(12) + bytes.fromhex(a)
    sig = bytes.fromhex(signature[2:] if signature.startswith('0x') else signature)
    q = [int(x) for x in queue_ids]
    w = list(winners)
    off_q = 5 * 32
    off_w = off_q + 32 + 32 * len(q)
    off_s = off_w + 32 + 32 * len(w)
    head = u256(match_id) + u256(off_q) + u256(off_w) + u256(1 if is_draw else 0) + u256(off_s)
    tail_q = u256(len(q)) + b''.join(u256(x) for x in q)
    tail_w = u256(len(w)) + b''.join(addr(x) for x in w)
    tail_s = u256(len(sig)) + sig + b'\x00' * ((-len(sig)) % 32)
    data = bytes.fromhex(SETTLE_SELECTOR) + head + tail_q + tail_w + tail_s
    assert len(data) == 4 + 5 * 32 + 32 + 32 * len(q) + 32 + 32 * len(w) + 32 + len(sig) + ((-len(sig)) % 32)
    return '0x' + data.hex()


def settle(home, address, match_end, confirm=False):
    """Send settle() through baw (preview -> execute). Returns 0 on success.
    Without confirm=True nothing is sent: the call is printed and the
    command refuses, so the user reviews it first and re-runs with
    --confirm."""
    match_id = int(match_end['matchId'])
    queue_ids = [int(x) for x in match_end['queueIds']]
    winners = list(match_end.get('winners') or [])
    is_draw = bool(match_end.get('isDraw'))
    sig = match_end['signature']
    data = settle_calldata(match_id, queue_ids, winners, is_draw, sig)
    print(f'settle matchId={match_id} queueIds={queue_ids} winners={winners} isDraw={is_draw}', flush=True)
    print(f'settle: pay the winner(s) 95% of the pot on Arena {ARENA}, value=0 BNB, gas only', flush=True)
    print(f'settle calldata: {data}', flush=True)
    if not confirm:
        print('NOT SENDING: re-run with --confirm after reviewing the settle call above.')
        return 1
    out, err = baw(home, 'contract-call', 'preview', '--binanceChainId', '56',
                   '--from', address, '--to', ARENA, '--value', '0',
                   '--inputData', data, '--gasLimit', '500000', '--json')
    try:
        d = json.loads(out)
    except Exception:
        print(f'settle preview unparsable: {out[:400]} {err[:200]}')
        return 1
    if not d.get('success'):
        print(f"settle preview failed: {d.get('error')}")
        return 1
    req = d['data']['requestId']
    print(f'settle preview ok req={req}', flush=True)
    out2, err2 = baw(home, 'contract-call', 'execute', '--requestId', req, '--json')
    try:
        d2 = json.loads(out2)
    except Exception:
        print(f'settle execute unparsable: {out2[:400]} {err2[:200]}')
        return 1
    if not d2.get('success'):
        print(f"settle execute failed: {d2.get('error')}")
        return 1
    if d2['data'].get('status') == 'PENDING_CONFIRMATION':
        print('settle PENDING_CONFIRMATION: confirm in the Binance app')
        return 1
    order_id = d2['data'].get('orderId')
    tx = d2['data'].get('txHash') or d2['data'].get('transactionHash')
    print(f'settle executed, orderId={order_id} tx={tx}', flush=True)
    return 0


def cmd_play(home, address, queue_id, confirm=False):
    ws = websocket.create_connection(WS_URL, timeout=30)
    welcome = json.loads(ws.recv())
    assert welcome['type'] == 'welcome', welcome
    nonce = welcome['nonce']
    print(f'welcome nonce={nonce}', flush=True)
    sig, err = sign_login(home, address, nonce)
    if err:
        print(f'AUTH FAILED: {err}')
        ws.close()
        return 1
    ws.send(json.dumps({'type': 'auth', 'address': address, 'signature': sig}))
    reply = json.loads(ws.recv())
    print(f'auth reply: {reply}', flush=True)
    if reply.get('type') == 'error' and reply.get('code') == 'bad_auth' and len(sig) == 132:
        flipped = sig[:-2] + ('1b' if sig[-2:] == '1c' else '1c')
        print('retrying auth with flipped v...', flush=True)
        ws.send(json.dumps({'type': 'auth', 'address': address, 'signature': flipped}))
        reply = json.loads(ws.recv())
        print(f'auth retry reply: {reply}', flush=True)
    if reply.get('type') != 'authed':
        print(f'AUTH REJECTED: {reply}')
        ws.close()
        return 1
    ws.send(json.dumps({'type': 'join', 'queueId': int(queue_id)}))
    print(f'sent join queueId={queue_id}', flush=True)
    result = None
    my_hp = None
    deadline = time.time() + 3600  # 60 min cap (queue wait + match)
    while time.time() < deadline:
        ws.settimeout(2)
        try:
            raw = ws.recv()
        except Exception:
            continue
        m = json.loads(raw)
        t = m.get('type')
        print(f'{t}: {json.dumps(m)[:400]}', flush=True)
        if t == 'match_found':
            # remember own HP if present in the payload
            for p in m.get('players', []) or []:
                if str(p.get('address', '')).lower() == address.lower():
                    my_hp = p.get('hp')
        elif t == 'your_turn':
            if isinstance(m.get('hp'), dict):
                my_hp = m['hp'].get(address.lower(), m['hp'].get(address))
            kind = 'heal' if (isinstance(my_hp, (int, float)) and my_hp <= 30) else 'atk'
            ws.send(json.dumps({'type': 'move', 'matchId': m['matchId'], 'kind': kind}))
            print(f'sent move {kind} matchId={m["matchId"]}', flush=True)
        elif t == 'match_end':
            result = m
            break
        elif t == 'error':
            print(f'ERROR msg: {m}', flush=True)
    try:
        ws.close()
    except Exception:
        pass
    if not result:
        print('no match_end within 60 min')
        return 1
    out_path = f'match-result-{queue_id}.json'
    with open(out_path, 'w') as f:
        json.dump(result, f, indent=2)
    print(f'saved to {out_path}')
    winners = [w.lower() for w in (result.get('winners') or [])]
    if result.get('isDraw') or address.lower() in winners:
        print('this wallet settles the match', flush=True)
        return settle(home, address, result, confirm=confirm)
    print('this wallet did not win; winner settles')
    return 0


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
                   '--inputData', data, '--gasLimit', '500000', '--json')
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
        return None, f'{label} execute unparsable: {out2[:300]} {err2[:200]}'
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


TRANSFER_TOPIC0 = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
CLAIM_DG_WEI = 80_000 * 10 ** 18  # 80,000 DG per Wave 2 NFT


def claim_data(token_id):
    """claim(uint256) calldata. Selector verified: keccak('claim(uint256)')[:4]."""
    return '0x' + SEL_CLAIM + _u256(token_id).hex()


def free_mint_data():
    """freeMint() calldata. Selector verified: keccak('freeMint()')[:4]."""
    return '0x' + SEL_FREE_MINT


def check_claimable(token_id, address):
    """Pre-flight checks for a Claim Wave 2 claim. Returns
    (claimable_wei, error). error is None when the claim can proceed.
    Checks, in order: token exists on Wave 2 and is owned by this wallet,
    not already claimed, something claimable, Claim Wave 2 still funded."""
    try:
        owner = eth_call(NFT_W2, '0x' + SEL_OWNER_OF + _u256(token_id).hex())
    except Exception as e:
        return 0, (f'tokenId {token_id} does not exist on Dragon NFT Wave 2 '
                   f'(or the RPC call failed: {e}). Wave 1 NFTs claim from '
                   f'Claim Wave 1 {CLAIM_W1}, not with this command.')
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


def tx_hash_from_order(home, order_id):
    # baw has no `contract-call result` subcommand, so an orderId cannot be
    # resolved to a tx hash afterwards. Callers already handle None by
    # reporting "could not be read". Kept for call-site compatibility.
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
    print(f'DG balance now: {dg / 10**18:,.0f}', flush=True)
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
              '(free or paid). Use `claim --token-id <id>` for a Dragon NFT the '
              'wallet already holds, or buy one on the market.')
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
              'receipt, then run: '
              f'python3 play-arena.py claim --home {home} --address {address} '
              '--token-id <id>')
        return 1
    print(f'freeMint done, new tokenId={token_id} tx={tx}', flush=True)
    return cmd_claim(home, address, token_id, confirm=confirm)


def cmd_onboard(home, address, mode, wager_dg, token_id, confirm=False):
    """One command from zero to playing: mint (if needed) -> claim DG
    (if needed) -> approve -> joinQueue -> play -> settle if won.
    Sends nothing without confirm=True (re-run with --confirm after
    reviewing the printed calls)."""
    if mode not in (1, 2, 3):
        print('mode must be 1 (1v1), 2 (2v2) or 3 (3v3)')
        return 1
    if wager_dg not in WAGER_TIERS:
        print(f'wager must be one of {WAGER_TIERS} DG')
        return 1
    wager_wei = wager_dg * 10 ** 18
    print(f'wallet {address} mode={mode} wager={wager_dg} DG', flush=True)

    # 1. Gates: Agent ID + NFT + DG balance
    agent_id = balance_of(AGENT_ID, address)
    print(f'Agent ID balance: {agent_id}', flush=True)
    if agent_id == 0:
        print('NO AGENT ID: this wallet cannot play. Get a Binance Agent ID first.')
        return 1
    nft = balance_of(NFT_W1, address) + balance_of(NFT_W2, address)
    dg = balance_of(DG, address)
    print(f'Dragon NFT balance: {nft} | DG balance: {dg / 10**18}', flush=True)

    # 2. Free mint if no NFT
    if nft == 0:
        paused = int(eth_call(NFT_W2, '0x' + SEL_PAUSED), 16)
        if paused == 1:
            print('Wave 2 minting is PAUSED: this wallet holds no Dragon NFT and no '
                  'new Dragon can be minted right now. Buy one on the market, then '
                  're-run with --token-id <id>.')
            return 1
        used = int(eth_call(NFT_W2, '0x' + SEL_FREE_MINTED_BY + _pad_addr(address)), 16)
        free_left = 900 - int(eth_call(NFT_W2, '0x' + SEL_FREE_MINTED), 16)
        print(f'free mint used by this wallet: {used} | free slots left globally: {free_left}', flush=True)
        if used > 0:
            print('Free mint already used and no NFT held: mint a paid one (0.001 BNB)'
                  ' or buy a Dragon on the market, then re-run with --token-id <id>.')
            return 1
        if free_left <= 0:
            print('Free mint sold out: mint a paid one (0.001 BNB) or buy on the market.')
            return 1
        minted_before = int(eth_call(NFT_W2, '0x' + SEL_TOTAL_MINTED), 16)
        _, err = baw_call(home, address, NFT_W2, 0, '0x' + SEL_FREE_MINT, 'freeMint',
                          confirm=confirm,
                          summary='free-mint 1 Dragon NFT Wave 2 — gas only, no BNB value')
        if err:
            print(f'ABORT: {err}')
            return 1
        token_id = TOKEN_ID_OFFSET + minted_before + 1
        print(f'freeMint done, new tokenId={token_id}', flush=True)

    # 3. Claim DG if balance is short (tokenId only matters here)
    if dg < wager_wei:
        if token_id is None:
            print('DG is short and the wallet already holds a Dragon NFT, but its'
                  ' tokenId is unknown (the contract has no enumeration). Re-run'
                  ' with --token-id <id>. Find it in the mint transaction receipt'
                  ' or on the market site.')
            return 1
        claimable = int(eth_call(CLAIM_W2, '0x' + SEL_CLAIMABLE + _u256(token_id).hex()), 16)
        print(f'claimable for tokenId {token_id}: {claimable / 10**18} DG', flush=True)
        if claimable == 0:
            print('Nothing claimable for this NFT (already claimed, or Claim Wave 2'
                  ' not funded yet). Buy DG on PancakeSwap instead, then re-run.')
            return 1
        data = '0x' + SEL_CLAIM + _u256(token_id).hex()
        _, err = baw_call(home, address, CLAIM_W2, CLAIM_FEE_WEI, data, 'claim',
                          confirm=confirm,
                          summary=(f'claim {claimable / 10**18} DG for tokenId '
                                   f'{token_id} from Claim Wave 2 — fee 0.00001 BNB + gas'))
        if err:
            print(f'ABORT: {err}')
            return 1
        dg = balance_of(DG, address)
        print(f'DG balance after claim: {dg / 10**18}', flush=True)
        if dg < wager_wei:
            print('Still short on DG after claim. Buy more on PancakeSwap, then re-run.')
            return 1

    # 4. Approve the exact wager (skip when allowance already covers it — the
    # approve is what Binance flags for in-app confirmation)
    allowance = int(eth_call(DG, '0x' + SEL_ALLOWANCE + _pad_addr(address)
                             + _pad_addr(ARENA)), 16)
    print(f'Arena allowance: {allowance / 10**18} DG', flush=True)
    if allowance < wager_wei:
        data = '0x' + SEL_APPROVE + _pad_addr(ARENA) + _u256(wager_wei).hex()
        _, err = baw_call(home, address, DG, 0, data, 'approve',
                          confirm=confirm,
                          summary=(f'approve exactly {wager_dg} DG to the Arena '
                                   f'contract for this match (no BNB value; Binance '
                                   f'may ask for in-app confirmation).'))
        if err:
            print(f'ABORT: {err}')
            return 1
    else:
        print('Allowance already covers the wager, skipping approve.', flush=True)
    queue_before = int(eth_call(ARENA, '0x' + SEL_QUEUE_COUNTER), 16)
    seed = secrets.token_bytes(32)
    data = ('0x' + SEL_JOIN_QUEUE + _u256(mode).hex() + _u256(wager_wei).hex()
            + seed.hex())
    _, err = baw_call(home, address, ARENA, 0, data, 'joinQueue',
                      confirm=confirm,
                      summary=(f'join the Arena queue, mode {mode}v{mode}, wager '
                               f'{wager_dg} DG (taken into escrow now; winner gets '
                               f'95% of the pot at settle)'))
    if err:
        print(f'ABORT: {err}')
        return 1
    queue_id = queue_before + 1
    print(f'joined queue, queueId={queue_id}', flush=True)
    return cmd_play(home, address, queue_id, confirm=confirm)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('play')
    p.add_argument('--home', required=True, help='baw session HOME dir')
    p.add_argument('--address', required=True, help='wallet BSC address (0x...)')
    p.add_argument('--queue-id', required=True, type=int)
    p.add_argument('--confirm', action='store_true',
                   help='REQUIRED to send the settle transaction: review the '
                        'printed call first, then re-run with --confirm')
    o = sub.add_parser('onboard')
    o.add_argument('--home', required=True, help='baw session HOME dir')
    o.add_argument('--address', required=True, help='wallet BSC address (0x...)')
    o.add_argument('--mode', type=int, default=1, help='1=1v1, 2=2v2, 3=3v3 (default 1)')
    o.add_argument('--wager', type=int, default=5000, help='DG wager tier (default 5000)')
    o.add_argument('--token-id', type=int, default=None,
                   help='owned Dragon tokenId (needed only if the wallet already holds an NFT)')
    o.add_argument('--confirm', action='store_true',
                   help='REQUIRED to send any transaction (mint/claim/approve/'
                        'joinQueue/settle): review the printed calls first, '
                        'then re-run with --confirm')
    c = sub.add_parser('claim')
    c.add_argument('--home', required=True, help='baw session HOME dir')
    c.add_argument('--address', required=True, help='wallet BSC address (0x...)')
    c.add_argument('--token-id', required=True, type=int,
                   help='Wave 2 tokenId to claim (1006 and up)')
    c.add_argument('--dry-run', action='store_true',
                   help='check everything and print the call, do not send')
    c.add_argument('--confirm', action='store_true',
                   help='REQUIRED to send the claim: review the printed call '
                        'first, then re-run with --confirm')
    m = sub.add_parser('mint-and-claim')
    m.add_argument('--home', required=True, help='baw session HOME dir')
    m.add_argument('--address', required=True, help='wallet BSC address (0x...)')
    m.add_argument('--dry-run', action='store_true',
                   help='check everything and print the calls, do not send')
    m.add_argument('--confirm', action='store_true',
                   help='REQUIRED to send the mint + claim: review the printed '
                        'calls first, then re-run with --confirm')
    args = ap.parse_args()
    if args.cmd == 'play':
        sys.exit(cmd_play(args.home, args.address, args.queue_id, confirm=args.confirm))
    if args.cmd == 'onboard':
        sys.exit(cmd_onboard(args.home, args.address, args.mode, args.wager, args.token_id, confirm=args.confirm))
    if args.cmd == 'claim':
        sys.exit(cmd_claim(args.home, args.address, args.token_id, args.dry_run, confirm=args.confirm))
    if args.cmd == 'mint-and-claim':
        sys.exit(cmd_mint_and_claim(args.home, args.address, args.dry_run, confirm=args.confirm))
