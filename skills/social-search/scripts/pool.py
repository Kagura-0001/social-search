"""Local adapter for x-search JSON, Redbook JSON and reviewed browser cards. No network."""

import argparse
import json
import os
import re
from pathlib import Path

from memory import Memory, canon, db_path, merge


def rows(data):
    if isinstance(data, dict) and "items" in data and not data.get("error"):
        data = data["items"]
    if not isinstance(data, list):
        raise ValueError("Unexpected input or failed retrieval. Do not cache as empty.")
    for r in data:
        if "note_card" in r:
            n = r["note_card"]
            if not n:
                continue
            if not re.fullmatch("[0-9a-z]{24}", str(r.get("id", ""))):
                continue
            yield dict(
                url="https://www.xiaohongshu.com/explore/" + r["id"],
                summary=n.get("display_title", ""),
                revision=[n.get("type"), len(n.get("image_list") or [])],
            )
        elif "url" in r:
            t = r.get("summary", r.get("text", ""))
            t = re.sub(
                r"https?://\S+", lambda z: z.group(0).split("?")[0].split("#")[0], t
            )
            yield dict(url=canon(r["url"]), summary=t, revision=r.get("revision", ""))
        elif "model_type" not in r:
            raise ValueError("Missing card URL")


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--topic", required=True)
    p.add_argument("--db", type=Path, default=db_path())
    p.add_argument(
        "--top", type=Path, help="X top, Redbook result or normalized browser card list"
    )
    p.add_argument("--latest", type=Path)
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--recent", type=int, default=3)
    p.add_argument(
        "--all", action="store_true", help="Also show older, unchanged cards."
    )
    p.add_argument(
        "--compact",
        action="store_true",
        help="Return only the shortlist, keeping total counts.",
    )
    p.add_argument(
        "--save",
        action="store_true",
        help="Record all observed cards, not details or summaries.",
    )
    a = p.parse_args()
    if not a.top and not a.latest:
        p.error("Supply at least one file.")
    if min(a.limit, a.recent) < 0:
        p.error("Negative limits are invalid.")
    m = Memory(a.db if a.save or a.db.exists() else ":memory:")
    cards = {}
    paths = [a.top, a.latest]
    tabs = [[], []]
    result = {}
    for tab, path in enumerate(paths):
        if not path:
            continue
        for row in rows(json.loads(path.read_text(encoding="utf-8"))):
            key = canon(row["url"])
            tabs[tab].append(key)
            if key not in cards or len(row["summary"]) > len(cards[key]["summary"]):
                cards[key] = row
    with m.db:
        for k, r in cards.items():
            one = m.ingest(a.topic, r)
            if a.all or one["status"] != "unchanged":
                result[k] = dict(
                    **one,
                    summary=r["summary"],
                    tabs=[
                        x for x, source in zip(("top", "latest"), tabs) if k in source
                    ],
                )
        if not a.save:
            m.db.rollback()
    m.close()
    ordered = merge(
        *[[k for k in x if k in result] for x in tabs], a.limit, min(a.recent, a.limit)
    )
    print(
        json.dumps(
            dict(
                saved=a.save,
                observed=len(cards),
                eligible=len(result),
                selected=[result[k] for k in ordered],
                other_eligible=[]
                if a.compact
                else [result[k] for k in result if k not in ordered],
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
