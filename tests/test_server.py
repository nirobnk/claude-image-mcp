#!/usr/bin/env python3
"""End-to-end tests for claude-image-mcp using a fake Codex CLI (no quota used).

Run: python3 tests/test_server.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "server", "server.py")

FAKE_CODEX = """#!/usr/bin/env python3
import re, sys, time
msg = sys.argv[-1]
open(sys.argv[0] + ".last", "w").write(" ".join(sys.argv[1:-1]) + "\\n---\\n" + msg)
time.sleep(1)
open(re.search(r"exact path: (\\S+)", msg).group(1), "wb").write(b"\\x89PNG fake")
"""


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.out = os.path.join(self.tmp, "out")
        self.codex = os.path.join(self.tmp, "codex")
        with open(self.codex, "w") as f:
            f.write(FAKE_CODEX)
        os.chmod(self.codex, 0o755)
        env = dict(os.environ, CODEX_BIN=self.codex, IMAGE_OUTPUT_DIR=self.out, OPEN_IMAGES="0")
        self.env = env
        self.proc = subprocess.Popen([sys.executable, "-I", SERVER], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, env=env)
        self.n = 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18"})

    def tearDown(self):
        self.proc.kill()
        self.proc.wait()
        self.proc.stdin.close()
        self.proc.stdout.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def rpc(self, method, params=None):
        self.n += 1
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method,
                                          "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())

    def call(self, name, args):
        res = self.rpc("tools/call", {"name": name, "arguments": args})["result"]
        return res["content"][0]["text"], res["isError"]

    def last_instruction(self):
        with open(self.codex + ".last") as f:
            return f.read()

    def test_tools_listed(self):
        tools = [t["name"] for t in self.rpc("tools/list")["result"]["tools"]]
        self.assertEqual(tools, ["generate_image", "check_image", "list_images",
                                 "list_presets", "save_preset"])

    def test_generate_with_text_and_variants(self):
        text, err = self.call("generate_image", {"brief": "a lighthouse at sunset",
                                                 "text": "HELLO", "count": 2,
                                                 "aspect_ratio": "16:9"})
        self.assertFalse(err, text)
        paths = [l for l in text.splitlines() if l.endswith(".png")]
        self.assertEqual(len(paths), 2)
        for p in paths:
            self.assertTrue(os.path.exists(p))
        inst = self.last_instruction()
        self.assertIn('Text: "HELLO"', inst)
        self.assertIn("ASPECT RATIO: 16:9", inst)

    def test_preset_with_reference(self):
        sheet = os.path.join(self.tmp, "sheet.png")
        with open(sheet, "wb") as f:
            f.write(b"img")
        text, err = self.call("save_preset", {"name": "Hero", "character": "a red robot",
                                              "aspect_ratio": "1:1", "reference_images": [sheet]})
        self.assertFalse(err, text)
        text, err = self.call("generate_image", {"brief": "robot waving", "preset": "hero"})
        self.assertFalse(err, text)
        inst = self.last_instruction()
        self.assertIn("CHARACTER (must match exactly): a red robot", inst)
        self.assertIn("ASPECT RATIO: 1:1", inst)
        self.assertIn("-i " + os.path.join(self.out, "references", "hero-1.png"), inst)

    def test_errors(self):
        text, err = self.call("generate_image", {"brief": "x", "preset": "nope"})
        self.assertTrue(err)
        self.assertIn("Unknown preset", text)
        text, err = self.call("generate_image", {"brief": "x", "reference_images": ["/no/such.png"]})
        self.assertTrue(err)
        self.assertIn("not found", text)

    def test_cli(self):
        out = subprocess.run([sys.executable, "-I", SERVER, "a cat on a porch", "-r", "1:1"],
                             capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Done", out.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
