import concurrent.futures
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/social-search"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
from memory import canon, merge  # noqa: E402


class Portable(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.user = self.base / "old user"
        self.setup_user(self.user)

    def setup_user(self, home):
        self.home = home
        home.mkdir(exist_ok=True)
        self.cmd = str(home / ".local/bin/social-search")
        self.db = home / ".local/share/social-search/memory.sqlite3"
        self.roots = [
            home / p / "social-search"
            for p in [".agents/skills", ".gemini/config/skills", ".claude/skills"]
        ]

    def call(self, *args, data="", fail=False):
        env = dict(
            os.environ,
            HOME=str(self.home),
            PATH=str(self.home / ".local/bin") + os.pathsep + os.environ["PATH"],
            PYTHONDONTWRITEBYTECODE="1",
        )
        env.pop("SOCIAL_SEARCH_DB", None)
        r = subprocess.run(
            args,
            cwd=self.home,
            env=env,
            input=data,
            text=True,
            capture_output=True,
            timeout=25,
        )
        self.assertEqual(r.returncode != 0, fail, r.stderr + r.stdout)
        return r.stdout

    def install(self, *args, fail=False):
        return self.call(sys.executable, str(ROOT / "install.py"), *args, fail=fail)

    def test_lifecycle_and_three_agents(self):
        self.install("--dry-run")
        self.assertFalse(Path(self.cmd).exists())
        self.install()
        self.install()
        self.assertFalse(self.db.exists())
        for path in self.roots:
            self.assertEqual(path.resolve(), SKILL)
        cmd1, cmd2, cmd3 = [str(x / "scripts/social-search") for x in self.roots]
        example = {
            "url": "https://x.com/person/status/123?tracking=abc",
            "summary": "Review 1",
            "channel": "summary",
        }
        self.call(
            cmd1, "memory", "--topic", "t", "ingest", "-", data=json.dumps(example)
        )
        self.call(
            cmd2, "memory", "--topic", "t", "ingest", "-", data=json.dumps(example)
        )
        records = json.loads(self.call(cmd3, "memory", "--topic", "t", "changes"))
        self.assertEqual(len(records), 1)
        self.assertNotIn("tracking", str(records))
        self.assertEqual(self.db.stat().st_mode & 0o077, 0)
        self.assertEqual(json.loads(self.call(self.cmd, "topics"))[0]["topic"], "t")
        self.install("uninstall")
        self.assertTrue(self.db.is_file())
        self.assertFalse(any(p.exists() for p in self.roots))
        self.install()
        self.assertEqual(
            json.loads(self.call(self.cmd, "memory", "--topic", "t", "checkpoint"))[
                "seq"
            ],
            1,
        )

    def test_migrate_and_protect_existing_data(self):
        self.install()
        rec = json.dumps(dict(url="https://example.org/p/1", summary="Headline"))
        self.call(self.cmd, "memory", "--topic", "a", "ingest", "-", data=rec)
        self.call(self.cmd, "memory", "--topic", "a", "flag", "author", "Bob", "watch")
        target = self.base / "backup.sqlite3"
        self.call(self.cmd, "backup", str(target))
        self.call(self.cmd, "backup", str(target), fail=True)
        self.setup_user(self.base / "new user")
        self.install()
        self.assertEqual(json.loads(self.call(self.cmd, "topics")), [])
        self.assertFalse(self.db.exists())
        bad = self.base / "bad.db"
        bad.write_text("unrelated")
        self.call(self.cmd, "restore", str(bad), fail=True)
        self.assertFalse(self.db.exists())
        self.call(self.cmd, "restore", str(target))
        self.call(self.cmd, "restore", str(target), fail=True)
        self.assertEqual(
            json.loads(self.call(self.cmd, "memory", "--topic", "a", "flags"))[0][
                "value"
            ],
            "watch",
        )
        self.assertEqual(
            json.loads(self.call(self.cmd, "memory", "--topic", "a", "changes"))[0][
                "summary"
            ],
            "Headline",
        )
        db = sqlite3.connect(self.db)
        self.assertEqual(db.execute("pragma integrity_check").fetchone()[0], "ok")
        db.close()

    def test_stdio_mcp_uses_the_same_database(self):
        self.install()

        def ask(method, **params):
            req = dict(jsonrpc="2.0", id=1, method=method, params=params)
            return json.loads(self.call(self.cmd, "mcp", data=json.dumps(req) + "\n"))[
                "result"
            ]

        def run(name, **args):
            return ask("tools/call", name=name, arguments=args)

        self.assertEqual(len(ask("tools/list")["tools"]), 3)
        self.assertEqual(json.loads(run("list_topics")["content"][0]["text"]), [])
        self.assertFalse(self.db.exists())
        r = dict(
            topic="review",
            url="https://example.org/item/1",
            channel="summary",
            summary="checked",
        )
        for status in ["new", "unchanged"]:
            self.assertEqual(
                json.loads(run("save_evidence", **r)["content"][0]["text"])["status"],
                status,
            )
        self.assertEqual(
            json.loads(self.call(self.cmd, "memory", "--topic", "review", "changes"))[
                0
            ]["summary"],
            "checked",
        )
        self.assertTrue(run("save_evidence", **r, db="/tmp/not-permitted")["isError"])
        self.assertTrue(run("read_changes", topic="review", limit=-1)["isError"])
        self.assertEqual(
            json.loads(
                run("read_changes", topic="review", after=1)["content"][0]["text"]
            ),
            [],
        )
        self.assertEqual(
            json.loads(run("read_changes", topic="review")["content"][0]["text"])[0][
                "summary"
            ],
            "checked",
        )

    def test_foreign_files_preserved(self):
        foreign = self.roots[-1]
        foreign.mkdir(parents=True)
        (foreign / "note").write_text("user")
        self.install(fail=True)
        self.assertFalse(self.roots[0].exists())
        self.install("uninstall")
        self.assertEqual((foreign / "note").read_text(), "user")

    def test_replay_and_card_update(self):
        self.install()
        f = self.home / "cards.json"

        def save(text):
            f.write_text(
                json.dumps(
                    {
                        "items": [
                            dict(
                                id="a" * 24,
                                note_card=dict(
                                    display_title=text, type="normal", image_list=[]
                                ),
                            )
                        ]
                    }
                )
            )
            return json.loads(
                self.call(self.cmd, "pool", "--top", str(f), "--topic", "x", "--save")
            )

        self.assertEqual(save("open")["selected"][0]["status"], "new")
        self.assertEqual(save("open")["selected"], [])
        self.assertEqual(save("closed")["selected"][0]["status"], "changed")
        self.assertEqual(merge(list("abcdefgh"), list("aijklmnop")), list("abicdjek"))
        self.assertEqual(merge(["a"], ["a", "b", "c"]), ["a", "b", "c"])
        self.assertEqual(
            canon("https://arxiv.org/pdf/2601.00000v2.pdf"),
            "https://arxiv.org/abs/2601.00000v2",
        )

    def test_shared_writer_and_transaction(self):
        self.install()
        row = json.dumps({"url": "https://example.org/p/1", "summary": "One"})

        def ingest(_):
            return self.call(
                self.cmd, "memory", "--topic", "topic", "ingest", "-", data=row
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as worker:
            list(worker.map(ingest, range(2)))
        self.assertEqual(
            len(
                json.loads(self.call(self.cmd, "memory", "--topic", "topic", "changes"))
            ),
            1,
        )
        self.call(
            self.cmd,
            "memory",
            "--topic",
            "other",
            "ingest",
            "-",
            data=row + "\n{}",
            fail=True,
        )
        self.assertEqual(
            json.loads(self.call(self.cmd, "memory", "--topic", "other", "changes")), []
        )


if __name__ == "__main__":
    unittest.main()
