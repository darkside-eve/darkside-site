#!/usr/bin/env python3
"""Update data.json for the DarkSide. alliance landing page.

Pulls a fresh snapshot from zKillboard (stats + latest kills) and ESI
(names for ships, systems, pilots, corporations; alliance member corps;
top group names) and rewrites data.json in place.

Rules:
- Python stdlib only.
- User-Agent is mandatory (zKill rejects requests without one).
- >= 2s sleep between zKill requests; retries x3 with backoff on 5xx/429.
- Idempotent on failure: if zKill/ESI is unreachable, data.json is NOT
  touched and the script exits non-zero (CI keeps the last snapshot).

Usage: python scripts/update_data.py [path/to/data.json]
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ALLIANCE_ID = 99004804
FEED_SIZE = 12
TOP_GROUPS = 6
ZKILL_SLEEP = 2.0          # seconds between zKill requests
RETRIES = 3
BACKOFF = 5.0              # seconds, doubles per retry
UA = "darkside-site-updater/1.0 (github.com/<org>/darkside-site)"
ZKILL_API = "https://zkillboard.com/api/"
ESI = "https://esi.evetech.net/latest"


class FetchError(Exception):
    pass


def http_request(req: urllib.request.Request, timeout: int = 30) -> bytes:
    """GET/POST with retry x3 + exponential backoff on 5xx/429/network errors."""
    last_err = None
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code < 500 and e.code != 429:
                raise FetchError(f"{req.full_url} -> HTTP {e.code}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last_err = e
        if attempt < RETRIES:
            wait = BACKOFF * (2 ** (attempt - 1))
            print(f"  retry {attempt}/{RETRIES} after {wait:.0f}s ({last_err})", file=sys.stderr)
            time.sleep(wait)
    raise FetchError(f"{req.full_url} failed after {RETRIES} attempts: {last_err}")


def http_get(url: str, timeout: int = 30) -> bytes:
    return http_request(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"}), timeout)


def get_json(url: str) -> object:
    return json.loads(http_get(url).decode("utf-8"))


def zkill(path: str) -> object:
    return get_json(ZKILL_API + path)


def esi_post_names(ids: list) -> dict:
    """POST /universe/names/ with a BARE id array (not {"ids": ...})."""
    if not ids:
        return {}
    payload = json.dumps(list(set(ids))).encode("utf-8")
    req = urllib.request.Request(
        ESI + "/universe/names/",
        data=payload,
        headers={"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json"},
        method="POST",
    )
    rows = json.loads(http_request(req).decode("utf-8"))
    return {row["id"]: row["name"] for row in rows}


def esi_group_name(group_id: int) -> str:
    return get_json(f"{ESI}/universe/groups/{group_id}/")["name"]


def main() -> int:
    if len(sys.argv) > 2:
        print(f"usage: {sys.argv[0]} [data.json]", file=sys.stderr)
        return 2
    data_path = Path(sys.argv[1] if len(sys.argv) == 2 else
                     Path(__file__).resolve().parent.parent / "data.json")

    current = json.loads(data_path.read_text(encoding="utf-8"))

    print("zKill: fetching stats...")
    stats_raw = zkill(f"stats/allianceID/{ALLIANCE_ID}/")
    time.sleep(ZKILL_SLEEP)

    print("zKill: fetching kills (bare path, local [:12] cut)...")
    kills_raw = zkill(f"kills/allianceID/{ALLIANCE_ID}/")[:FEED_SIZE]

    # --- resolve names via ESI (one POST, bare array) -------------------
    ids = []
    for k in kills_raw:
        v = k.get("victim", {})
        ids += [v.get("ship_type_id"), k.get("solar_system_id"),
                v.get("character_id"), v.get("corporation_id")]
    ids = [int(i) for i in ids if i]

    print(f"ESI: resolving {len(set(ids))} names...")
    names = esi_post_names(ids)
    time.sleep(ZKILL_SLEEP)

    print("ESI: alliance member corporations...")
    corp_ids = get_json(f"{ESI}/alliances/{ALLIANCE_ID}/corporations/")
    corp_names = esi_post_names(corp_ids)
    corporations = sorted(
        ({"id": cid, "n": corp_names.get(cid, str(cid))} for cid in corp_ids),
        key=lambda c: c["n"],
    )

    # --- assemble --------------------------------------------------------
    feed = []
    for k in kills_raw:
        v = k.get("victim", {})
        feed.append({
            "hm": k["killmail_time"][11:16],
            "ship_type_id": v["ship_type_id"],
            "ship": names.get(v["ship_type_id"], str(v["ship_type_id"])),
            "system": names.get(k["solar_system_id"], str(k["solar_system_id"])),
            "victim": names.get(v.get("character_id"), "Unknown"),
            "corp": names.get(v.get("corporation_id"), "Unknown"),
            "isk": float(k.get("zkb", {}).get("totalValue", 0.0)),
            "url": f"https://zkillboard.com/kill/{k['killmail_id']}/",
        })

    isk_d = float(stats_raw.get("iskDestroyed", 0))
    isk_l = float(stats_raw.get("iskLost", 0))
    denom = isk_d + isk_l
    info = stats_raw.get("info", {})
    member_count = info.get("memberCount")
    stats = {
        "iskDestroyed": isk_d,
        "shipsDestroyed": int(stats_raw.get("shipsDestroyed", 0)),
        "efficiency": round(isk_d / denom * 100, 1) if denom else 0.0,
        "members": int(member_count) if member_count is not None else None,
        "founded_year": current.get("stats", {}).get("founded_year", 2014),
    }

    groups_raw = stats_raw.get("groups", {})
    def group_isk(gid: int) -> float:
        g = groups_raw.get(str(gid)) or groups_raw.get(gid) or {}
        return float(g.get("iskDestroyed", 0))
    ranked = sorted(
        (int(gid) for gid, g in groups_raw.items() if g.get("shipsDestroyed", 0) > 0),
        key=group_isk,
        reverse=True,
    )[:TOP_GROUPS]
    top_groups = []
    for gid in ranked:
        g = groups_raw.get(str(gid), groups_raw.get(gid, {}))
        top_groups.append({
            "name": esi_group_name(gid),
            "kills": int(g.get("shipsDestroyed", 0)),
            "iskD": float(g.get("iskDestroyed", 0)),
        })
        time.sleep(0.2)

    out = {
        "site": current.get("site", {}),
        "data_updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stats": stats,
        "kill_feed": feed,
        "top_groups": top_groups,
        "corporations": corporations,
    }

    # --- atomic write (only after every fetch succeeded) -----------------
    tmp = data_path.with_name(data_path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, data_path)
    except OSError:
        if tmp.exists():
            tmp.unlink()
        raise
    print(f"OK: data.json updated ({len(feed)} kills, {len(corporations)} corps, "
          f"{len(top_groups)} top groups)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FetchError as e:
        print(f"FATAL: {e}", file=sys.stderr)
        print("data.json left untouched", file=sys.stderr)
        sys.exit(1)
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        print(f"FATAL: network error: {e}", file=sys.stderr)
        print("data.json left untouched", file=sys.stderr)
        sys.exit(1)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
        print(f"FATAL: bad data from API: {e}", file=sys.stderr)
        print("data.json left untouched", file=sys.stderr)
        sys.exit(1)
