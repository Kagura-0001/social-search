"""Small, offline evidence store. Python 3.9+. No platform requests, login or publishing."""

import argparse
import datetime
import hashlib
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


def db_path():
    value = os.environ.get("SOCIAL_SEARCH_DB")
    if value:
        path = Path(value).expanduser()
        if not path.is_absolute():
            raise ValueError("SOCIAL_SEARCH_DB must be absolute")
        return path
    return Path.home() / ".local" / "share" / "social-search" / "memory.sqlite3"


def canon(url):
    u = urlsplit(url.strip())
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        raise ValueError("Use public HTTPS links without credentials.")
    path = u.path.rstrip("/")
    host = u.hostname.lower()
    if host in ("twitter.com", "www.twitter.com", "www.x.com", "x.com"):
        host = "x.com"
        m = re.search(r"/status/(\d+)", path)
        if m:
            return "https://x.com/i/status/" + m.group(1)
    if host in ("www.xiaohongshu.com", "xiaohongshu.com") and re.match(
        r"^/(?:explore|search_result)/[0-9a-z]{24}$", path
    ):
        return "https://www.xiaohongshu.com/explore/" + path.split("/")[-1]
    if host in ("www.arxiv.org", "arxiv.org") and path.startswith(("/pdf/", "/abs/")):
        return "https://arxiv.org/abs/" + re.sub(r"\.pdf$", "", path.split("/", 2)[2])
    if host == "github.com" and len(path.split("/")) == 3:
        path = path.removesuffix(".git").lower()
    return urlunsplit(("https", host, path, "", ""))


def merge(top, latest, k=8, reserve=3):
    """Reserve recent-only slots when both lists are populated. Preserve all evidence elsewhere."""
    if not 0 <= reserve <= k:
        raise ValueError("Require 0 <= reserve <= k")
    a = list(dict.fromkeys(top))
    seen = set(a)
    b = [x for x in dict.fromkeys(latest) if x not in seen]
    n = min(reserve, len(b))
    t = min(k - n, len(a))
    n = min(k - t, len(b))
    out = []
    ai = bi = 0
    for i in range(1, n + t + 1):
        if i * n // (n + t) > bi:
            out.append(b[bi])
            bi += 1
        else:
            out.append(a[ai])
            ai += 1
    return out


def signature(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


class Memory:
    def __init__(self, path):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(p, timeout=8)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA cache_size=-1024;
        CREATE TABLE IF NOT EXISTS observations(
          seq INTEGER PRIMARY KEY, topic TEXT, item TEXT, channel TEXT, version TEXT,
          observed TEXT, author TEXT, project TEXT, summary TEXT, ref TEXT);
        CREATE INDEX IF NOT EXISTS lastver ON observations(topic,item,channel,seq DESC);
        CREATE TABLE IF NOT EXISTS flags(topic TEXT, kind TEXT, subject TEXT, value TEXT,
          changed TEXT, PRIMARY KEY(topic,kind,subject));
        """)

    def previous(self, topic, item, channel):
        return self.db.execute(
            "SELECT * FROM observations WHERE topic=? AND item=? AND channel=? ORDER BY seq DESC LIMIT 1",
            (topic, item, channel),
        ).fetchone()

    def diff(self, topic, item, channel, ver):
        old = self.previous(topic, item, channel)
        return (
            "new"
            if old is None
            else "unchanged"
            if old["version"] == ver
            else "changed"
        )

    def put(
        self,
        topic,
        item,
        channel,
        ver,
        observed=None,
        author="",
        project="",
        summary="",
        ref="",
    ):
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")
        state = self.diff(topic, item, channel, ver)
        if state != "unchanged":
            self.db.execute(
                "INSERT INTO observations(topic,item,channel,version,observed,author,project,summary,ref) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    topic,
                    item,
                    channel,
                    ver,
                    observed or stamp(),
                    author,
                    project,
                    summary,
                    ref,
                ),
            )
        return state

    def ingest(self, topic, r):
        # Keep only explicit fields. No raw responses, media signatures, redirects, or credentials.
        item = canon(r["url"])
        channel = r.get("channel", "card")
        if channel not in (
            "card",
            "detail",
            "paper",
            "image",
            "comment",
            "demo",
            "summary",
            "project",
            "unavailable",
        ):
            raise ValueError("Unsupported evidence channel")
        locator = str(r.get("locator", ""))[:100]
        if channel in ("comment", "image", "demo") and not locator:
            raise ValueError("Give each comment/image/demo a stable locator")
        if locator:
            channel += ":" + locator
        text = " ".join(str(r.get("summary", "")).split())
        project = str(r.get("project", ""))
        if "://" in project:
            project = canon(project)
        ref = canon(r["source"]) if r.get("source") else ""
        if re.search(
            r"(?i)cookie|xsec_token|auth_token|ct0=|https?://\S+\?|bearer\s",
            " ".join([text, locator, project, str(r.get("author", ""))]),
        ):
            raise ValueError("Remove credentials or query strings before import")
        if not text and not r.get("revision"):
            raise ValueError("summary or revision required")
        ver = signature(
            [text, r.get("revision", ""), ref, project, r.get("author", "")]
        )
        state = self.put(
            topic,
            item,
            channel,
            ver,
            author=r.get("author", ""),
            project=project,
            summary=text,
            ref=ref,
        )
        return dict(item=item, channel=channel, status=state)

    def since(self, topic, seq=0):
        return [
            dict(x)
            for x in self.db.execute(
                "SELECT * FROM observations WHERE topic=? AND seq>? ORDER BY seq",
                (topic, seq),
            )
        ]

    def flag(self, topic, kind, subject, value):
        allowed = {
            "author": ("watch", "unwatch"),
            "job": ("seen", "interested", "applied", "closed"),
        }
        if value not in allowed.get(kind, ()):
            raise ValueError("Unknown flag")
        if kind == "job":
            subject = canon(subject)
        if kind == "author" and not re.fullmatch(r"@?[\w.-]{1,100}", subject):
            raise ValueError("Use a public author handle")
        self.db.execute(
            "INSERT OR REPLACE INTO flags VALUES(?,?,?,?,?)",
            (topic, kind, subject, value, stamp()),
        )

    def close(self):
        self.db.close()


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=db_path())
    ap.add_argument("--topic")
    cmd = ap.add_subparsers(dest="cmd", required=True)
    i = cmd.add_parser("ingest")
    i.add_argument("jsonl", help="Reviewed JSONL evidence, or - for stdin")
    d = cmd.add_parser("changes")
    d.add_argument("--after", default=0, type=int)
    f = cmd.add_parser("flag")
    f.add_argument("kind")
    f.add_argument("subject")
    f.add_argument("value")
    cmd.add_parser("flags")
    cmd.add_parser("checkpoint")
    cmd.add_parser("topics")
    a = ap.parse_args()
    if a.cmd != "topics" and not a.topic:
        ap.error("Pass --topic NAME before the command.")
    if a.cmd not in ("ingest", "flag") and not a.db.exists():
        print('{"seq":0}' if a.cmd == "checkpoint" else "[]")
        return
    m = Memory(a.db)
    try:
        with m.db:
            if a.cmd == "topics":
                out = [
                    dict(x)
                    for x in m.db.execute(
                        "SELECT topic, count(*) AS revisions, max(seq) AS checkpoint FROM observations GROUP BY topic ORDER BY checkpoint DESC"
                    )
                ]
            elif a.cmd == "ingest":
                stream = (
                    sys.stdin if a.jsonl == "-" else open(a.jsonl, encoding="utf-8")
                )
                with stream:
                    out = [
                        m.ingest(a.topic, json.loads(line))
                        for line in stream
                        if line.strip()
                    ]
            elif a.cmd == "changes":
                out = m.since(a.topic, a.after)
            elif a.cmd == "flag":
                m.flag(a.topic, a.kind, a.subject, a.value)
                out = {"saved": True}
            elif a.cmd == "flags":
                out = [
                    dict(x)
                    for x in m.db.execute(
                        "SELECT * FROM flags WHERE topic=?", (a.topic,)
                    )
                ]
            elif a.cmd == "checkpoint":
                out = {
                    "seq": m.db.execute(
                        "SELECT coalesce(max(seq),0) FROM observations WHERE topic=?",
                        (a.topic,),
                    ).fetchone()[0]
                }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    finally:
        m.close()


if __name__ == "__main__":
    main()
