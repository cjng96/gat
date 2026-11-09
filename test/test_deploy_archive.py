"""배포 패키지 형식 선택과 tar+zstd 왕복(내용·실행 권한·심볼릭 링크 내용 포함)."""
import os
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace

from gat.gat import deployArchiveKind, writeTarZstd


class DeployArchiveTests(unittest.TestCase):
    def test_zstd_only_when_local_and_target_support_it(self):
        ok = SimpleNamespace(runOutput=lambda cmd: "gat-zstd-ok\n")
        missing = SimpleNamespace(runOutput=lambda cmd: "gat-zstd-missing\n")
        def broken(cmd):
            raise RuntimeError("ssh failed")
        self.assertEqual(deployArchiveKind(ok, which=lambda name: "/usr/bin/zstd"), "zstd")
        self.assertEqual(deployArchiveKind(missing, which=lambda name: "/usr/bin/zstd"), "zip")
        self.assertEqual(deployArchiveKind(ok, which=lambda name: None), "zip")
        self.assertEqual(deployArchiveKind(SimpleNamespace(runOutput=broken), which=lambda name: "/usr/bin/zstd"), "zip")
        old = os.environ.get("GAT_DEPLOY_ARCHIVE")
        os.environ["GAT_DEPLOY_ARCHIVE"] = "zip"
        try:
            self.assertEqual(deployArchiveKind(ok, which=lambda name: "/usr/bin/zstd"), "zip")
        finally:
            if old is None:
                os.environ.pop("GAT_DEPLOY_ARCHIVE")
            else:
                os.environ["GAT_DEPLOY_ARCHIVE"] = old

    @unittest.skipUnless(shutil.which("zstd"), "zstd required")
    def test_round_trip_keeps_content_mode_and_follows_links(self):
        with tempfile.TemporaryDirectory() as folder:
            src = os.path.join(folder, "src")
            os.makedirs(os.path.join(src, "sub"))
            with open(os.path.join(src, "server"), "wb") as f:
                f.write(b"\0" * 100000 + b"binary")
            os.chmod(os.path.join(src, "server"), 0o755)
            with open(os.path.join(src, "sub", "data.json"), "w") as f:
                f.write('{"a": 1}')
            os.symlink(os.path.join(src, "sub", "data.json"), os.path.join(src, "linked.json"))
            entries = [(os.path.join(src, "server"), "./server"), (os.path.join(src, "sub"), "sub"),
                       (os.path.join(src, "sub", "data.json"), "sub/data.json"), (os.path.join(src, "linked.json"), "linked.json")]
            pkg = os.path.join(folder, "pkg.tar.zst")
            writeTarZstd(entries, pkg)
            out = os.path.join(folder, "out")
            os.makedirs(out)
            subprocess.run(f"zstd -dc {pkg} | tar -x --no-same-owner -f -", shell=True, cwd=out, check=True)
            with open(os.path.join(out, "server"), "rb") as f:
                self.assertTrue(f.read().endswith(b"binary"))
            self.assertTrue(os.access(os.path.join(out, "server"), os.X_OK))
            self.assertFalse(os.path.islink(os.path.join(out, "linked.json")))
            with open(os.path.join(out, "linked.json")) as f:
                self.assertEqual(f.read(), '{"a": 1}')
            self.assertLess(os.path.getsize(pkg), 10000)


if __name__ == "__main__":
    unittest.main()
