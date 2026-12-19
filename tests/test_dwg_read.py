#!/usr/bin/env python3
"""Regression tests for dwg-read (stdlib unittest only).

Run:  python3 -m unittest discover -s tests -v
Optional: set DWG_READ_TEST_DWG=/path/to/file.dwg to also test a real drawing.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "scripts", "dwg_read.py")
MCP = os.path.join(ROOT, "scripts", "dwg_mcp.py")

spec = importlib.util.spec_from_file_location("dwg_read", CLI)
dwg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dwg)


class TestHelpers(unittest.TestCase):
    def test_safe_url_redacts_token(self):
        self.assertNotIn("secret", dwg._safe_url("http://h/c?token=secret&x=1"))
        self.assertIn("x=1", dwg._safe_url("http://h/c?token=secret&x=1"))

    def test_sanitize_cmdline_masks_tokens(self):
        out = dwg._sanitize_cmdline(["dwg_read.py", "a.dwg", "--oda-token", "TOK", "--oda-token=TOK2"])
        self.assertNotIn("TOK", " ".join(out))
        self.assertIn("<redacted>", " ".join(out))


class TestFilters(unittest.TestCase):
    DATA = {
        "ok": True, "source": "local", "file": {"name": "x.dwg"},
        "texts": [
            {"type": "TEXT", "text": "A", "layer": "L1"},
            {"type": "MTEXT", "text": "B", "layer": "L2"},
        ],
        "inserts": [{"name": "BLK", "layer": "L1"}],
    }

    def test_no_filter_passthrough(self):
        self.assertIs(dwg.apply_filters(self.DATA), self.DATA)

    def test_type_filter(self):
        r = dwg.apply_filters(self.DATA, types=["TEXT"])
        self.assertEqual(r["count"], 1)
        self.assertEqual(r["items"][0]["text"], "A")

    def test_layer_filter(self):
        r = dwg.apply_filters(self.DATA, layer="L1")
        self.assertEqual(r["count"], 2)

    def test_limit(self):
        r = dwg.apply_filters(self.DATA, limit=1)
        self.assertEqual(r["count"], 1)


class TestMarkdown(unittest.TestCase):
    def test_to_markdown_contains_sections(self):
        d = {
            "ok": True, "source": "local", "file": {"name": "t.dwg", "size": 10, "sha256": "0" * 64},
            "version": "AC1032", "year": 2018, "header": {}, "layers": ["0", "WALL"],
            "entity_count": {"total": 2, "by_type": {"LINE": 2}}, "texts_total": 1,
            "block_count": 1, "layouts": ["Layout1"], "handles": {"count": 5, "crc_bad": 0},
            "blocks": [{"name": "B1", "insert_count": 1}],
            "texts": [{"type": "TEXT", "text": "hello", "layer": "0", "space": "Model",
                       "insert": [1.0, 2.0], "height": 1.0}],
            "warnings": ["w1"],
        }
        md = dwg.to_markdown(d)
        for s in ("# DWG 摘要", "## 图层", "## 实体计数", "hello", "## warnings"):
            self.assertIn(s, md)

    def test_to_markdown_query_shape(self):
        d = dwg.apply_filters({"ok": True, "source": "local", "file": {"name": "q.dwg"},
                               "texts": [{"type": "TEXT", "text": "A", "layer": "L1"}], "inserts": []},
                              types=["TEXT"])
        md = dwg.to_markdown(d)
        self.assertIn("DWG 查询", md)
        self.assertIn("命中 1 条", md)
        self.assertIn("A", md)


class TestODAHelpers(unittest.TestCase):
    ODA = {
        "ok": True, "meta": {"acadver": "AC1032"},
        "layers": [{"name": "0"}, {"name": "WALL"}],
        "entity_count": {"total": 2, "by_type": {"LINE": 2}},
        "texts": [{"text": "hello"}], "inserts": [],
        "blocks": [{"name": "B1"}], "layouts": [{"name": "Layout1"}],
    }

    def test_normalize_oda(self):
        n = dwg.normalize_oda(self.ODA)
        self.assertEqual(n["layers"], ["0", "WALL"])
        self.assertEqual(n["version"], "AC1032")
        self.assertEqual(n["blocks"][0]["insert_count"], 0)
        self.assertIn("oda", n["source"])

    def test_compare_local_oda(self):
        local = {"layers": ["0", "WALL"], "entity_count": {"total": 2, "by_type": {"LINE": 2}},
                 "texts": [{"text": "hello"}], "texts_total": 1, "blocks": [{"name": "B1"}],
                 "layouts": ["Layout1"]}
        cmp = dwg.compare_local_oda(local, dwg.normalize_oda(self.ODA))
        self.assertTrue(cmp["layers"]["equal"])
        self.assertTrue(cmp["entity_by_type"]["equal"])
        self.assertTrue(cmp["texts"]["text_multiset_equal"])
        self.assertTrue(cmp["blocks"]["equal"])


class TestCLI(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, CLI, *args], capture_output=True, text=True, timeout=120)

    def test_missing_file(self):
        p = self._run("/nonexistent/x.dwg", "--no-log")
        self.assertEqual(p.returncode, 2)
        self.assertFalse(json.loads(p.stdout)["ok"])

    def test_oda_without_url(self):
        with tempfile.NamedTemporaryFile(suffix=".dwg", delete=False) as f:
            f.write(b"\0" * 32)
            tmp = f.name
        try:
            env = dict(os.environ)
            env.pop("DWG_SVC_URL", None)
            p = subprocess.run([sys.executable, CLI, tmp, "--oda", "--no-log"],
                               capture_output=True, text=True, timeout=120, env=env)
            data = json.loads(p.stdout)
            self.assertFalse(data["ok"])
            self.assertIn("requires a service URL", data["error"])
        finally:
            os.unlink(tmp)

    def test_help(self):
        p = self._run("--help")
        self.assertEqual(p.returncode, 0)
        self.assertIn("--oda", p.stdout)


@unittest.skipUnless(os.environ.get("DWG_READ_TEST_DWG"), "DWG_READ_TEST_DWG not set")
class TestRealDrawing(unittest.TestCase):
    def test_local_parse_real_file(self):
        p = subprocess.run([sys.executable, CLI, os.environ["DWG_READ_TEST_DWG"], "--no-log"],
                           capture_output=True, text=True, timeout=300)
        data = json.loads(p.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["source"], "local")


class TestMCP(unittest.TestCase):
    def test_initialize_and_tools_list(self):
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ]
        inp = "\n".join(json.dumps(m) for m in msgs) + "\n"
        p = subprocess.run([sys.executable, MCP], input=inp, capture_output=True, text=True, timeout=60)
        lines = [json.loads(l) for l in p.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 2)  # notification gets no reply
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "dwg-read")
        self.assertEqual(lines[1]["result"]["tools"][0]["name"], "read_dwg")

    def test_tool_call_missing_path(self):
        msg = {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
               "params": {"name": "read_dwg", "arguments": {"path": "/no/such.dwg"}}}
        p = subprocess.run([sys.executable, MCP], input=json.dumps(msg) + "\n",
                           capture_output=True, text=True, timeout=120)
        r = json.loads(p.stdout.strip().splitlines()[0])
        self.assertTrue(r["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
