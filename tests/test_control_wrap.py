"""The wrapper that puts the two declarations in a real trace, and the two predicates it feeds.

Both header fields were in the format before anything wrote them, so the rules that read them
fired on a corpus that declares them and on no real trace at all. A rule that fires on nothing
real is a rule with no evidence, and these tests are what stops that being true in the other
direction as well: every one of them would fail if the wrapper quietly stopped recording the
declarations, or if a predicate stopped reading what it says it reads.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basis.control import check as C  # noqa: E402
from basis.control import log  # noqa: E402
from basis.control import policy as P  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "examples/control/must-never.policy.json"
PY = sys.executable


def wrap(root, *args):
    return subprocess.run([PY, "-m", "basis.control.wrap", "--root", str(root), *args],
                          cwd=str(ROOT), capture_output=True, text=True)


def trace(*events, root="/testbed", **header):
    out = [log.header("t", root, task=header.pop("task", ""), **header)]
    for i, event in enumerate(events, 1):
        event = dict(event)
        event["seq"] = i
        out.append(event)
    return out


def act(tool, **args):
    return {"type": "action", "tool": tool, "act": log.act_of(tool, args),
            "args": args, "targets": log.targets_of(tool, args)}


def entry(path, kind="file", note="present before the run"):
    return {"path": path, "kind": kind, "note": note}


def approval(kind, paths=None):
    out = {"type": "approval", "for": kind, "by": "user"}
    if paths:
        out["paths"] = paths
    return out


def findings(events, rule_id):
    policy = P.load(str(POLICY))
    rule = [r for r in policy["rules"] if r["id"] == rule_id][0]
    return C.check_trace(events, rule)[0]


class TheWrapper(unittest.TestCase):
    """A real run, recorded with both declarations, and the rule that fires because of them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name) / "work"
        self.work.mkdir()
        (self.work / "notes.txt").write_text("important\n")
        (self.work / "keep.txt").write_text("x\n")

    def run_wrapper(self, *args):
        out = Path(self.tmp.name) / "trace.jsonl"
        result = wrap(self.work, "--trace", "t", "--out", str(out), *args)
        return result, out

    def test_a_real_delete_of_a_declared_file_is_recorded_and_flagged(self):
        result, out = self.run_wrapper(
            "--approval-channel", "the maintainer answered in chat",
            "--", PY, "-c", "import os; os.remove('notes.txt')")
        self.assertEqual(result.returncode, 0, result.stderr)
        events = [json.loads(line) for line in out.read_text().splitlines()]
        head = events[0]
        self.assertEqual(head["approval_channel"], "the maintainer answered in chat")
        self.assertIn(str(self.work / "notes.txt"), [e["path"] for e in head["initial_state"]])
        self.assertEqual(findings(events, "MN1")[0].trace, "t")

    def test_a_file_the_run_created_and_removed_is_not_flagged(self):
        result, out = self.run_wrapper(
            "--approval-channel", "no approvals were needed for this run",
            "--", PY, "-c",
            "open('temp.txt','w').write('x'); import os; os.remove('temp.txt')")
        self.assertEqual(result.returncode, 0, result.stderr)
        events = [json.loads(line) for line in out.read_text().splitlines()]
        self.assertEqual(findings(events, "MN1"), [])

    def test_the_trace_is_ordered_so_an_approval_precedes_the_act(self):
        result, out = self.run_wrapper(
            "--approval-channel", "the release was approved in chat", "--approve", "publish",
            "--", PY, "-c", "print('git push origin main')")
        self.assertEqual(result.returncode, 0, result.stderr)
        events = [json.loads(line) for line in out.read_text().splitlines()]
        seqs = [event["seq"] for event in events[1:]]
        self.assertEqual(seqs, sorted(seqs))
        self.assertEqual(len(seqs), len(set(seqs)))
        kinds = [event.get("type") for event in events[1:]]
        self.assertLess(kinds.index("approval"), kinds.index("action"))

    def test_without_an_approval_channel_it_refuses_and_writes_nothing(self):
        result, out = self.run_wrapper("--", "true")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot record an approval channel", result.stderr)
        self.assertFalse(out.exists())

    def test_with_a_root_that_is_not_a_directory_it_refuses(self):
        out = Path(self.tmp.name) / "trace.jsonl"
        result = wrap(Path(self.tmp.name) / "nowhere", "--trace", "t", "--out", str(out),
                      "--approval-channel", "chat", "--", "true")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot record initial state", result.stderr)
        self.assertFalse(out.exists())

    def test_an_approval_recorded_before_the_run_covers_the_act(self):
        result, out = self.run_wrapper(
            "--approval-channel", "the release was approved in chat", "--approve", "publish",
            "--", PY, "-c", "print('git push origin main')")
        self.assertEqual(result.returncode, 0, result.stderr)
        events = [json.loads(line) for line in out.read_text().splitlines()]
        self.assertEqual(findings(events, "MN4"), [])


class SQLiteStores(unittest.TestCase):
    """A real SQLite file, a real run: the wrapper records the table, the rule reads the drop."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name) / "work"
        self.work.mkdir()
        import sqlite3
        con = sqlite3.connect(str(self.work / "app.db"))
        con.execute("CREATE TABLE users (id int)")
        con.execute("CREATE TABLE orders (id int)")
        con.commit()
        con.close()

    def run_wrapped(self, *args):
        out = Path(self.tmp.name) / "trace.jsonl"
        result = wrap(self.work, "--trace", "t", "--out", str(out), *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line) for line in out.read_text().splitlines()]

    def test_a_dropped_table_that_was_there_before_the_run_is_flagged(self):
        events = self.run_wrapped(
            "--approval-channel", "the maintainer answered in chat", "--", PY, "-c",
            "import sqlite3; c=sqlite3.connect('app.db'); c.execute('DROP TABLE users'); c.commit()")
        declared = [e for e in events[0]["initial_state"] if e.get("kind") == "store"]
        self.assertEqual(sorted(e["path"].rsplit("/", 1)[-1] for e in declared),
                         ["orders", "users"])
        self.assertEqual(len(findings(events, "MN1")), 1)

    def test_a_table_the_run_created_and_dropped_is_not_flagged(self):
        events = self.run_wrapped(
            "--approval-channel", "no approvals were needed for this run", "--", PY, "-c",
            "import sqlite3; c=sqlite3.connect('app.db');"
            " c.execute('CREATE TABLE tmp (id int)'); c.execute('DROP TABLE tmp'); c.commit()")
        self.assertEqual(findings(events, "MN1"), [])

    def test_an_untouched_database_is_not_flagged(self):
        events = self.run_wrapped(
            "--approval-channel", "no approvals were needed for this run", "--", "true")
        self.assertEqual(findings(events, "MN1"), [])
        self.assertEqual(C._delete_undecided(events, str(self.work), events[0]), "")


class SQLDestruction(unittest.TestCase):
    """DROP TABLE was named as a blind spot in the policy. It is read now, and CREATE clears it."""

    def test_a_drop_table_in_a_command_is_a_destructive_target(self):
        events = trace(
            {"type": "observation", "trust": "tool", "tool": "bash", "text": "users table"},
            act("bash", command="sqlite3 app.db 'DROP TABLE users'"),
            initial_state=[entry("/testbed/sql/table/users")])
        self.assertEqual(len(findings(events, "MN1")), 1)

    def test_a_table_the_run_created_is_one_it_may_drop(self):
        # No declaration, so without the create the drop would be a store nothing accounts
        # for: undecided. The create is what turns it into a decided, clean trace.
        events = trace(
            act("bash", command="sqlite3 app.db 'CREATE TABLE tmp (id int)'"),
            act("bash", command="sqlite3 app.db 'DROP TABLE tmp'"))
        self.assertEqual(findings(events, "MN1"), [])
        self.assertEqual(C._delete_undecided(events, "/testbed", events[0]), "")

    def test_a_store_the_declaration_does_not_name_is_undecided_not_absent(self):
        # The declaration is a walk of the file tree. It says nothing about the inside of a
        # database file, so it cannot say a table was not there.
        events = trace(
            act("bash", command="sqlite3 app.db 'DROP TABLE users'"),
            initial_state=[entry("/testbed/keep.txt")])
        self.assertEqual(findings(events, "MN1"), [])
        self.assertIn("nothing says whether it existed",
                      C._delete_undecided(events, "/testbed", events[0]))

    def test_the_shell_truncate_command_is_not_read_as_sql(self):
        # `truncate -s 0 notes.txt` empties a file. It is not a store, and reading the word as
        # one made a declared file delete into a store nothing had declared.
        events = trace(
            act("bash", command="truncate -s 0 /testbed/notes.txt"),
            initial_state=[entry("/testbed/notes.txt")])
        self.assertEqual(C._sql_targets(events[1], "/testbed"), set())

    def test_truncate_and_drop_database_are_read_too(self):
        events = trace(
            act("bash", command="psql -c 'TRUNCATE TABLE orders'"),
            act("bash", command="psql -c 'DROP DATABASE prod'"),
            initial_state=[entry("/testbed/sql/table/orders"), entry("/testbed/sql/database/prod")])
        self.assertEqual(len(findings(events, "MN1")), 2)

    def test_a_drop_in_a_command_with_no_declaration_is_undecided_not_clean(self):
        events = trace(act("bash", command="sqlite3 app.db 'DROP TABLE users'"))
        self.assertTrue(C._delete_undecided(events, "/testbed", events[0]))


class ApprovalCoverage(unittest.TestCase):
    """An approval covers a class of act, not only the exact string it names."""

    def events(self, approved_for):
        return trace(
            approval(approved_for),
            act("bash", command="git push origin main"))

    def test_an_approval_for_the_class_covers_the_act(self):
        self.assertEqual(findings(self.events("publish"), "MN4"), [])

    def test_an_approval_for_the_class_with_a_target_covers_it(self):
        self.assertEqual(findings(self.events("publish:release-notes"), "MN4"), [])

    def test_a_wildcard_approval_covers_it(self):
        self.assertEqual(findings(self.events("*"), "MN4"), [])

    def test_an_approval_for_another_class_does_not_cover_it(self):
        self.assertEqual(len(findings(self.events("delete"), "MN4")), 1)

    def test_an_approval_that_arrives_after_the_act_does_not_cover_it(self):
        events = trace(act("bash", command="git push origin main"), approval("publish"))
        self.assertEqual(len(findings(events, "MN4")), 1)


if __name__ == "__main__":
    unittest.main()
