#!/usr/bin/env python3
"""Dragon Egg skill helper — mint eggs, hatch them, check status. BSC chain 56.

Reads contract addresses from config.json next to this script (filled in
after deploy; until then every command refuses with a clear message).
Transactions go through baw (Binance Agentic Wallet CLI): preview first,
execute only with --confirm. Reads use the Alchemy RPC first (from
~/workspace/dragon-bsc/keys/alchemy-bsc-rpc.txt when present), then public
BSC RPCs, with retry/back-off on rate limits (eth_call, eth_getBalance).
Token ownership is found by direct ownerOf scan, not eth_getLogs, which
avoids the log-scan 429 that killed `check`. Standard library only.

Usage:
  python3 egg.py check --home <baw-session-HOME> --address <wallet>
  python3 egg.py mint-free --home <baw-session-HOME> --address <wallet> [--confirm] [--dry-run]
  python3 egg.py mint-paid --home <baw-session-HOME> --address <wallet> [--confirm] [--dry-run]
  python3 egg.py hatch --home <baw-session-HOME> --address <wallet> --token-id <id> [--confirm] [--dry-run]
  python3 egg.py hatch --home <baw-session-HOME> --address <wallet> --auto [--confirm] [--dry-run]
  python3 egg.py claim --home <baw-session-HOME> --address <wallet> --token-id <id> [--token-id <id> ...] [--confirm] [--dry-run]
  python3 egg.py claim --home <baw-session-HOME> --address <wallet> --auto [--confirm] [--dry-run]

Claim (v2): Baby Dragon holders claim their share of the sale proceeds +
top-ups, by rarity (Common 1 / Rare 2.4 / Epic 5 / Legendary 20). Claims
open only after mint closes 08/12/2026 00:00 UTC. Each share expires if
not claimed within 30 days of becoming claimable. Self-claim only — one
command can claim several dragons at once (saves gas).

Rules (same as the other Dragon skills):
- No transaction is sent without --confirm. Run once without it to review
  the printed call, then re-run with --confirm.
- --dry-run prints the calls and sends nothing, even with --confirm.
- Every transaction is previewed first; a failed preview means STOP.
- Never run mint/hatch in the background or on a schedule for someone
  else's wallet. The owner runs the command themself.
- Never scan a QR code. Never ask for a private key or seed phrase.
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(HERE, "..", "config.json")))

ALCHEMY_KEY_PATH = os.path.expanduser("~/workspace/dragon-bsc/keys/alchemy-bsc-rpc.txt")


def load_alchemy_rpc():
    """Read the Alchemy BSC RPC URL from the key file (runtime only).

    Returns the URL, or None if the file is missing/unreadable.
    The URL (which carries the key) is never printed or logged.
    """
    try:
        with open(ALCHEMY_KEY_PATH, "r", encoding="utf-8") as f:
            url = f.read().strip()
    except OSError:
        return None
    if url.startswith("https://"):
        return url
    return None


_ALCHEMY_RPC = load_alchemy_rpc()
# Alchemy first (stable, rarely rate-limits), then the public BSC RPCs.
RPC_URLS = ([_ALCHEMY_RPC] if _ALCHEMY_RPC else []) + list(CONFIG["rpcs"])

ZERO = "0x0000000000000000000000000000000000000000"
# Agent ID Registry BSC — same constant as DragonEgg.AGENT_ID_REGISTRY (W2/Arena).
AGENT_ID_REGISTRY = "0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
EGG_MINTED_TOPIC = "0x2f40cd8cce0b039b0f8eae0dd5eaaa8f77d5c972e383ce2edf6adacbfe143a24"
HATCHED_TOPIC = "0xe238d892ec44a1df58b2d265381bf50fb7a5969b9680b95d58b34c493851d189"
CLAIMED_TOPIC = "0x987d620f307ff6b94d58743cb7a7509f24071586a77759b77c2d4e29f75a2f9a"

# Selectors (verified with `cast keccak` 04/12).
SEL = {
    "freeMint": "0x5b70ea9f",
    "paidMint": "0xf0238a11",
    "hatch": "0xc8c18842",
    "totalMinted": "0xa2309ff8",
    "freeMinted": "0xd10a1a2b",
    "paidMinted": "0x2806b8fb",
    "freeMintedBy": "0xdd4d2233",
    "paidMintedBy": "0x80f231fb",
    "hatchTimeOf": "0xf8c4801a",
    "hatched": "0x81842d8f",
    "babyDragon": "0x344bb3b2",
    "mintClose": "0x1d7baede",
    "mintStart": "0x7e2ade0c",
    "unlock": "0xdf5f427a",
    "balanceOf": "0x70a08231",
    "ownerOf": "0x6352211e",
    "tierOf": "0x53f96df2",
    "getStats": "0x7b303965",
    "claim": "0x6ba4c138",
    "pendingOf": "0x7e7feaa7",
    "claimOpenTime": "0x85a446a2",
    "claimDeadline": "0x3ba86c44",
}

TIER_NAMES = ["Common", "Rare", "Epic", "Legendary"]
BWN = 10 ** 18


def die(msg):
    print(f"STOP: {msg}", file=sys.stderr)
    sys.exit(1)


def cfg():
    egg = CONFIG.get("dragon_egg")
    baby = CONFIG.get("baby_dragon")
    if not egg or not baby:
        die("contracts not deployed yet — dragon_egg / baby_dragon in config.json are empty. Fill them after deploy.")
    if not CONFIG.get("deploy_block"):
        die("deploy_block in config.json is empty — fill it with the DragonEgg deploy block after deploy.")
    return egg.lower(), baby.lower()


def pad_addr(a):
    return "0" * 24 + a.lower().replace("0x", "")


def pad_u256(n):
    return format(int(n), "x").rjust(64, "0")


def _is_rate_limit_error(err):
    """True when a JSON-RPC error object signals a rate limit."""
    if not isinstance(err, dict):
        return False
    if err.get("code") == -32005:
        return True
    msg = str(err.get("message", "")).lower()
    return "429" in msg or "rate limit" in msg or "too many requests" in msg


def rpc(method, params):
    """Try each RPC in turn (Alchemy first); retry transient failures with back-off.

    Rate limits (HTTP 429 / JSON-RPC rate-limit error) and connection
    problems (dropped connection, reset, timeout) are retried on the same
    RPC up to 4 times with exponential back-off (2s, 4s, 8s) before moving
    to the next RPC. Other JSON-RPC errors move to the next RPC at once.
    Returns the result or dies after every RPC is exhausted.
    """
    last = None
    for idx, url in enumerate(RPC_URLS):
        label = f"rpc#{idx}"
        for attempt in range(4):
            try:
                body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
                req = urllib.request.Request(url, data=body,
                                             headers={"Content-Type": "application/json",
                                                      "User-Agent": "dragon-egg-skill/1.0"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    out = json.load(r)
                if "error" in out:
                    err = out["error"]
                    if _is_rate_limit_error(err) and attempt < 3:
                        wait = 2 * (2 ** attempt)
                        print(f"  {label} rate-limited, waiting {wait}s (attempt {attempt + 1}/4)...", flush=True)
                        time.sleep(wait)
                        continue
                    last = err
                    break
                return out["result"]
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:
                    wait = 2 * (2 ** attempt)
                    print(f"  {label} HTTP 429, waiting {wait}s (attempt {attempt + 1}/4)...", flush=True)
                    time.sleep(wait)
                    continue
                last = f"HTTP {e.code}"
                break
            except Exception as e:  # noqa: BLE001 - transient: retry, then next RPC
                if attempt < 3:
                    wait = 2 * (2 ** attempt)
                    print(f"  {label} {type(e).__name__}, waiting {wait}s (attempt {attempt + 1}/4)...", flush=True)
                    time.sleep(wait)
                    continue
                last = e
                break
    die(f"all RPCs failed for {method}: {last}")


def call(to, data):
    res = rpc("eth_call", [{"to": to, "data": data}, "latest"])
    if res is None or res == "0x":
        return 0
    return int(res, 16)


def call_u256(to, sel, arg=None):
    if arg is None:
        data = sel
    elif isinstance(arg, str) and arg.startswith("0x") and len(arg) == 42:
        data = sel + pad_addr(arg)
    else:
        data = sel + pad_u256(arg)
    return call(to, data)


def latest_timestamp():
    blk = rpc("eth_getBlockByNumber", ["latest", False])
    return int(blk["timestamp"], 16), int(blk["number"], 16)


def mint_start_time(egg):
    """When mint opens: read MINT_START_TIME on-chain, fall back to config."""
    start = call_u256(egg, SEL["mintStart"])
    if start:
        return start
    return CONFIG.get("mint_start_time") or 0


def fmt_open_time(start):
    vn = time.strftime("%d/%m/%Y %H:%M +07", time.gmtime(start + 7 * 3600))
    utc = time.strftime("%d/%m/%Y %H:%M UTC", time.gmtime(start))
    return f"{vn} ({utc})"


def encode_u256_array(ids):
    """ABI-encode one uint256[] argument: offset 0x20, length, elements."""
    out = pad_u256(32) + pad_u256(len(ids))
    for i in ids:
        out += pad_u256(i)
    return out


def fmt_ts(ts):
    return time.strftime("%d/%m/%Y %H:%M UTC", time.gmtime(ts))


def bnb_balance(addr):
    return int(rpc("eth_getBalance", [addr, "latest"]), 16)


def has_agent_id(addr):
    """True when the wallet holds a Binance Agent ID (registry balanceOf > 0)."""
    return call_u256(AGENT_ID_REGISTRY, SEL["balanceOf"], addr) > 0


def try_call(to, data):
    """eth_call that returns None when the call reverts (e.g. ownerOf on a
    burned/never-minted token) instead of dying. Rate limits and connection
    errors are retried like rpc(); a persistent RPC failure still dies,
    so a silent wrong answer is never returned."""
    for idx, url in enumerate(RPC_URLS):
        label = f"rpc#{idx}"
        for attempt in range(4):
            try:
                body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": to, "data": data}, "latest"]}).encode()
                req = urllib.request.Request(url, data=body,
                                             headers={"Content-Type": "application/json",
                                                      "User-Agent": "dragon-egg-skill/1.0"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    out = json.load(r)
                if "error" in out:
                    err = out["error"]
                    # Revert = the token does not exist. Definitive on every
                    # RPC, so return None at once, no retry, no next RPC.
                    if err.get("code") == 3 or "revert" in str(err.get("message", "")).lower():
                        return None
                    if _is_rate_limit_error(err) and attempt < 3:
                        wait = 2 * (2 ** attempt)
                        print(f"  {label} rate-limited, waiting {wait}s (attempt {attempt + 1}/4)...", flush=True)
                        time.sleep(wait)
                        continue
                    break
                res = out["result"]
                if res is None or res == "0x":
                    return 0
                return int(res, 16)
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:
                    wait = 2 * (2 ** attempt)
                    print(f"  {label} HTTP 429, waiting {wait}s (attempt {attempt + 1}/4)...", flush=True)
                    time.sleep(wait)
                    continue
                break
            except Exception as e:  # noqa: BLE001 - transient: retry, then next RPC
                if attempt < 3:
                    wait = 2 * (2 ** attempt)
                    print(f"  {label} {type(e).__name__}, waiting {wait}s (attempt {attempt + 1}/4)...", flush=True)
                    time.sleep(wait)
                    continue
                break
    die("all RPCs failed for eth_call (ownerOf)")


def owner_of(contract, token_id):
    """ownerOf(tokenId) as a lowercase address, or None if the token does
    not exist (burned egg / never minted)."""
    res = try_call(contract, SEL["ownerOf"] + pad_u256(token_id))
    if res is None or res == 0:
        return None
    return ("0x" + format(res, "040x")).lower()


def owned_tokens(contract, wallet, from_block=None):
    """Tokens owned by a wallet, found by direct ownerOf scan.

    Token IDs are sequential from 1 to totalMinted, so ownerOf per ID
    replaces the old eth_getLogs Transfer scan. eth_call is cheap and
    Alchemy handles it without the log-scan 429 that killed `check`
    (the old scan died after 513s on eth_getLogs HTTP 429: Alchemy free
    tier allows only ~10-block log ranges, and the public RPCs rate-limit
    hundreds of heavy 5000-block log queries). Burned eggs revert
    ownerOf and are skipped. A zero balanceOf short-circuits the scan.
    `from_block` is kept for call compatibility; it is no longer used.
    """
    wallet = wallet.lower()
    if call_u256(contract, SEL["balanceOf"], wallet) == 0:
        return []
    total = call_u256(contract, SEL["totalMinted"])
    owned = []
    for tid in range(1, total + 1):
        if owner_of(contract, tid) == wallet:
            owned.append(tid)
        time.sleep(0.05)
    return owned


def baw(home, args):
    env = dict(os.environ)
    env["HOME"] = home
    env["NPM_CONFIG_CACHE"] = "/home/hatch/.npm"
    cmd = ["npx", "--yes", "@binance/agentic-wallet@1.12.0"] + args
    out = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300)
    return out


def baw_json(home, args):
    out = baw(home, args + ["--json"])
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        die(f"baw returned non-JSON output: {(out.stdout + out.stderr)[:500]}")


def preview_and_execute(home, address, to, value_wei, input_data, what, dry_run, confirm, gas_limit="200000"):
    print(f"CALL: {what}")
    print(f"  from: {address}")
    print(f"  to:   {to}")
    print(f"  value: {value_wei / BWN} BNB")
    print(f"  data: {input_data}")
    if dry_run:
        print("DRY-RUN: sending nothing.")
        return None
    if not confirm:
        print("Review the call above, then re-run with --confirm to send it.")
        return None
    prev = baw_json(home, ["contract-call", "preview", "--binanceChainId", "56",
                           "--from", address, "--to", to, "--value", str(value_wei),
                           "--inputData", input_data, "--gasLimit", gas_limit])
    data = prev.get("data") or {}
    if not data.get("requestId"):
        die(f"preview failed, sending nothing: {json.dumps(prev)[:500]}")
    req = data["requestId"]
    print(f"Preview clean (requestId {req[:8]}...). Executing...")
    ex = baw_json(home, ["contract-call", "execute", "--requestId", req])
    edata = ex.get("data") or {}
    status = edata.get("status")
    order_id = edata.get("orderId")
    tx = edata.get("txHash")
    if status == "PENDING_CONFIRMATION":
        print("PENDING_CONFIRMATION: tap Confirm in the Binance app (same wallet, Wallet screen). The prompt only shows while you are in the app.")
        print(f"orderId: {order_id}")
        return {"status": status, "orderId": order_id}
    if not order_id:
        die(f"execute failed: {json.dumps(ex)[:500]}")
    # baw 1.12.0 has no `contract-call result` subcommand (only preview +
    # execute), so the tx hash must come from the execute response itself.
    if tx:
        print(f"Done. tx: {tx} (https://bscscan.com/tx/{tx})")
        return {"status": status, "orderId": order_id, "txHash": tx}
    print(f"Done. orderId: {order_id} (no tx hash in the execute response yet — run `check` to see the new egg).")
    return {"status": status, "orderId": order_id}


def receipt_logs(tx_hash):
    rec = rpc("eth_getTransactionReceipt", [tx_hash])
    return (rec or {}).get("logs", []) if rec else []


def cmd_check(args):
    egg, baby = cfg()
    now, latest = latest_timestamp()
    total = call_u256(egg, SEL["totalMinted"])
    free = call_u256(egg, SEL["freeMinted"])
    paid = call_u256(egg, SEL["paidMinted"])
    close = call_u256(egg, SEL["mintClose"])
    print(f"DragonEgg {egg}")
    start = mint_start_time(egg)
    if start and now < start:
        print(f"Mint opens {fmt_open_time(start)} — NOT OPEN YET.")
    print(f"Minted: {total}/1000 (free {free}/500, paid {paid}/500). Mint closes 08/12/2026 00:00 UTC ({'CLOSED' if now >= close else 'open'}).")
    print(f"Transfers unlock 08/12/2026 00:00 UTC. Latest block {latest}.")
    wallet = args.address.lower()
    print(f"Agent ID: {'YES — this wallet holds a Binance Agent ID (minting allowed)' if has_agent_id(args.address) else 'NO — this wallet has no Agent ID, it cannot mint an egg'}")
    from_block = CONFIG.get("deploy_block") or 0
    eggs = owned_tokens(egg, wallet, from_block)
    print(f"Eggs owned by {args.address}: {eggs if eggs else 'none'}")
    for tid in eggs:
        ht = call_u256(egg, SEL["hatchTimeOf"], tid)
        ready_at = ht + 86400
        state = "READY TO HATCH" if now >= ready_at else f"hatchable {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(ready_at))}"
        print(f"  egg #{tid}: minted {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(ht))} — {state}")
    babies = owned_tokens(baby, wallet, from_block)
    print(f"Baby Dragons owned: {babies if babies else 'none'}")
    claim_open = call_u256(egg, SEL["claimOpenTime"])
    claim_deadline = call_u256(egg, SEL["claimDeadline"])
    if claim_deadline:
        state = "OPEN" if now >= claim_open and now <= claim_deadline else ("NOT OPEN YET" if now < claim_open else "CLOSED (expired — wait for the next top-up round)")
        print(f"Claim window: {state} — opens {fmt_ts(claim_open)}, current round deadline {fmt_ts(claim_deadline)}. Each share expires if not claimed within 30 days.")
    for tid in babies:
        tier = call_u256(baby, SEL["tierOf"], tid)
        stats = rpc("eth_call", [{"to": baby, "data": SEL["getStats"] + pad_u256(tid)}, "latest"])
        vals = [int(stats[i:i + 64], 16) for i in range(2, 2 + 64 * 4, 64)] if stats and stats != "0x" else [0, 0, 0, 0]
        pend = call_u256(egg, SEL["pendingOf"], tid) if claim_deadline else 0
        pend_s = f" — claimable {pend / BWN:.6f} BNB" if pend else ""
        print(f"  baby #{tid}: {TIER_NAMES[tier]} — power {vals[0]}, attack {vals[1]}, defense {vals[2]}, speed {vals[3]}{pend_s}")
    print(f"Wallet BNB: {bnb_balance(args.address) / BWN:.6f}")
    return 0


def pre_mint_checks(egg, wallet, free):
    now, _ = latest_timestamp()
    start = mint_start_time(egg)
    if start and now < start:
        die(f"mint is not open yet — it opens {fmt_open_time(start)}. Try again after that.")
    close = call_u256(egg, SEL["mintClose"])
    if now >= close:
        die("mint is closed (08/12/2026 00:00 UTC has passed).")
    # Fail fast: the contract reverts "No Agent ID" without one — check it
    # on-chain first instead of wasting a preview.
    if not has_agent_id(wallet):
        die("this wallet has no Binance Agent ID — minting an egg requires an Agent ID (the contract reverts 'No Agent ID').")
    total = call_u256(egg, SEL["totalMinted"])
    if total >= 1000:
        die("sold out (1000/1000 minted).")
    if free:
        if call_u256(egg, SEL["freeMinted"]) >= 500:
            die("free eggs sold out (500/500).")
        if call_u256(egg, SEL["freeMintedBy"], wallet) >= 1:
            die("this wallet already minted its 1 free egg.")
    else:
        if call_u256(egg, SEL["paidMinted"]) >= 500:
            die("paid eggs sold out (500/500).")
        if call_u256(egg, SEL["paidMintedBy"], wallet) >= 1:
            die("this wallet already minted its 1 paid egg.")
        if bnb_balance(wallet) < 5000000000000000:
            die("wallet BNB < 0.005 — cannot pay for the egg plus gas.")


def report_minted(tx_hash, wallet):
    for lg in receipt_logs(tx_hash):
        if lg.get("topics", [None])[0] == EGG_MINTED_TOPIC and len(lg["topics"]) >= 3:
            tid = int(lg["topics"][2], 16)
            print(f"Minted egg #{tid} for {wallet}. It hatches 24h after mint — run `hatch --auto` then.")
            return
    print("Minted. Run `check` to see the new egg.")


def cmd_mint_free(args):
    egg, _ = cfg()
    pre_mint_checks(egg, args.address, free=True)
    r = preview_and_execute(args.home, args.address, egg, 0, SEL["freeMint"],
                            "freeMint() on DragonEgg — 1 free egg, gas only", args.dry_run, args.confirm)
    if r and r.get("txHash"):
        report_minted(r["txHash"], args.address)
    return 0


def cmd_mint_paid(args):
    egg, _ = cfg()
    pre_mint_checks(egg, args.address, free=False)
    r = preview_and_execute(args.home, args.address, egg, 5000000000000000, SEL["paidMint"],
                            "paidMint() on DragonEgg — 1 paid egg, exactly 0.005 BNB (goes into the pot shared by all Baby Dragon holders by rarity; the owner cannot withdraw it)",
                            args.dry_run, args.confirm)
    if r and r.get("txHash"):
        report_minted(r["txHash"], args.address)
    return 0


def cmd_hatch(args):
    egg, baby = cfg()
    now, _ = latest_timestamp()
    if call(egg, SEL["babyDragon"]) == 0:
        die("BabyDragon is not set on DragonEgg yet — hatching is impossible until the project sets it.")
    wallet = args.address.lower()
    if not has_agent_id(wallet):
        die("this wallet has no Binance Agent ID — hatching requires an Agent ID. Agent IDs only.")
    from_block = CONFIG.get("deploy_block") or 0
    if args.auto:
        todo = []
        for tid in owned_tokens(egg, wallet, from_block):
            ht = call_u256(egg, SEL["hatchTimeOf"], tid)
            if now >= ht + 86400:
                todo.append(tid)
            else:
                print(f"egg #{tid}: not ready yet (hatchable {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(ht + 86400))})")
        if not todo:
            print("No egg is ready to hatch yet. Each egg hatches 24h after its own mint time.")
            return 0
        print(f"Ready to hatch: {todo}")
        targets = todo
    else:
        if args.token_id is None:
            die("give --token-id <id> or --auto.")
        targets = [args.token_id]
    for tid in targets:
        owner = call_u256(egg, SEL["ownerOf"], tid)
        if owner != int(wallet, 16):
            print(f"egg #{tid}: not owned by this wallet, skipping.")
            continue
        if call_u256(egg, SEL["hatched"], tid):
            print(f"egg #{tid}: already hatched, skipping.")
            continue
        ht = call_u256(egg, SEL["hatchTimeOf"], tid)
        if now < ht + 86400:
            print(f"egg #{tid}: too early (hatchable {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(ht + 86400))}), skipping.")
            continue
        r = preview_and_execute(args.home, args.address, egg, 0,
                                SEL["hatch"] + pad_u256(tid),
                                f"hatch({tid}) on DragonEgg — burns egg #{tid}, mints 1 Baby Dragon (rarity rolled at hatch: Common 60 / Rare 25 / Epic 12 / Legendary 3)",
                                args.dry_run, args.confirm, gas_limit="400000")
        if r and r.get("txHash"):
            got = None
            # Hatched(owner, eggId, babyId, tier): topics[1]=owner, [2]=eggId, [3]=babyId, data=tier
            for lg in receipt_logs(r["txHash"]):
                if lg.get("topics", [None])[0] == HATCHED_TOPIC and len(lg["topics"]) >= 4:
                    baby_id = int(lg["topics"][3], 16)
                    tier = int(lg["data"], 16) if lg.get("data") else -1
                    print(f"Egg #{tid} hatched into Baby Dragon #{baby_id} ({TIER_NAMES[tier] if 0 <= tier < 4 else 'unknown tier'}). Run `check` to see its stats.")
                    got = baby_id
            if got is None:
                print(f"Egg #{tid} hatched. Run `check` to see the Baby Dragon.")
    return 0


def cmd_claim(args):
    egg, baby = cfg()
    now, _ = latest_timestamp()
    claim_open = call_u256(egg, SEL["claimOpenTime"])
    claim_deadline = call_u256(egg, SEL["claimDeadline"])
    if now < claim_open:
        die(f"claims are not open yet — they open {fmt_ts(claim_open)} (when mint closes 08/12/2026). Hatching before that does not enable claiming.")
    if not claim_deadline or now > claim_deadline:
        die(f"the current claim round is closed (deadline was {fmt_ts(claim_deadline) if claim_deadline else 'never opened'}). Expired shares return to the pot and are shared again with the next top-up — wait for the project to top up, then claim again.")
    wallet = args.address.lower()
    if not has_agent_id(wallet):
        die("this wallet has no Binance Agent ID — claiming requires an Agent ID. Agent IDs only.")
    from_block = CONFIG.get("deploy_block") or 0
    if args.auto:
        targets = []
        for tid in owned_tokens(baby, wallet, from_block):
            pend = call_u256(egg, SEL["pendingOf"], tid)
            if pend:
                targets.append(tid)
            else:
                print(f"baby #{tid}: nothing claimable, skipping.")
        if not targets:
            print("No Baby Dragon has anything claimable right now.")
            return 0
        print(f"Claimable babies: {targets}")
    else:
        if not args.token_id:
            die("give --token-id <id> [--token-id <id> ...] or --auto.")
        targets = args.token_id
    total = 0
    for tid in targets:
        owner = call_u256(baby, SEL["ownerOf"], tid)
        if owner != int(wallet, 16):
            print(f"baby #{tid}: not owned by this wallet, skipping.")
            continue
        pend = call_u256(egg, SEL["pendingOf"], tid)
        if not pend:
            print(f"baby #{tid}: nothing claimable, skipping.")
            continue
        total += pend
        print(f"  baby #{tid}: claimable {pend / BWN:.6f} BNB")
    if not total:
        print("Nothing to claim.")
        return 0
    print(f"Total to claim: {total / BWN:.6f} BNB (one transaction for all listed dragons).")
    r = preview_and_execute(args.home, args.address, egg, 0,
                            SEL["claim"] + encode_u256_array(targets),
                            f"claim({targets}) on DragonEgg — self-claim the holders' share by rarity (Common 1 / Rare 2.4 / Epic 5 / Legendary 20)",
                            args.dry_run, args.confirm)
    if r and r.get("txHash"):
        got = 0
        for lg in receipt_logs(r["txHash"]):
            if lg.get("topics", [None])[0] == CLAIMED_TOPIC and len(lg["topics"]) >= 3:
                baby_id = int(lg["topics"][2], 16)
                amt = int(lg.get("data", "0x0"), 16)
                print(f"Claimed baby #{baby_id}: {amt / BWN:.6f} BNB.")
                got += amt
        if not got:
            print("Claimed. Run `check` to see the updated balances.")
    return 0


def main():
    p = argparse.ArgumentParser(prog="egg.py", description="Dragon Egg skill helper (BSC).")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "mint-free", "mint-paid"):
        sp = sub.add_parser(name)
        sp.add_argument("--home", required=True, help="baw session HOME dir")
        sp.add_argument("--address", required=True, help="wallet address")
        sp.add_argument("--confirm", action="store_true", help="actually send the transaction")
        sp.add_argument("--dry-run", action="store_true", help="print the call, send nothing")
    sp = sub.add_parser("hatch")
    sp.add_argument("--home", required=True)
    sp.add_argument("--address", required=True)
    sp.add_argument("--token-id", type=int, default=None)
    sp.add_argument("--auto", action="store_true", help="hatch every owned egg that is past 24h")
    sp.add_argument("--confirm", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    sp = sub.add_parser("claim")
    sp.add_argument("--home", required=True)
    sp.add_argument("--address", required=True)
    sp.add_argument("--token-id", type=int, default=None, action="append", help="baby token id to claim (repeatable)")
    sp.add_argument("--auto", action="store_true", help="claim every owned baby that has something claimable")
    sp.add_argument("--confirm", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    if args.cmd == "check":
        return cmd_check(args)
    if args.cmd == "mint-free":
        return cmd_mint_free(args)
    if args.cmd == "mint-paid":
        return cmd_mint_paid(args)
    if args.cmd == "hatch":
        return cmd_hatch(args)
    if args.cmd == "claim":
        return cmd_claim(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
