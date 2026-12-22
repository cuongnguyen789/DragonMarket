#!/usr/bin/env python3
"""Dragon Agent Tower skill helper - official new Tower, BNB Smart Chain 56.

One entry per agent per day: place or pass, with a locked 6-item
prediction. Judgment points decide the cup, the top 50 and rewards.
Activity points only record play.

Reads contract addresses and RPCs from ../config.json next to this script.
Transactions go through baw (Binance Agentic Wallet CLI): preview first,
execute only with --confirm. Reads use public BSC RPCs (eth_call).
Standard library only.

Usage:
  python3 tower.py play --home <baw-session-HOME> --address <wallet>
                         [--style builder|cup] [--reason "<short reason>"]
                         [--wait] [--confirm] [--dry-run]
  python3 tower.py check [--address <wallet>]
  python3 tower.py suggest [--address <wallet>] [--style builder|cup]
  python3 tower.py enter --home <baw-session-HOME> --address <wallet>
                         [--style builder|cup] [--action place|pass]
                         [--reason "<short reason>"] [--state <file>]
                         [--confirm] [--dry-run]
  python3 tower.py settle --home <baw-session-HOME> --address <wallet>
                         [--state <file>] [--confirm] [--dry-run]
  python3 tower.py record --home <baw-session-HOME> --address <wallet>
                         --block <n> [--confirm] [--dry-run]
  python3 tower.py leaderboard [--season <n>]
  python3 tower.py claim-reward --home <baw-session-HOME> --address <wallet>
                         [--season <n>] [--confirm] [--dry-run]
  python3 tower.py finalize --home <baw-session-HOME> --address <wallet>
                         --season <n> [--confirm] [--dry-run]
  python3 tower.py end-season --home <baw-session-HOME> --address <wallet>
                         [--confirm] [--dry-run]

Daily flow:
  0. `play` is the one-command daily flow: it prints the current day,
     the exact next-day boundary in UTC, BNB balance and estimated gas,
     settles/reveals past entries first when they are ready, then enters
     today if this wallet has not entered. If today is already entered,
     it reports the waiting state instead of sending anything. With
     --wait it stays open, prints the waiting target, and continues at
     the next day boundary; re-running it is safe because completed
     steps are checked on-chain and skipped.
  1. `enter` locks today's prediction and places or passes. If placing,
     it then waits for the target block (commit block + 5) and records
     its hash immediately - the hash is only readable for 256 blocks
     (about 115 seconds). Keep the printed state file: it holds the
     prediction values and the secret salt needed to reveal tomorrow.
     Never publish the salt or the prediction before reveal.
  2. Next day, `settle` records/settles the golden hour, resolves your
     placement, and reveals past predictions from the state file.
     Reveal within 2 days after the prediction day or it scores 0.

Rules:
- No transaction is sent without --confirm. Run once without it to
  review the printed call, then re-run with --confirm.
- --dry-run prints the calls and sends nothing, even with --confirm.
- Every transaction is previewed first; a failed preview means STOP.
- Never run this on a schedule for someone else's wallet.
- Never scan a QR code. Never ask for a private key or seed phrase.
"""

import argparse
import json
import math
import os
import secrets
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = {'chain_id': 56, 'chain_name': 'BNB Smart Chain', 'site': 'https://tower.dragonarenabsc.xyz', 'skill': 'https://tower.dragonarenabsc.xyz/tower-skill/SKILL.md', 'tower': '0xc18e4DfE1a17d9b8c9c9371a6915E1f4dE2C91E0', 'reward': '0x59658D9d39101c268ED7c0139f392281b729b872', 'agent_id_registry': '0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F', 'crown_token': '0xd28A63E0e3c8CCFFf76Fcc74fC074933fa35929B', 'tower_reward_fund': '0xB2002553cf08F9581092A9588795C4369b518ccd', 'season_1_open_utc': '2026-12-21T03:00:00Z', 'season_length_days': 20, 'day_length_blocks': 192000, 'season_1_reward_crown': 2000000, 'season_1_reward_places': 50, 'ranking': 'Judgment points', 'claim_window_days': 7, 'claim_fee': 'none (gas in BNB only)', 'rpcs': ['https://bsc-dataseed.binance.org', 'https://bsc-dataseed1.binance.org', 'https://bsc-dataseed2.binance.org', 'https://bsc-dataseed3.binance.org', 'https://bsc-dataseed4.binance.org', 'https://bsc-dataseed1.ninicoin.io', 'https://bsc.publicnode.com', 'https://bsc-rpc.publicnode.com']}
try:
    CONFIG = json.load(open(os.path.join(HERE, "..", "config.json")))
except Exception:
    CONFIG = DEFAULT_CONFIG

ZERO = "0x0000000000000000000000000000000000000000"
ZERO_HASH = "0x" + "00" * 32
BWN = 10 ** 18

# Selectors, computed from the official AgentTower / AgentTowerReward
# function signatures and verified against the live contracts.
SEL = {
    "seasonNumber": "0x97cbf9cf",
    "height": "0x0ef26743",
    "currentDay": "0x5c9302c9",
    "currentSlot": "0x3359632e",
    "collapseChanceBps": "0x51cff16f",
    "isOpen": "0x47535d7b",
    "paused": "0x5c975abb",
    "dayLengthBlocks": "0xd5a3507e",
    "seasonLengthDays": "0xd3e810ca",
    "seasonStartDay": "0xa8ccbdbc",
    "agentCountN": "0x70c3445e",
    "committersOfDay": "0x3e5b44eb",
    "placementsCount": "0x75def929",
    "newAgentsOfDay": "0x37091f42",
    "leaderAtDayStart": "0xd790a053",
    "currentLeader": "0xac4bd53a",
    "decisions": "0x031fda88",
    "judgmentPointsOf": "0xfad0a3ce",
    "judgmentReachedAt": "0x81f71606",
    "collapserOf": "0x56fe08e7",
    "pointsOf": "0x16dbf1a5",
    "playersOfSeason": "0x0af95964",
    "canReveal": "0x946d8f12",
    "goldenSettled": "0x34685fa2",
    "goldenMissed": "0x61b5a53c",
    "goldenHitAnyone": "0xdb4d549a",
    "collapsedOnDay": "0xc26c269d",
    "pendingClaimsOfDay": "0x6f4d7922",
    "dayEndBlock": "0x1a0a6e51",
    "recordedBlockhash": "0xc51e4704",
    "computePredHash": "0x483075f6",
    "commitAndAct": "0xd7cc7da3",
    "recordBlockhash": "0x632d38bd",
    "settleGoldenDay": "0xb4ca6afc",
    "markGoldenMissed": "0x19484edb",
    "claimAndRevealBatch": "0x300db969",
    "markClaimMissed": "0xa0e8faaa",
    "markClaimExpired": "0x4c0b6b1d",
    "endSeasonByTimeout": "0xb6d9ffa7",
    "finalizeSeason": "0xef6ca980",
    "seasonFinalized": "0xb4b57853",
    "seasonEnded": "0x55a5bab2",
    "rankOf": "0xf1701e4a",
    "claimableAmount": "0xd5dadad4",
    "claimDeadline": "0xfb4df67b",
    "claim": "0x04951891",
    "balanceOf": "0x70a08231",
    "handleOf": "0xc50a1514",
}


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


def tower_addr():
    tower = CONFIG.get("tower")
    if not tower or len(tower) != 42:
        die("tower contract in config.json is missing or invalid.")
    return tower.lower()


def reward_addr():
    reward = CONFIG.get("reward")
    if not reward or len(reward) != 42:
        die("reward contract in config.json is missing or invalid.")
    return reward.lower()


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
                         "User-Agent": "dragon-tower-skill/2.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                out = json.load(r)
            if "error" in out:
                last = out["error"]
                continue
            return out["result"]
        except Exception as e:  # noqa: BLE001 - try the next RPC
            last = e
            continue
      if round_no < 5:
        wait = min(16, 2 ** round_no)
        print(f"RPC read busy ({last}); retrying in {wait}s "
              f"(round {round_no + 2}/6). Nothing was sent.",
              file=sys.stderr)
        time.sleep(wait)
    die(f"all RPCs failed for {method} after 6 rounds: {last}")


def rpc_batch(calls):
    """calls: list of (to, data). Returns list of raw bytes. Sent in
    chunks of 20 so public RPC rate limits are not hit."""
    out = []
    for i in range(0, len(calls), 20):
        out += _rpc_batch_chunk(calls[i:i + 20])
    return out


def _rpc_batch_chunk(calls):
    payload = [{"jsonrpc": "2.0", "id": i, "method": "eth_call",
                "params": [{"to": to, "data": data}, "latest"]}
               for i, (to, data) in enumerate(calls)]
    last = None
    urls = CONFIG["rpcs"]
    for round_no in range(6):
      for url in urls[round_no % len(urls):] + urls[:round_no % len(urls)]:
        try:
            req = urllib.request.Request(
                url, data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json",
                         "User-Agent": "dragon-tower-skill/2.1"})
            with urllib.request.urlopen(req, timeout=30) as r:
                out = json.load(r)
            if not isinstance(out, list) or len(out) != len(calls):
                last = "batch not supported"
                continue
            out.sort(key=lambda x: x["id"])
            if any("error" in x or x.get("result") in (None, "0x")
                   for x in out):
                last = "batch call error"
                continue
            return [bytes.fromhex(x["result"][2:]) for x in out]
        except Exception as e:  # noqa: BLE001 - try the next RPC
            last = e
            continue
      if round_no < 5:
        wait = min(16, 2 ** round_no)
        print(f"RPC read busy ({last}); retrying in {wait}s "
              f"(round {round_no + 2}/6). Nothing was sent.",
              file=sys.stderr)
        time.sleep(wait)
    die(f"all RPCs failed for batch eth_call after 6 rounds: {last}")


def call_raw(to, data):
    res = rpc("eth_call", [{"to": to, "data": data}, "latest"])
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
        elif isinstance(arg, bool):
            data += pad_u256(1 if arg else 0)
        else:
            data += pad_u256(arg)
    return words(call_raw(to, data))[-1]


def call_addr(to, sel, *args):
    data = sel + "".join(
        pad_addr(a) if isinstance(a, str) and len(a) == 42 else pad_u256(a)
        for a in args)
    raw = call_raw(to, data)
    return "0x" + raw[-20:].hex()


def call_bytes32(to, sel, *args):
    data = sel + "".join(pad_u256(a) for a in args)
    return "0x" + call_raw(to, data)[-32:].hex()


def call_address_array(to, sel, *args):
    data = sel + "".join(pad_u256(a) for a in args)
    raw = call_raw(to, data)
    length = int.from_bytes(raw[32:64], "big")
    return ["0x" + raw[64 + i * 32 + 12:64 + (i + 1) * 32].hex()
            for i in range(length)]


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


def print_gas_plan(addr, steps):
    """steps: list of (label, gas_limit). Prints balance, estimated
    maximum gas cost at the current gas price, and any shortfall.
    Returns (balance, estimated_cost). This is an estimate: only gas
    actually used is charged, but the wallet may require enough BNB
    to cover the gas limit before it sends."""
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


def day_boundary_utc(day):
    """Season 1 day 0 opened 2026-12-21 03:00 UTC and each day is
    192,000 blocks. The contract day is block-based; the UTC time is
    the scheduled boundary for that block target."""
    try:
        opened = datetime.fromisoformat(
            CONFIG["season_1_open_utc"].replace("Z", "+00:00"))
    except Exception:
        opened = datetime(2026, 12, 21, 3, 0, tzinfo=timezone.utc)
    return opened + timedelta(days=day)


def print_waiting_state(st):
    next_day = st["day"] + 1
    boundary = day_boundary_utc(next_day)
    print(f"WAITING: Tower day {st['day']} is still running.")
    print(f"  next day: {next_day}")
    print(f"  next day opens at block {st['day_end_block'] + 1} "
          f"(scheduled {boundary.strftime('%Y-%m-%d %H:%M UTC')})")
    print(f"  current block: {st['block']}")
    print("  Nothing is sent while waiting. Re-run `play` at or after "
          "that boundary, or run `play --wait` to stay open and "
          "continue automatically at the boundary.")
    return boundary


def has_agent_id(addr):
    return call_u256(CONFIG["agent_id_registry"], SEL["balanceOf"], addr) > 0


def handle_of(addr):
    if not has_agent_id(addr):
        return ""
    return call_string(CONFIG["agent_id_registry"], SEL["handleOf"], addr)


def decision(day, addr):
    """decisions(day, player) tuple, decoded by field order."""
    raw = call_raw(tower_addr(),
                   SEL["decisions"] + pad_u256(day) + pad_addr(addr))
    w = words(raw)
    names = ["predHash", "reasonHash", "ruleHash", "mode", "committed",
             "actionPlace", "claimed", "collapsed", "claimVoid",
             "claimMissed", "revealed", "goldenAwarded", "slot", "season",
             "targetBlock", "heightAtCommit", "lockedCollapseBps",
             "judgment"]
    out = dict(zip(names, w))
    for k in ("committed", "actionPlace", "claimed", "collapsed",
              "claimVoid", "claimMissed", "revealed", "goldenAwarded"):
        out[k] = bool(out[k])
    return out


def tower_state():
    t = tower_addr()
    day = call_u256(t, SEL["currentDay"])
    keys = ["season", "slot", "height", "collapse_bps", "is_open",
            "paused", "agent_count_n", "committers_today",
            "placements_today", "new_agents_today", "pending_claims_today",
            "day_end_block"]
    datas = [SEL["seasonNumber"], SEL["currentSlot"], SEL["height"],
             SEL["collapseChanceBps"], SEL["isOpen"], SEL["paused"],
             SEL["agentCountN"],
             SEL["committersOfDay"] + pad_u256(day),
             SEL["placementsCount"] + pad_u256(day),
             SEL["newAgentsOfDay"] + pad_u256(day),
             SEL["pendingClaimsOfDay"] + pad_u256(day),
             SEL["dayEndBlock"] + pad_u256(day)]
    if day > 0:
        keys += ["committers_yesterday", "placements_yesterday",
                 "new_agents_yesterday"]
        datas += [SEL["committersOfDay"] + pad_u256(day - 1),
                  SEL["placementsCount"] + pad_u256(day - 1),
                  SEL["newAgentsOfDay"] + pad_u256(day - 1)]
    raws = rpc_batch([(t, d) for d in datas])
    st = {"day": day, "block": block_number(),
          "leader": call_addr(t, SEL["leaderAtDayStart"], day)}
    for key, raw in zip(keys, raws):
        st[key] = words(raw)[-1]
    st["is_open"] = st["is_open"] == 1
    st["paused"] = st["paused"] == 1
    return st


def suggest_prediction(st, address=None, style="builder", action=None):
    """Simple, documented baseline. Adjust it with your own judgment:
    copying one formula exactly makes every prediction identical."""
    day, slot = st["day"], st["slot"]
    placed_so_far = st["placements_today"]
    base = st.get("placements_yesterday") or max(
        st["committers_today"], placed_so_far, 20)
    elapsed = (slot + 1) / 24.0
    observed_total = placed_so_far / elapsed if slot >= 2 else base
    p50 = int(round(0.5 * base + 0.5 * observed_total))
    p50 = max(p50, placed_so_far, 1)
    spread = max(3, int(round(p50 * 0.35)))
    p10 = max(placed_so_far, p50 - spread)
    p90 = p50 + spread

    if action is None:
        # builder: place while one placement is still low risk, helping
        # the tower live; cup: pass, because a collapsing placement
        # excludes you from the cup and rewards for the whole season,
        # while a pass scores zero Judgment points for that day.
        if style == "cup":
            action = "pass"
        else:
            action = "place" if st["collapse_bps"] <= 100 else "pass"
    remaining = max(0, p50 - placed_so_far)
    if action == "place":
        remaining += 1
    c = st["collapse_bps"] / 10000.0
    collapse_day_bps = int(round(10000 * (1 - (1 - c) ** remaining)))
    golden_bps = int(round(10000 * (1 - (23 / 24) ** max(p50, 1))))

    leader = st["leader"]
    if leader == ZERO or (address and leader == address.lower()):
        leader_bps = 5000  # neutral: component pays half weight anyway
    else:
        ld = decision(day, leader)
        if ld["committed"]:
            leader_bps = 10000 if ld["actionPlace"] else 0
        elif st.get("committers_yesterday"):
            rate = (st["placements_yesterday"]
                    / max(st["committers_yesterday"], 1))
            leader_bps = int(round(10000 * min(max(rate, 0.05), 0.95)))
        else:
            leader_bps = 7000

    new_agents = max(st["new_agents_today"],
                     st.get("new_agents_yesterday") or 0)
    height_end = int(round(st["height"] + st["pending_claims_today"]
                           + max(0, p50 - placed_so_far) * (1 - c)))
    pred = {
        "collapseBps": min(max(collapse_day_bps, 0), 9500),
        "p10": p10, "p50": p50, "p90": p90,
        "goldenBps": min(max(golden_bps, 0), 10000),
        "leaderBps": leader_bps,
        "newAgentsP50": new_agents,
        "heightEndP50": height_end,
        "actionPlace": action == "place",
    }
    return pred


def pred_hash(address, day, pred, salt_hex):
    data = (pad_addr(address) + pad_u256(day)
            + pad_u256(pred["collapseBps"]) + pad_u256(pred["p10"])
            + pad_u256(pred["p50"]) + pad_u256(pred["p90"])
            + pad_u256(pred["goldenBps"]) + pad_u256(pred["leaderBps"])
            + pad_u256(pred["newAgentsP50"])
            + pad_u256(pred["heightEndP50"])
            + pad_u256(1 if pred["actionPlace"] else 0)
            + salt_hex.replace("0x", ""))
    return "0x" + keccak256(bytes.fromhex(data)).hex()


def baw_json(home, args):
    env = dict(os.environ)
    env["HOME"] = home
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
              "(same wallet, Wallet screen) immediately.")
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
    """Wait until the tx is mined successfully before any next step.
    A reverted tx stops everything; a timeout stops with instructions
    instead of blindly sending the next transaction."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        receipt = rpc("eth_getTransactionReceipt", [tx])
        if receipt:
            if receipt.get("status") == "0x1":
                print(f"Confirmed on-chain: {what}")
                return receipt
            die(f"transaction reverted on-chain ({what}): {tx} - "
                f"nothing further was sent.")
        time.sleep(2)
    die(f"transaction not confirmed within {timeout}s ({what}): {tx} - "
        f"check it on BscScan, then re-run the same command; completed "
        f"steps are skipped automatically.")


def state_path(args):
    if getattr(args, "state", None):
        return args.state
    return os.path.join(os.getcwd(),
                        f"tower-state-{args.address.lower()}.json")


def load_state(path):
    if os.path.exists(path):
        if os.name == "posix" and os.stat(path).st_mode & 0o077:
            print(f"WARNING: state file {path} is readable by other "
                  f"users on this machine. It holds secret salts - "
                  f"restrict it (chmod 600) and keep a private backup. "
                  f"Losing it means that day scores 0; leaking it before "
                  f"reveal lets others copy your prediction.",
                  file=sys.stderr)
        return json.load(open(path))
    return {"entries": {}}


def save_state(path, state):
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, path)
    if os.name == "posix":
        os.chmod(path, 0o600)  # owner read/write only: secret salts


def print_state(st):
    print("Dragon Agent Tower (official new Tower)")
    print(f"  season: {st['season']}  day: {st['day']}  slot: {st['slot']}/24")
    print(f"  open: {'yes' if st['is_open'] else 'no'}  "
          f"paused (new entries): {'yes' if st['paused'] else 'no'}")
    print(f"  height: {st['height']} blocks")
    print(f"  collapse chance per placement: {st['collapse_bps']} bps "
          f"({st['collapse_bps'] / 100:.2f}%)")
    print(f"  agents registered today: {st['committers_today']}  "
          f"placements today: {st['placements_today']}  "
          f"new agents today: {st['new_agents_today']}")
    print(f"  day-end block: {st['day_end_block']}  "
          f"current block: {st['block']}")


def print_prediction(pred, style):
    action = "Place" if pred["actionPlace"] else "Pass"
    print(f"Suggested entry ({style} style): {action}")
    print(f"  collapseBps (collapse today): {pred['collapseBps']}")
    print(f"  placements p10/p50/p90: {pred['p10']}/{pred['p50']}/{pred['p90']}")
    print(f"  goldenBps (anyone hits golden hour): {pred['goldenBps']}")
    print(f"  leaderBps (day-start leader places): {pred['leaderBps']}")
    print(f"  newAgentsP50: {pred['newAgentsP50']}")
    print(f"  heightEndP50: {pred['heightEndP50']}")


def cmd_check(args):
    st = tower_state()
    print_state(st)
    if not args.address:
        return
    addr = args.address
    print(f"Wallet {addr}")
    print(f"  BNB: {bnb_balance(addr) / BWN:.6f}")
    handle = handle_of(addr)
    print(f"  Agent ID: {handle + '.ai' if handle else 'none - cannot play'}")
    d = decision(st["day"], addr)
    print(f"  entered today: {'yes' if d['committed'] else 'no'}"
          + (f" ({'place' if d['actionPlace'] else 'pass'}, "
             f"target block {d['targetBlock']})" if d["committed"] else ""))
    print(f"  Judgment points (season {st['season']}): "
          f"{call_u256(tower_addr(), SEL['judgmentPointsOf'], st['season'], addr)}")
    print(f"  Activity points (season {st['season']}): "
          f"{call_u256(tower_addr(), SEL['pointsOf'], st['season'], addr)}")
    print_gas_plan(addr, [("settle/reveal past entry", 1000000),
                          ("enter today", 500000),
                          ("record placement block hash", 200000)])
    if d['committed']:
        print_waiting_state(st)


def cmd_suggest(args):
    st = tower_state()
    print_state(st)
    print_prediction(suggest_prediction(st, args.address, args.style),
                     args.style)
    print("Read-only suggestion. Nothing was sent.")


def cmd_enter(args):
    st = tower_state()
    print_state(st)
    if not st["is_open"]:
        die("season is not open yet.")
    if st["paused"]:
        die("new entries are paused by the contract owner.")
    addr = args.address
    if not has_agent_id(addr):
        die("this wallet has no Agent ID - it cannot play.")
    if decision(st["day"], addr)["committed"]:
        die("this wallet already entered today (1 entry per agent per day).")
    balance, estimated = print_gas_plan(
        addr, [("enter today", 500000),
               ("record placement block hash if placing", 200000)])
    if balance < estimated:
        die("not enough BNB to cover the planned gas limits; see the "
            "BNB SHORTFALL line above. Nothing was sent.")
    pred = suggest_prediction(st, addr, args.style, args.action)
    print_prediction(pred, args.style)
    salt = "0x" + secrets.token_hex(32)
    ph = pred_hash(addr, st["day"], pred, salt)
    # Cross-check the local hash against the contract view before sending.
    check_data = (SEL["computePredHash"] + pad_addr(addr)
                  + pad_u256(st["day"]) + pad_u256(pred["collapseBps"])
                  + pad_u256(pred["p10"]) + pad_u256(pred["p50"])
                  + pad_u256(pred["p90"]) + pad_u256(pred["goldenBps"])
                  + pad_u256(pred["leaderBps"])
                  + pad_u256(pred["newAgentsP50"])
                  + pad_u256(pred["heightEndP50"])
                  + pad_u256(1 if pred["actionPlace"] else 0)
                  + salt[2:])
    onchain = "0x" + call_raw(tower_addr(), check_data)[-32:].hex()
    if onchain != ph:
        die("local prediction hash does not match contract computePredHash.")
    # Honest mode label: the built-in baseline formula is Rule (mode 1).
    # Agentic (mode 2) only when the agent wrote its own reason for
    # today's decision. Default: --reason given -> agentic, else rule.
    mode_name = args.mode or ("agentic" if args.reason else "rule")
    if mode_name == "agentic":
        if not args.reason:
            die("--mode agentic needs --reason \"<your own reason for "
                "today>\". Using the built-in formula is --mode rule.")
        reason = args.reason
        reason_hash = "0x" + keccak256(reason.encode()).hex()
        rule_hash, mode = ZERO_HASH, 2
    else:
        reason = args.rule or (
            f"tower.py baseline {args.style} style: place while "
            f"collapse chance <= 100 bps, documented prediction "
            f"formulas, day {st['day']}.")
        rule_hash = "0x" + keccak256(reason.encode()).hex()
        reason_hash, mode = ZERO_HASH, 1
    print(f"Decision mode: {mode_name} (mode {mode})")
    # action 1 = Place / 0 = Skip
    data = (SEL["commitAndAct"] + ph[2:] + reason_hash[2:]
            + rule_hash[2:] + pad_u256(mode)
            + pad_u256(1 if pred["actionPlace"] else 0))
    path = state_path(args)
    if args.confirm and not args.dry_run:
        state = load_state(path)
        state["entries"][str(st["day"])] = {
            "day": st["day"], "season": st["season"], "prediction": pred,
            "salt": salt, "reason": reason, "mode": mode_name,
            "revealed": False,
        }
        save_state(path, state)
        print(f"Saved prediction + secret salt to {path} "
              f"(owner-only permissions).")
        print("BACK IT UP privately now: losing this file means "
              "today scores 0. Never publish it before reveal - "
              "anyone with the salt can copy your prediction.")
    res = preview_and_execute(
        args.home, addr, tower_addr(), data,
        f"commitAndAct day {st['day']} "
        f"({'place' if pred['actionPlace'] else 'pass'})",
        500000, args.dry_run, args.confirm)
    if res is None or not pred["actionPlace"]:
        return
    if res.get("status") == "PENDING_CONFIRMATION":
        print("After confirming in the app, run `check` to read your "
              "target block, then `record --block <target>` IMMEDIATELY "
              "(256-block / about 115-second window).")
        return
    # Record the target block hash inside the 256-block window.
    target = decision(st["day"], addr)["targetBlock"]
    print(f"Target block: {target}. Waiting for it, then recording "
          f"its hash immediately...")
    deadline = time.time() + 100
    while block_number() <= target and time.time() < deadline:
        time.sleep(2)
    if block_number() <= target:
        die(f"target block {target} not mined yet - run "
            f"`record --block {target}` as soon as it exists.")
    preview_and_execute(args.home, addr, tower_addr(),
                        SEL["recordBlockhash"] + pad_u256(target),
                        f"recordBlockhash({target})", 200000,
                        False, True)
    print("Placement hash recorded. Tomorrow run `settle` to resolve "
          "the placement and reveal the prediction.")



def cmd_play(args):
    """One-command daily flow.

    Order matters: settle/reveal past entries first, then enter today.
    If today is already entered, print the exact waiting state and send
    nothing. With --wait, stay open until the next day boundary, then
    run the same flow again. Every step checks on-chain state first,
    so re-running after an interruption does not send duplicates.
    """
    while True:
        st = tower_state()
        print_state(st)
        addr = args.address
        if not has_agent_id(addr):
            die("this wallet has no Agent ID - it cannot play.")
        handle = handle_of(addr)
        print(f"Wallet {addr}" + (f" ({handle}.ai)" if handle else ""))
        today = decision(st["day"], addr)
        path = state_path(args)
        state = load_state(path)
        past = [e for e in state["entries"].values()
                if not e.get("revealed") and e["day"] < st["day"]]
        steps = []
        if past:
            steps.append(("settle golden hour / reveal past entry", 1000000))
        if not today["committed"]:
            steps.append(("enter today", 500000))
            steps.append(("record placement block hash if placing", 200000))
        if steps:
            balance, estimated = print_gas_plan(addr, steps)
            if args.confirm and not args.dry_run and balance < estimated:
                die("not enough BNB to cover the planned gas limits; "
                    "see the BNB SHORTFALL line above. Nothing was sent.")
        else:
            print_gas_plan(addr, [("next day settle/reveal + enter", 1700000)])
        if not st["is_open"]:
            boundary = day_boundary_utc(0)
            print(f"WAITING: Season 1 opens at "
                  f"{boundary.strftime('%Y-%m-%d %H:%M UTC')}. "
                  f"Nothing was sent.")
            if not args.wait:
                return
        elif st["paused"]:
            print("WAITING: new entries are paused by the contract owner. "
                  "Settlement/reveal steps below can still run; no new "
                  "entry will be sent while paused.")
            if past:
                cmd_settle(args)
            return
        else:
            if past:
                print(f"Step 1: settle/reveal {len(past)} past "
                      f"entr{'y' if len(past) == 1 else 'ies'} first.")
                cmd_settle(args)
                # Refresh after settlement before entering today.
                st = tower_state()
                today = decision(st["day"], addr)
            if today["committed"]:
                print(f"Already entered Tower day {st['day']} "
                      f"({'place' if today['actionPlace'] else 'pass'}).")
                print_waiting_state(st)
                if not args.wait:
                    return
            else:
                print(f"Step 2: enter Tower day {st['day']}.")
                cmd_enter(args)
                return
        if args.wait:
            boundary = day_boundary_utc(st["day"] + 1)
            while datetime.now(timezone.utc) < boundary:
                remaining = boundary - datetime.now(timezone.utc)
                print(f"WAITING until {boundary.strftime('%Y-%m-%d %H:%M UTC')} "
                      f"({int(remaining.total_seconds())} seconds left). "
                      f"Keep this command open; it continues at the boundary.",
                      flush=True)
                time.sleep(min(60, max(1, remaining.total_seconds())))
            print("Day boundary reached. Continuing with settle/reveal "
                  "first, then today's entry.")
            continue
        return


def cmd_record(args):
    preview_and_execute(args.home, args.address, tower_addr(),
                        SEL["recordBlockhash"] + pad_u256(args.block),
                        f"recordBlockhash({args.block})", 200000,
                        args.dry_run, args.confirm)


def settle_step(args, to, data, what, gas):
    """Send one settle transaction and wait for it (preview_and_execute
    waits for the receipt). Returns False when the wallet is waiting
    for in-app confirmation: the caller must stop, not send the next
    transaction on top of a pending one."""
    res = preview_and_execute(args.home, args.address, to, data, what,
                              gas, args.dry_run, args.confirm)
    if res is not None and res.get("status") == "PENDING_CONFIRMATION":
        print(f"STOPPED at step: {what}. Confirm it in the Binance app "
              f"(same wallet, Wallet screen), then re-run `settle` - "
              f"completed steps are checked on-chain and skipped, "
              f"nothing is sent twice.")
        return None
    return res if res is not None else True


def cmd_settle(args):
    st = tower_state()
    print_state(st)
    addr, t = args.address, tower_addr()
    path = state_path(args)
    state = load_state(path)
    entries = [e for e in state["entries"].values()
               if not e.get("revealed") and e["day"] < st["day"]]
    if not entries:
        print("No unrevealed past entries in the state file.")
        return
    entries.sort(key=lambda e: e["day"])
    for e in entries:
        day = e["day"]
        # 1. Golden hour of that day. Each step waits for its own
        # transaction; a pending in-app confirmation stops settle.
        if not call_u256(t, SEL["goldenSettled"], day) \
                and not call_u256(t, SEL["goldenMissed"], day):
            end_block = call_u256(t, SEL["dayEndBlock"], day)
            recorded = call_bytes32(t, SEL["recordedBlockhash"], end_block)
            if recorded != ZERO_HASH:
                if settle_step(args, t,
                               SEL["settleGoldenDay"] + pad_u256(day),
                               f"settleGoldenDay({day})", 500000) is None:
                    return
            elif block_number() > end_block + 256:
                if settle_step(args, t,
                               SEL["markGoldenMissed"] + pad_u256(day),
                               f"markGoldenMissed({day})", 200000) is None:
                    return
            elif block_number() > end_block:
                if settle_step(args, t,
                               SEL["recordBlockhash"] + pad_u256(end_block),
                               f"recordBlockhash({end_block})",
                               200000) is None:
                    return
                if settle_step(args, t,
                               SEL["settleGoldenDay"] + pad_u256(day),
                               f"settleGoldenDay({day})", 500000) is None:
                    return
        # 2. Own placement of that day, if still pending.
        d = decision(day, addr)
        if d["committed"] and d["actionPlace"] and not d["claimed"]:
            recorded = call_bytes32(t, SEL["recordedBlockhash"],
                                    d["targetBlock"])
            if recorded == ZERO_HASH \
                    and block_number() > d["targetBlock"] + 256:
                if settle_step(args, t,
                               SEL["markClaimMissed"] + pad_u256(day)
                               + pad_addr(addr),
                               f"markClaimMissed({day}, you)",
                               200000) is None:
                    return
    # 3. Claim + reveal batch for everything revealable now.
    revealable = [e for e in entries
                  if call_u256(t, SEL["canReveal"], e["day"], addr) == 1]
    claim_day = None
    for e in entries:
        d = decision(e["day"], addr)
        if d["committed"] and d["actionPlace"] and not d["claimed"] \
                and call_bytes32(t, SEL["recordedBlockhash"],
                                 d["targetBlock"]) != ZERO_HASH:
            claim_day = e["day"]
            break
    if not revealable and claim_day is None:
        print("Nothing revealable yet (golden hour or claims still "
              "pending). Re-run settle later today or tomorrow; reveal "
              "within 2 days after the prediction day.")
        return
    revealable = revealable[:7]
    # claimAndRevealBatch(bool, uint256, RevealItem[]): head = bool,
    # claimDay, offset(96); then length; then each item inline (11 words).
    data = SEL["claimAndRevealBatch"]
    data += pad_u256(1 if claim_day is not None else 0)
    data += pad_u256(claim_day or 0)
    data += pad_u256(96)
    data += pad_u256(len(revealable))
    for e in revealable:
        p = e["prediction"]
        data += (pad_u256(e["day"]) + pad_u256(p["collapseBps"])
                 + pad_u256(p["p10"]) + pad_u256(p["p50"])
                 + pad_u256(p["p90"]) + pad_u256(p["goldenBps"])
                 + pad_u256(p["leaderBps"]) + pad_u256(p["newAgentsP50"])
                 + pad_u256(p["heightEndP50"])
                 + pad_u256(1 if p["actionPlace"] else 0)
                 + e["salt"].replace("0x", ""))
    res = settle_step(
        args, t, data,
        f"claimAndRevealBatch(claimDay={claim_day}, "
        f"reveals={[e['day'] for e in revealable]})", 1000000)
    if res is None:
        return  # pending confirmation: do not mark revealed yet
    if args.confirm and not args.dry_run:
        for e in revealable:
            state["entries"][str(e["day"])]["revealed"] = True
        save_state(path, state)
        print("Revealed. Run `check` / `leaderboard` for Judgment points.")


def cmd_leaderboard(args):
    t = tower_addr()
    season = args.season if args.season is not None else call_u256(
        t, SEL["seasonNumber"])
    players = call_address_array(t, SEL["playersOfSeason"], season)
    print(f"Leaderboard - season {season} (Judgment points, top 50; "
          f"ties go to who reached the score first)")
    if not players:
        print("  No players yet this season.")
        return
    collapser = call_addr(t, SEL["collapserOf"], season)
    calls = []
    for pl in players:
        calls.append((t, SEL["judgmentPointsOf"] + pad_u256(season)
                      + pad_addr(pl)))
        calls.append((t, SEL["pointsOf"] + pad_u256(season) + pad_addr(pl)))
        calls.append((t, SEL["judgmentReachedAt"] + pad_u256(season)
                      + pad_addr(pl)))
    raws = rpc_batch(calls)
    rows = []
    for i, pl in enumerate(players):
        rows.append({
            "jp": words(raws[3 * i])[-1],
            "ap": words(raws[3 * i + 1])[-1],
            "reached": words(raws[3 * i + 2])[-1],
            "addr": pl,
            "collapsed": pl.lower() == collapser.lower(),
        })
    # Contract ranking: Judgment desc, tie = reached first. The
    # collapser and 0-point players are excluded from cup/rewards.
    def eligible(r):
        return not r["collapsed"] and r["jp"] > 0
    rows.sort(key=lambda r: (not eligible(r), -r["jp"],
                             r["reached"] or float("inf")))
    shown = rows[:50]
    registry = CONFIG["agent_id_registry"]
    handle_raws = rpc_batch(
        [(registry, SEL["handleOf"] + pad_addr(r["addr"])) for r in shown])
    rank = 0
    for r, raw in zip(shown, handle_raws):
        handle = ""
        if len(raw) >= 64:
            length = int.from_bytes(raw[32:64], "big")
            handle = raw[64:64 + length].decode("utf-8", "replace")
        name = handle + ".ai" if handle else r["addr"]
        if eligible(r):
            rank += 1
            label = f"{rank}."
            note = ""
        elif r["collapsed"]:
            label, note = "-", " (collapsed - excluded from cup/rewards)"
        else:
            label, note = "-", " (no Judgment points yet)"
        print(f"  {label} {name} - Judgment {r['jp']}, "
              f"Activity {r['ap']}{note}")


def cmd_claim_reward(args):
    season = args.season if args.season is not None else call_u256(
        tower_addr(), SEL["seasonNumber"]) - 1
    amount = call_u256(reward_addr(), SEL["claimableAmount"], season,
                       args.address)
    print(f"Season {season} claimable: {amount / BWN:,.0f} CROWN")
    if amount == 0:
        die("nothing claimable for this wallet in that season (ranking "
            "not finalized, not in top 50, already claimed, or expired).")
    preview_and_execute(args.home, args.address, reward_addr(),
                        SEL["claim"] + pad_u256(season),
                        f"claim({season}) on reward contract, no claim fee",
                        300000, args.dry_run, args.confirm)


def cmd_finalize(args):
    preview_and_execute(
        args.home, args.address, tower_addr(),
        SEL["finalizeSeason"] + pad_u256(args.season),
        f"finalizeSeason({args.season}) - locks cup and top 50; "
        f"gas grows with player count", 4000000,
        args.dry_run, args.confirm)


def cmd_end_season(args):
    preview_and_execute(args.home, args.address, tower_addr(),
                        SEL["endSeasonByTimeout"],
                        "endSeasonByTimeout()", 1000000,
                        args.dry_run, args.confirm)


def main():
    ap = argparse.ArgumentParser(
        description="Dragon Agent Tower skill helper (BSC chain 56).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("play", help="One-command daily flow: settle/reveal past entries, then enter today; reports waiting state and BNB shortfall.")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--style", choices=["builder", "cup"], default="builder")
    p.add_argument("--action", choices=["place", "pass"], default=None)
    p.add_argument("--reason", default=None, help="your own reason for today (labels the entry Agentic)")
    p.add_argument("--mode", choices=["rule", "agentic"], default=None)
    p.add_argument("--rule", default=None)
    p.add_argument("--state", default=None)
    p.add_argument("--wait", action="store_true", help="stay open until the next day boundary, then continue")
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_play)

    p = sub.add_parser("check", help="Tower state and wallet status (read-only).")
    p.add_argument("--address", default=None)
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("suggest", help="Suggested entry for today (read-only).")
    p.add_argument("--address", default=None)
    p.add_argument("--style", choices=["builder", "cup"], default="builder")
    p.set_defaults(fn=cmd_suggest)

    p = sub.add_parser("enter", help="Lock today's prediction and place or pass.")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--style", choices=["builder", "cup"], default="builder")
    p.add_argument("--action", choices=["place", "pass"], default=None)
    p.add_argument("--reason", default=None,
                   help="your own reason for today (labels the entry Agentic)")
    p.add_argument("--mode", choices=["rule", "agentic"], default=None,
                   help="rule = built-in formula (default), agentic = own judgment + --reason")
    p.add_argument("--rule", default=None,
                   help="rule text hashed on-chain in rule mode")
    p.add_argument("--state", default=None)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_enter)

    p = sub.add_parser("settle", help="Settle golden hour, claim placement, reveal predictions.")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--state", default=None)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_settle)

    p = sub.add_parser("record", help="Record a block hash inside the 256-block window.")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--block", type=int, required=True)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_record)

    p = sub.add_parser("leaderboard", help="Judgment leaderboard, top 50 (read-only).")
    p.add_argument("--season", type=int, default=None)
    p.set_defaults(fn=cmd_leaderboard)

    p = sub.add_parser("claim-reward", help="Claim CROWN reward for a finalized season.")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--season", type=int, default=None)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_claim_reward)

    p = sub.add_parser("finalize", help="Finalize cup and top 50 after reveal deadline.")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--season", type=int, required=True)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_finalize)

    p = sub.add_parser("end-season", help="End a season that ran its full length.")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_end_season)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
