#!/usr/bin/env python3
"""Add every recording that appears on the original site to the app's catalog.

The app reads app/catalog.json from this copy of the site. This script reads the
original site (nasser-qatami.github.io/qatami), turns it into app tracks with
build_catalog.py, and appends the tracks that app/catalog.json does not have yet.
It only adds: nothing already in the catalog is changed or removed.
"""
import datetime
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_catalog as bc  # noqa: E402

ORIGINAL = "https://nasser-qatami.github.io/qatami/index.html"
CATALOG = os.path.join(os.path.dirname(HERE), "app", "catalog.json")
KIND_ORDER = {"ramadan": 0, "fard": 1, "release": 2, "mushaf": 3, "misc": 4}


def main():
    html = bc.load_html(f"{ORIGINAL}?t={int(time.time())}")
    fresh, _ = bc.build(html)
    with open(CATALOG, encoding="utf-8") as f:
        cat = json.load(f)

    ids = {t["id"] for c in cat["collections"] for t in c["tracks"]}
    urls = {t["url"] for c in cat["collections"] for t in c["tracks"]}
    # recordings already joined into one track per night, or left out on purpose
    urls |= set(cat.get("syncSkip", []))
    by_id = {c["id"]: c for c in cat["collections"]}
    added = []
    for col in fresh["collections"]:
        new = []
        for t in col["tracks"]:
            if t["url"] in urls:
                continue
            if t["id"] in ids:
                # same id, different recording: keep both
                base, n = t["id"], 2
                while f"{base}-{n}" in ids:
                    n += 1
                t["id"] = f"{base}-{n}"
            ids.add(t["id"])
            urls.add(t["url"])
            new.append(t)
        if not new:
            continue
        if col["id"] in by_id:
            by_id[col["id"]]["tracks"].extend(new)
        else:
            col = dict(col, tracks=new)
            cat["collections"].append(col)
            by_id[col["id"]] = col
        added += [f'{t["id"]}  {t.get("title", "")}' for t in new]

    if not added:
        print("nothing new on the original site")
        return
    cat["collections"].sort(key=lambda c: (KIND_ORDER.get(c.get("kind"), 9), -(c.get("year") or 0)))
    cat["generatedAt"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(CATALOG, "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, separators=(",", ":"))
    print(f"added {len(added)} recordings:")
    for a in added:
        print("  " + a)


if __name__ == "__main__":
    main()
