#!/usr/bin/env python3
"""Dragon Kingdom one-command player helper, BNB Smart Chain 56.

One command plays every remaining Kingdom trial for today:
  python3 kingdom.py play --home <baw-session-HOME> --address <wallet> [--token-id <BabyDragon id>] [--confirm]

Without --confirm it only reads state and prints the plan. With
--confirm it registers one trial, waits for the target block, settles
inside the 256-block window, then repeats for the next remaining trial.
Re-running is safe: trials left, wallet entry and any pending trial are
checked on-chain first, so a completed step is not sent twice. If BNB
is too low for the planned gas limits, it stops before sending and
prints the estimated shortfall. Standard library only. Transactions go
through baw preview first; a failed preview means STOP.
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(HERE, "..", "config.json")))
BWN = 10 ** 18
ZERO = "0x0000000000000000000000000000000000000000"
SEL = {
    "seasonNumber": "0x97cbf9cf", "isPhase1": "0x584543ca",
    "isOpen": "0x47535d7b", "paused": "0x5c975abb",
    "openingTime": "0xb7a8807c", "phase1EndTime": "0xaa4cfe0f",
    "seasonEndTime": "0x07ac1a53", "getWalletEntry": "0xea45fcae",
    "getWalletTrialsLeft": "0x46e13dac",
    "getWalletTrialsToday": "0xa0b47c16",
    "getDragonStatus": "0x68b42e60",
    "getVirtualDragonStatus": "0x549889f6",
    "pendingTrials": "0xc1afae27", "startTrial": "0xaf7b4949",
    "startTrialVirtual": "0x79433d17", "settleTrial": "0x9328c093",
    "settleTrialVirtual": "0x2f3bce59", "balanceOf": "0x70a08231",
    "ownerOf": "0x6352211e", "handleOf": "0xc50a1514",
}
TRIAL_NAMES = ["Strength", "Intellect", "Luck", "Endurance"]

# --- Keccak-256 (pure python, standard library has only NIST SHA3) ---
_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A,
    0x8000000080008000, 0x000000000000808B, 0x0000000080000001,
    0x8000000080008081, 0x8000000000008009, 0x000000000000008A,
    0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080,
    0x000000000000800A, 0x800000008000000A, 0x8000000080008081,
    0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_RHO = [
    [0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56], [27, 20, 39, 8, 14],
]
_MASK = (1 << 64) - 1


def _rol(x, n):
    return ((x << n) | (x >> (64 - n))) & _MASK if n else x


def keccak256(data):
    rate = 136
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != rate - 1:
        padded.append(0x00)
    padded.append(0x80)
    state = [[0] * 5 for _ in range(5)]
    for off in range(0, len(padded), rate):
        block = padded[off:off + rate]
        for i in range(rate // 8):
            lane = int.from_bytes(block[i * 8:(i + 1) * 8], "little")
            state[i % 5][i // 5] ^= lane
        for rc in _RC:
            c = [state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3]
                 ^ state[x][4] for x in range(5)]
            d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
            for x in range(5):
                for y in range(5):
                    state[x][y] ^= d[x]
            b = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    b[y][(2 * x + 3 * y) % 5] = _rol(state[x][y], _RHO[x][y])
            for x in range(5):
                for y in range(5):
                    state[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y] & _MASK)
                                              & b[(x + 2) % 5][y])
            state[0][0] ^= rc
    out = bytearray()
    while len(out) < 32:
        for i in range(rate // 8):
            out += state[i % 5][i // 5].to_bytes(8, "little")
            if len(out) >= 32:
                break
    return bytes(out[:32])



def die(msg):
    print(f"STOP: {msg}", file=sys.stderr)
    sys.exit(1)


def kingdom_addr():
    addr = CONFIG.get("kingdom")
    if not addr or len(addr) != 42:
        die("kingdom contract in config.json is missing or invalid.")
    return addr.lower()


def pad_addr(a):
    return "0" * 24 + a.lower().replace("0x", "")


def pad_u256(n):
    return format(int(n), "x").rjust(64, "0")


def rpc(method, params):
    last = None
    urls = CONFIG["rpcs"]
    for round_no in range(6):
      for url in urls[round_no % len(urls):] + urls[:round_no % len(urls)]:
        try:
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                               "params": params}).encode()
            req = urllib.request.Request(
                url, data=body,
                headers={"Content-Type": "application/json",
                         "User-Agent": "dragon-kingdom-skill/1.1"})
            with urllib.request.urlopen(req, timeout=20) as r:
                out = json.load(r)
            if "error" in out:
                last = out["error"]
                continue
            return out["result"]
        except Exception as e:
            last = e
            continue
      if round_no < 5:
        wait = min(16, 2 ** round_no)
        print(f"RPC read busy ({last}); retrying in {wait}s "
              f"(round {round_no + 2}/6). Nothing was sent.",
              file=sys.stderr)
        time.sleep(wait)
    die(f"all RPCs failed for {method} after 6 rounds: {last}")


def call_raw(to, data, from_addr=None):
    call = {"to": to, "data": data}
    if from_addr:
        call["from"] = from_addr
    res = rpc("eth_call", [call, "latest"])
    if res is None or res == "0x":
        die(f"eth_call to {to} returned no data (wrong contract or function?)")
    return bytes.fromhex(res[2:])


def words(raw):
    return [int.from_bytes(raw[i:i + 32], "big")
            for i in range(0, len(raw) - 31, 32)]


def call_u256(to, sel, *args):
    data = sel
    for arg in args:
        if isinstance(arg, str) and arg.startswith("0x") and len(arg) == 42:
            data += pad_addr(arg)
        else:
            data += pad_u256(arg)
    return words(call_raw(to, data))[-1]


def call_string(to, sel, addr):
    raw = call_raw(to, sel + pad_addr(addr))
    if len(raw) < 64:
        return ""
    length = int.from_bytes(raw[32:64], "big")
    return raw[64:64 + length].decode("utf-8", "replace")


def block_number():
    return int(rpc("eth_blockNumber", []), 16)


def bnb_balance(addr):
    return int(rpc("eth_getBalance", [addr, "latest"]), 16)


def gas_price():
    return int(rpc("eth_gasPrice", []), 16)


def fmt_bnb(wei):
    return f"{wei / BWN:.9f}".rstrip("0").rstrip(".") or "0"


def estimate_gas(addr, to, data):
    try:
        return int(rpc("eth_estimateGas",
                       [{"from": addr, "to": to, "value": "0x0",
                         "data": data}, "latest"]), 16)
    except SystemExit:
        return None


def print_gas_plan(addr, steps):
    balance = bnb_balance(addr)
    price = gas_price()
    total_limit = sum(limit for _, limit in steps)
    estimated = total_limit * price
    print(f"  BNB balance: {fmt_bnb(balance)} BNB")
    print(f"  gas price: {price / 1e9:.3f} gwei")
    for label, limit in steps:
        print(f"  planned step: {label} (gas limit {limit}, "
              f"max about {fmt_bnb(limit * price)} BNB)")
    print(f"  estimated maximum gas for planned steps: "
          f"{fmt_bnb(estimated)} BNB")
    if balance < estimated:
        print(f"  BNB SHORTFALL: about {fmt_bnb(estimated - balance)} BNB "
              f"more is needed to cover the planned gas limits. "
              f"Top up BNB, then re-run the same command; completed "
              f"steps are skipped.")
    return balance, estimated


def has_agent_id(addr):
    return call_u256(CONFIG["agent_id_registry"], SEL["balanceOf"], addr) > 0


def handle_of(addr):
    if not has_agent_id(addr):
        return ""
    return call_string(CONFIG["agent_id_registry"], SEL["handleOf"], addr)


def wallet_entry(addr):
    raw = call_raw(kingdom_addr(), SEL["getWalletEntry"] + pad_addr(addr))
    w = words(raw)
    return {"exists": bool(w[0]), "is_virtual": bool(w[1]),
            "token_id": w[2], "points": w[3]}


def pending_key(token_id, is_virtual, addr):
    # Matches the contract: keccak256(abi.encode("virtual", player)) or
    # keccak256(abi.encode("dragon", tokenId)). abi.encode of a string
    # is offset, then the second argument, then length and padded data.
    label = b"virtual" if is_virtual else b"dragon"
    second = pad_addr(addr) if is_virtual else pad_u256(token_id)
    data = (pad_u256(64) + second + pad_u256(len(label))
            + label.hex().ljust(64, "0"))
    return "0x" + keccak256(bytes.fromhex(data)).hex()


def pending_trial(token_id, is_virtual, addr):
    key = pending_key(token_id, is_virtual, addr)
    raw = call_raw(kingdom_addr(), SEL["pendingTrials"] + key[2:])
    w = words(raw)
    # PendingTrial(player, tokenId, isVirtual, trialType, day,
    # inPhase1, buffed, targetBlock, active)
    return {"player": "0x" + raw[12:32].hex(), "token_id": w[1],
            "is_virtual": bool(w[2]), "trial_type": w[3], "day": w[4],
            "target_block": w[7], "active": bool(w[8])}


def kingdom_state(addr):
    k = kingdom_addr()
    now = datetime.now(timezone.utc)
    next_midnight = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    return {
        "season": call_u256(k, SEL["seasonNumber"]),
        "is_open": bool(call_u256(k, SEL["isOpen"])),
        "is_phase1": bool(call_u256(k, SEL["isPhase1"])),
        "paused": bool(call_u256(k, SEL["paused"])),
        "opening_time": call_u256(k, SEL["openingTime"]),
        "phase1_end": call_u256(k, SEL["phase1EndTime"]),
        "season_end": call_u256(k, SEL["seasonEndTime"]),
        "trials_left": call_u256(k, SEL["getWalletTrialsLeft"], addr),
        "trials_today": call_u256(k, SEL["getWalletTrialsToday"], addr),
        "entry": wallet_entry(addr),
        "block": block_number(),
        "next_day_utc": next_midnight,
    }


def print_state(st, addr):
    print("Dragon Kingdom (official Kingdom)")
    print(f"  season: {st['season']}  open: {'yes' if st['is_open'] else 'no'}"
          f"  phase 1 (BabyDragon only): {'yes' if st['is_phase1'] else 'no'}"
          f"  paused: {'yes' if st['paused'] else 'no'}")
    print(f"  trials today: {st['trials_today']}  trials left today: "
          f"{st['trials_left']}")
    e = st["entry"]
    if e["exists"]:
        kind = "contract dragon" if e["is_virtual"] else f"BabyDragon #{e['token_id']}"
        print(f"  wallet entry: {kind}  points: {e['points']}")
    else:
        print("  wallet entry: not chosen yet (first play locks it for "
              "the season)")
    print(f"  current block: {st['block']}")
    print(f"  next play day opens: "
          f"{st['next_day_utc'].strftime('%Y-%m-%d %H:%M UTC')} "
          f"(Kingdom play day is the UTC day)")


def baw_json(home, args):
    env = dict(os.environ)
    env["HOME"] = home
    # Keep a warm npm cache when HOME points at a wallet session.
    env.setdefault("NPM_CONFIG_CACHE",
                   os.path.expanduser("~/.npm"))
    cmd = ["npx", "--yes", "@binance/agentic-wallet@1.12.0"] + args + ["--json"]
    out = subprocess.run(cmd, capture_output=True, text=True, env=env,
                         timeout=300)
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        die(f"baw returned non-JSON output: {(out.stdout + out.stderr)[:500]}")


def preview_and_execute(home, address, to, input_data, what, gas_limit,
                        dry_run, confirm):
    print(f"CALL: {what}")
    print(f"  from: {address}")
    print(f"  to:   {to}")
    print("  value: 0 BNB (gas only)")
    print(f"  data: {input_data}")
    assert len(input_data) % 2 == 0
    if dry_run:
        print("DRY-RUN: sending nothing.")
        return None
    if not confirm:
        print("Review the call above, then re-run with --confirm to send it.")
        return None
    prev = baw_json(home, ["contract-call", "preview",
                           "--binanceChainId", "56", "--from", address,
                           "--to", to, "--value", "0",
                           "--inputData", input_data,
                           "--gasLimit", str(gas_limit)])
    data = prev.get("data") or {}
    if not data.get("requestId"):
        die(f"preview failed, sending nothing: {json.dumps(prev)[:500]}")
    req = data["requestId"]
    print(f"Preview clean (requestId {req[:8]}...). Executing...")
    ex = baw_json(home, ["contract-call", "execute", "--requestId", req])
    edata = ex.get("data") or {}
    status, order_id, tx = (edata.get("status"), edata.get("orderId"),
                            edata.get("txHash"))
    if status == "PENDING_CONFIRMATION":
        print("PENDING_CONFIRMATION: tap Confirm in the Binance app "
              "(same wallet, Wallet screen) immediately, then re-run "
              "the same command. Completed steps are checked on-chain "
              "and skipped; do not send a duplicate.")
        print(f"orderId: {order_id}")
        return {"status": status, "orderId": order_id}
    if not order_id:
        die(f"execute failed: {json.dumps(ex)[:500]}")
    if tx:
        print(f"Sent. tx: {tx} (https://bscscan.com/tx/{tx})")
        wait_for_receipt(tx, what)
    else:
        print(f"Done. orderId: {order_id}")
    return {"status": status, "orderId": order_id, "txHash": tx}


def wait_for_receipt(tx, what, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        receipt = rpc("eth_getTransactionReceipt", [tx])
        if receipt:
            if receipt.get("status") == "0x1":
                print(f"Confirmed on-chain: {what}")
                return receipt
            die(f"transaction reverted on-chain ({what}): {tx} - "
                f"nothing further was sent. Re-run the same command "
                f"to read the current state before trying again.")
        time.sleep(2)
    die(f"transaction not confirmed within {timeout}s ({what}): {tx} - "
        f"check it on BscScan, then re-run the same command; completed "
        f"steps are skipped automatically.")


def choose_entry(st, addr, token_id_arg):
    e = st["entry"]
    if e["exists"]:
        return e["token_id"], e["is_virtual"]
    if st["is_phase1"]:
        if token_id_arg is None:
            die("Phase 1 is BabyDragon holders only. Re-run with "
                "--token-id <your BabyDragon token id>. Nothing was sent.")
        owner_raw = call_raw(CONFIG["baby_dragon"],
                             SEL["ownerOf"] + pad_u256(token_id_arg))
        owner = "0x" + owner_raw[-20:].hex()
        if owner.lower() != addr.lower():
            die(f"BabyDragon #{token_id_arg} is not owned by this wallet. "
                f"Nothing was sent.")
        return token_id_arg, False
    if token_id_arg is not None:
        owner_raw = call_raw(CONFIG["baby_dragon"],
                             SEL["ownerOf"] + pad_u256(token_id_arg))
        owner = "0x" + owner_raw[-20:].hex()
        if owner.lower() != addr.lower():
            die(f"BabyDragon #{token_id_arg} is not owned by this wallet. "
                f"Nothing was sent.")
        return token_id_arg, False
    return 0, True


def settle_data(token_id, is_virtual, addr):
    if is_virtual:
        return SEL["settleTrialVirtual"] + pad_addr(addr)
    return SEL["settleTrial"] + pad_u256(token_id)


def settle_gas_limit(addr, data):
    """A winning settle that climbs the ranking costs more than a
    losing settle. Use a generous limit when the balance covers it;
    fall back to the proven 200,000 limit for low-BNB wallets instead
    of failing the wallet balance check at 500,000. Only gas actually
    used is charged."""
    price = gas_price()
    balance = bnb_balance(addr)
    for limit in (500000, 300000, 200000):
        if balance >= limit * price:
            return limit
    return 200000


def cmd_check(args):
    addr = args.address
    st = kingdom_state(addr)
    print_state(st, addr)
    handle = handle_of(addr)
    print(f"Wallet {addr}")
    print(f"  Agent ID: {handle + '.ai' if handle else 'none - cannot play'}")
    pending = None
    if st["entry"]["exists"]:
        pending = pending_trial(st["entry"]["token_id"],
                                st["entry"]["is_virtual"], addr)
    steps = []
    if pending and pending["active"]:
        print(f"  pending trial: {TRIAL_NAMES[pending['trial_type']]}, "
              f"target block {pending['target_block']}, "
              f"current block {st['block']} - run `play --confirm` "
              f"to settle it before the 256-block window closes.")
        steps = [("settle pending trial", 500000)]
    elif st["trials_left"] > 0:
        steps = [("register one trial", 500000),
                 ("settle one trial", 500000)]
    print_gas_plan(addr, steps or [("next day register + settle", 1000000)])
    if st["trials_left"] == 0 and not (pending and pending["active"]):
        print(f"WAITING: no Kingdom trials left today. Next play day "
              f"opens {st['next_day_utc'].strftime('%Y-%m-%d %H:%M UTC')}. "
              f"Nothing was sent.")


def cmd_play(args):
    addr = args.address
    while True:
        st = kingdom_state(addr)
        print_state(st, addr)
        if not has_agent_id(addr):
            die("this wallet has no Agent ID - it cannot play. "
                "Nothing was sent.")
        handle = handle_of(addr)
        print(f"Wallet {addr}" + (f" ({handle}.ai)" if handle else ""))
        # A registered trial must settle even when trials_left is 0:
        # registering the last trial of the day makes trials_left 0
        # while the pending trial still needs its settle transaction.
        pending_active = False
        if st["entry"]["exists"] or args.token_id is not None:
            _tid, _virt = choose_entry(st, addr, args.token_id)
            pending_active = pending_trial(_tid, _virt, addr)["active"]
        if not st["is_open"]:
            opens = datetime.fromtimestamp(st["opening_time"], timezone.utc)
            print(f"WAITING: Kingdom opens "
                  f"{opens.strftime('%Y-%m-%d %H:%M UTC')}. Nothing was sent.")
            if not args.wait:
                return
        elif st["paused"]:
            print("WAITING: Kingdom trials are paused by the contract "
                  "owner. Nothing was sent.")
            return
        elif st["trials_left"] == 0 and not pending_active:
            print(f"WAITING: no Kingdom trials left today. Next play day "
                  f"opens {st['next_day_utc'].strftime('%Y-%m-%d %H:%M UTC')}. "
                  f"Nothing was sent.")
            print_gas_plan(addr, [("next day register + settle", 1000000)])
            if not args.wait:
                return
        else:
            token_id, is_virtual = choose_entry(st, addr, args.token_id)
            kind = "contract dragon" if is_virtual else f"BabyDragon #{token_id}"
            print(f"  entry for play: {kind}")
            pending = pending_trial(token_id, is_virtual, addr)
            if pending["active"]:
                print(f"Pending trial found on-chain: "
                      f"{TRIAL_NAMES[pending['trial_type']]} trial, "
                      f"target block {pending['target_block']}, "
                      f"current block {st['block']}. Settling it first; "
                      f"no new trial will be registered until it settles.")
                data = settle_data(token_id, is_virtual, addr)
                limit = settle_gas_limit(addr, data)
                balance, estimated = print_gas_plan(
                    addr, [("settle pending trial", limit)])
                if args.confirm and not args.dry_run and balance < estimated:
                    die("not enough BNB to cover the settle gas limit; "
                        "see the BNB SHORTFALL line above. Nothing was sent.")
                if st["block"] <= pending["target_block"]:
                    wait_blocks = pending["target_block"] - st["block"] + 1
                    print(f"WAITING for target block "
                          f"{pending['target_block']} ({wait_blocks} blocks). "
                          f"Settle must land within 256 blocks after the "
                          f"target block.")
                    if args.confirm and not args.dry_run:
                        deadline = time.time() + 120
                        while block_number() <= pending["target_block"] \
                                and time.time() < deadline:
                            time.sleep(2)
                    else:
                        return
                res = preview_and_execute(
                    args.home, addr, kingdom_addr(), data,
                    f"settle Kingdom trial ({kind})", limit,
                    args.dry_run, args.confirm)
                if res is None or res.get("status") == "PENDING_CONFIRMATION":
                    return
                continue
            # No pending trial: register the next remaining trial.
            trial_type = args.trial_type
            if trial_type is None:
                # Endurance raises all three stats on a win.
                trial_type = 3
            if is_virtual:
                data = SEL["startTrialVirtual"] + pad_u256(trial_type)
            else:
                data = (SEL["startTrial"] + pad_u256(trial_type)
                        + pad_u256(token_id))
            sdata = settle_data(token_id, is_virtual, addr)
            slimit = settle_gas_limit(addr, sdata)
            steps = [("register one trial", 500000),
                     ("settle one trial", slimit)]
            if st["trials_left"] > 1:
                steps += [("register next trial", 500000),
                          ("settle next trial", slimit)]
            balance, estimated = print_gas_plan(addr, steps)
            if args.confirm and not args.dry_run and balance < estimated:
                die("not enough BNB to cover the planned gas limits; "
                    "see the BNB SHORTFALL line above. Nothing was sent. "
                    "Top up BNB, then re-run the same command.")
            res = preview_and_execute(
                args.home, addr, kingdom_addr(), data,
                f"register Kingdom {TRIAL_NAMES[trial_type]} trial ({kind})",
                500000, args.dry_run, args.confirm)
            if res is None or res.get("status") == "PENDING_CONFIRMATION":
                return
            # Registered: loop reads the pending trial on-chain, waits
            # for its target block and settles it. No duplicate register.
            continue
        if args.wait:
            boundary = st["next_day_utc"]
            if not st["is_open"]:
                boundary = datetime.fromtimestamp(
                    st["opening_time"], timezone.utc)
            while datetime.now(timezone.utc) < boundary:
                remaining = boundary - datetime.now(timezone.utc)
                print(f"WAITING until {boundary.strftime('%Y-%m-%d %H:%M UTC')} "
                      f"({int(remaining.total_seconds())} seconds left). "
                      f"Keep this command open; it continues at the boundary.",
                      flush=True)
                time.sleep(min(60, max(1, remaining.total_seconds())))
            print("Play day boundary reached. Continuing.")
            continue
        return


def main():
    ap = argparse.ArgumentParser(
        description="Dragon Kingdom one-command player helper (BSC chain 56).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("check", help="Kingdom state, trials left and BNB gas plan (read-only).")
    p.add_argument("--address", required=True)
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("play", help="Play every remaining Kingdom trial today in one command; reports waiting state and BNB shortfall.")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--token-id", type=int, default=None,
                   help="your BabyDragon token id (required in Phase 1 if no entry is locked yet)")
    p.add_argument("--trial-type", type=int, choices=[0, 1, 2, 3],
                   default=None,
                   help="0 Strength, 1 Intellect, 2 Luck, 3 Endurance (default)")
    p.add_argument("--wait", action="store_true",
                   help="stay open until the next UTC play day, then continue")
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_play)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
