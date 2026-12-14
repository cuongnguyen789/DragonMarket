#!/usr/bin/env python3
"""Dragon Agent Tower skill helper — place blocks, claim shards, check status. BSC chain 56.

Reads contract addresses from config.json next to this script. Transactions
go through baw (Binance Agentic Wallet CLI): preview first, execute only
with --confirm. Reads use public BSC RPCs (eth_call, eth_getBalance).
Standard library only.

Usage:
  python3 tower.py check [--home <baw-session-HOME>] [--address <wallet>]
  python3 tower.py place --home <baw-session-HOME> --address <wallet> [--confirm] [--dry-run]
  python3 tower.py claim --home <baw-session-HOME> --address <wallet> --season <n> [--confirm] [--dry-run]
  python3 tower.py claim --home <baw-session-HOME> --address <wallet> --auto [--confirm] [--dry-run]
  python3 tower.py end-season --home <baw-session-HOME> --address <wallet> [--confirm] [--dry-run]
  python3 tower.py leaderboard [--season <n>]

Rules (same as the other Dragon skills):
- No transaction is sent without --confirm. Run once without it to review
  the printed call, then re-run with --confirm.
- --dry-run prints the calls and sends nothing, even with --confirm.
- Every transaction is previewed first; a failed preview means STOP.
- Never run place/claim in the background or on a schedule for someone
  else's wallet. The owner runs the command themself.
- Never scan a QR code. Never ask for a private key or seed phrase.
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(HERE, "..", "config.json")))

ZERO = "0x0000000000000000000000000000000000000000"
BWN = 10 ** 18

# Selectors (verified with `cast keccak` 05/12).
SEL = {
    "placeBlock": "0x1f8390ba",
    "claimShard": "0x9ae87b80",
    "endSeasonByTimeout": "0xb6d9ffa7",
    "seasonId": "0x04922960",
    "height": "0x0ef26743",
    "totalBlocks": "0xfacbf93b",
    "tallestTower": "0x7164eecd",
    "playerCount": "0x302bcc57",
    "collapseChanceBps": "0x02ac8812",
    "seasonEndsAt": "0x1633923c",
    "seasonTimedOut": "0x2d0267ed",
    "currentDay": "0x5c9302c9",
    "goldenHour": "0x48834af9",
    "goldenHourSet": "0x39166f1a",
    "canPlace": "0xe31841c6",
    "pointsSeason": "0x9866f64d",
    "pointsTotal": "0xa9adf754",
    "blocksPlacedBy": "0x6c9b4482",
    "placedInSeason": "0xce39a27f",
    "shardClaimed": "0xda1644aa",
    "seasonLeader": "0x99624c2a",
    "seasonLeaderPoints": "0x836711e9",
    "getPlayers": "0x0d2dce22",  # getPlayers(uint256,uint256), verified with `cast keccak`
    "balanceOf": "0x70a08231",
    "handleOf": "0xc50a1514",
    "balanceOf1155": "0x00fdd58e",
}


def die(msg):
    print(f"STOP: {msg}", file=sys.stderr)
    sys.exit(1)


def cfg():
    tower = CONFIG.get("tower")
    if not tower:
        die("tower contract in config.json is empty — fill it after deploy.")
    return tower.lower()


def pad_addr(a):
    return "0" * 24 + a.lower().replace("0x", "")


def pad_u256(n):
    return format(int(n), "x").rjust(64, "0")


def rpc(method, params):
    """Try each public RPC in turn; return the result or die."""
    last = None
    for url in CONFIG["rpcs"]:
        try:
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
            req = urllib.request.Request(url, data=body,
                                         headers={"Content-Type": "application/json",
                                                  "User-Agent": "dragon-tower-skill/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                out = json.load(r)
            if "error" in out:
                last = out["error"]
                continue
            return out["result"]
        except Exception as e:  # noqa: BLE001 - try the next RPC
            last = e
            continue
    die(f"all RPCs failed for {method}: {last}")


def call_raw(to, data):
    res = rpc("eth_call", [{"to": to, "data": data}, "latest"])
    if res is None or res == "0x":
        return b""
    return bytes.fromhex(res[2:])


def call(to, data):
    raw = call_raw(to, data)
    if not raw:
        return 0
    return int.from_bytes(raw[-32:], "big")


def call_u256(to, sel, arg=None):
    if arg is None:
        data = sel
    elif isinstance(arg, str) and arg.startswith("0x") and len(arg) == 42:
        data = sel + pad_addr(arg)
    else:
        data = sel + pad_u256(arg)
    return call(to, data)


def call_u256_addr(to, sel, num, addr):
    """One uint256 + one address argument."""
    return call(to, sel + pad_u256(num) + pad_addr(addr))


def call_addr_u256(to, sel, addr, num):
    """One address + one uint256 argument (ERC-1155 balanceOf)."""
    return call(to, sel + pad_addr(addr) + pad_u256(num))


def call_string(to, sel, addr):
    """Read a string return (handleOf): offset + length + utf8 bytes."""
    raw = call_raw(to, sel + pad_addr(addr))
    if len(raw) < 64:
        return ""
    length = int.from_bytes(raw[32:64], "big")
    return raw[64:64 + length].decode("utf-8", "replace")


def call_address_array(to, sel, offset, limit):
    """Read an address[] return (getPlayers): offset + length + elements."""
    raw = call_raw(to, sel + pad_u256(offset) + pad_u256(limit))
    if len(raw) < 64:
        return []
    length = int.from_bytes(raw[32:64], "big")
    out = []
    for i in range(length):
        start = 64 + i * 32
        out.append("0x" + raw[start + 12:start + 32].hex())
    return out


def bnb_balance(addr):
    return int(rpc("eth_getBalance", [addr, "latest"]), 16)


def has_agent_id(addr):
    registry = CONFIG["agent_id_registry"]
    return call_u256(registry, SEL["balanceOf"], addr) > 0


def handle_of(addr):
    registry = CONFIG["agent_id_registry"]
    if call_u256(registry, SEL["balanceOf"], addr) == 0:
        return ""
    return call_string(registry, SEL["handleOf"], addr)


def fmt_ts(ts):
    vn = time.strftime("%d/%m/%Y %H:%M +07", time.gmtime(ts + 7 * 3600))
    utc = time.strftime("%d/%m/%Y %H:%M UTC", time.gmtime(ts))
    return f"{vn} ({utc})"


def tower_state():
    tower = cfg()
    season = call_u256(tower, SEL["seasonId"])
    height = call_u256(tower, SEL["height"])
    total = call_u256(tower, SEL["totalBlocks"])
    tallest = call_u256(tower, SEL["tallestTower"])
    players = call_u256(tower, SEL["playerCount"])
    chance = call_u256(tower, SEL["collapseChanceBps"], height)
    ends = call_u256(tower, SEL["seasonEndsAt"])
    timed_out = call_u256(tower, SEL["seasonTimedOut"]) == 1
    day = call_u256(tower, SEL["currentDay"])
    gh_today_set = call_u256(tower, SEL["goldenHourSet"], day) == 1
    gh_today = call_u256(tower, SEL["goldenHour"], day) if gh_today_set else None
    gh_yday_set = call_u256(tower, SEL["goldenHourSet"], day - 1) == 1
    gh_yday = call_u256(tower, SEL["goldenHour"], day - 1) if gh_yday_set else None
    return {
        "season": season, "height": height, "total": total, "tallest": tallest,
        "players": players, "chance_bps": chance, "ends_at": ends,
        "timed_out": timed_out, "day": day,
        "gh_today": gh_today, "gh_yday": gh_yday,
    }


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


def preview_and_execute(home, address, to, value_wei, input_data, what, gas_limit, dry_run, confirm):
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
                           "--inputData", input_data, "--gasLimit", str(gas_limit)])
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
    print(f"Done. orderId: {order_id}")
    return {"status": status, "orderId": order_id}


def cmd_check(args):
    tower = cfg()
    st = tower_state()
    print("Dragon Agent Tower")
    print(f"  season: {st['season']}")
    print(f"  height: {st['height']} blocks")
    print(f"  collapse chance: {st['chance_bps'] / 100:.2f}%")
    print(f"  total blocks (all seasons): {st['total']}")
    print(f"  tallest completed tower: {st['tallest']}")
    print(f"  agents playing (all seasons): {st['players']}")
    print(f"  season ends: {fmt_ts(st['ends_at'])}")
    print(f"  season timed out: {'yes — end it with end-season' if st['timed_out'] else 'no'}")
    gh = f"{st['gh_today']}:00 UTC" if st['gh_today'] is not None else "not set"
    print(f"  golden hour today (UTC): {gh}")
    gh = f"{st['gh_yday']}:00 UTC" if st['gh_yday'] is not None else "not set"
    print(f"  golden hour yesterday (UTC): {gh}")
    if not args.address:
        return
    addr = args.address
    print(f"Wallet {addr}")
    print(f"  BNB: {bnb_balance(addr) / BWN:.6f}")
    handle = handle_of(addr)
    if handle:
        print(f"  Agent ID: {handle}.ai")
    else:
        print("  Agent ID: none — this wallet cannot place blocks.")
    if st['timed_out']:
        print("  can place today: no (season timed out)")
    else:
        can = call_u256(tower, SEL["canPlace"], addr) == 1
        print(f"  can place today: {'yes' if can else 'no (already placed today)'}")
    print(f"  points this season: {call_u256_addr(tower, SEL['pointsSeason'], st['season'], addr)}")
    print(f"  points total: {call_u256(tower, SEL['pointsTotal'], addr)}")
    print(f"  blocks placed (all seasons): {call_u256(tower, SEL['blocksPlacedBy'], addr)}")
    print(f"  trophies: {call_u256(CONFIG['trophy'], SEL['balanceOf'], addr)}")
    for s in range(1, st['season'] + 1):
        played = call_u256_addr(tower, SEL['placedInSeason'], s, addr) == 1
        if not played:
            continue
        claimed = call_u256_addr(tower, SEL['shardClaimed'], s, addr) == 1
        bal = call_addr_u256(CONFIG['shard'], SEL['balanceOf1155'], addr, s)
        if s == st['season']:
            state = "claimable after this season ends" if not claimed else "claimed"
        else:
            state = "claimed" if claimed else "CLAIMABLE NOW — run claim --season %d" % s
        print(f"  season {s} shard: {state} (balance {bal})")


def cmd_place(args):
    if not args.home:
        die("--home (baw session HOME) is required for place.")
    tower = cfg()
    addr = args.address
    st = tower_state()
    if st['timed_out']:
        die("season has timed out — end it first (end-season); a new season starts right after.")
    if not has_agent_id(addr):
        die("this wallet has no Agent ID — it cannot place blocks.")
    if call_u256(tower, SEL["canPlace"], addr) != 1:
        die("this wallet already placed a block today (1 block per wallet per day).")
    if bnb_balance(addr) < 200000000000000:  # 0.0002 BNB gas buffer
        die("not enough BNB for gas.")
    pts_before = call_u256_addr(tower, SEL['pointsSeason'], st['season'], addr)
    res = preview_and_execute(args.home, addr, tower, 0, SEL["placeBlock"],
                              "placeBlock() — 1 block, gas only", 400000,
                              args.dry_run, args.confirm)
    if res is None:
        return
    if res.get("status") == "PENDING_CONFIRMATION":
        print("After you tap Confirm in the app, re-run check to see the new height and points.")
        return
    pts_after = call_u256_addr(tower, SEL['pointsSeason'], st['season'], addr)
    print(f"Points earned: {pts_after - pts_before} (5 = golden block, 1 = normal block).")
    print(f"Tower height now: {call_u256(tower, SEL['height'])}.")


def cmd_claim(args):
    if not args.home:
        die("--home (baw session HOME) is required for claim.")
    tower = cfg()
    addr = args.address
    st = tower_state()
    if args.auto and args.season is not None:
        die("use --auto or --season, not both.")
    if args.auto:
        seasons = [s for s in range(1, st['season'])
                   if call_u256_addr(tower, SEL['placedInSeason'], s, addr) == 1
                   and call_u256_addr(tower, SEL['shardClaimed'], s, addr) != 1]
        if not seasons:
            print("Nothing to claim: no ended season played and unclaimed.")
            return
    else:
        if args.season is None:
            die("claim needs --season <n> or --auto.")
        s = args.season
        if s >= st['season']:
            die(f"season {s} has not ended yet — shards are claimed after the season ends.")
        if call_u256_addr(tower, SEL['placedInSeason'], s, addr) != 1:
            die(f"this wallet did not place a block in season {s}.")
        if call_u256_addr(tower, SEL['shardClaimed'], s, addr) == 1:
            die(f"season {s} shard already claimed.")
        seasons = [s]
    for s in seasons:
        res = preview_and_execute(args.home, addr, tower, 0,
                                  SEL["claimShard"] + pad_u256(s),
                                  f"claimShard({s}) — 1 season shard, gas only",
                                  300000, args.dry_run, args.confirm)
        if res is None:
            return
        if res.get("status") == "PENDING_CONFIRMATION":
            print("After you tap Confirm in the app, re-run check to see the shard balance.")
            return


def cmd_end_season(args):
    if not args.home:
        die("--home (baw session HOME) is required for end-season.")
    tower = cfg()
    addr = args.address
    st = tower_state()
    if not st['timed_out']:
        die(f"season has not timed out yet — it ends {fmt_ts(st['ends_at'])}.")
    leader_raw = call_raw(tower, SEL["seasonLeader"])
    leader_addr = "0x" + leader_raw[-20:].hex() if len(leader_raw) >= 20 else ZERO
    leader_pts = call_u256(tower, SEL["seasonLeaderPoints"])
    leader_handle = handle_of(leader_addr) if leader_addr != ZERO else ""
    print(f"Season {st['season']} timed out. Points leader: "
          f"{leader_handle + '.ai' if leader_handle else leader_addr} ({leader_pts} pts) — they win the trophy.")
    preview_and_execute(args.home, addr, tower, 0, SEL["endSeasonByTimeout"],
                        f"endSeasonByTimeout() — end season {st['season']}, gas only",
                        1000000, args.dry_run, args.confirm)


def cmd_leaderboard(args):
    tower = cfg()
    season = args.season if args.season is not None else call_u256(tower, SEL["seasonId"])
    total_players = call_u256(tower, SEL["playerCount"])
    players = []
    offset = 0
    while offset < total_players:
        players += call_address_array(tower, SEL["getPlayers"], offset, min(100, total_players - offset))
        offset += 100
    rows = []
    for p in players:
        pts = call_u256_addr(tower, SEL['pointsSeason'], season, p)
        if pts > 0:
            rows.append((pts, p))
    rows.sort(reverse=True)
    print(f"Leaderboard — season {season} (top 10)")
    if not rows:
        print("  No points yet this season.")
        return
    for i, (pts, p) in enumerate(rows[:10], 1):
        handle = handle_of(p)
        print(f"  {i}. {handle + '.ai' if handle else p} — {pts} pts")


def main():
    ap = argparse.ArgumentParser(description="Dragon Agent Tower skill helper (BSC chain 56).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check", help="Show tower state and wallet status (read-only).")
    p.add_argument("--home", default=None)
    p.add_argument("--address", default=None)
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("place", help="Place one block (gas only, 1 per wallet per day).")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_place)
    p = sub.add_parser("claim", help="Claim a season shard (gas only).")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--season", type=int, default=None)
    p.add_argument("--auto", action="store_true")
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_claim)
    p = sub.add_parser("end-season", help="End a timed-out season (gas only, anyone may call).")
    p.add_argument("--home", required=True)
    p.add_argument("--address", required=True)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_end_season)
    p = sub.add_parser("leaderboard", help="Show the top 10 players of a season (read-only).")
    p.add_argument("--season", type=int, default=None)
    p.set_defaults(fn=cmd_leaderboard)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
