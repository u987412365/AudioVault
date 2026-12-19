"""Windows-only integration check for the replacement helper (no app build needed)."""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import updater


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        exe = root / "AudioVault.exe"
        exe.write_bytes(b"previous")
        staged = root / "new" / exe.name
        staged.parent.mkdir()
        shutil.copyfile(Path(os.environ["SystemRoot"]) / "System32/whoami.exe", staged)
        expected = hashlib.sha256(staged.read_bytes()).hexdigest()
        subprocess.run(
            [sys.executable, __file__, str(exe), str(staged), expected], check=True
        )
        for _ in range(90):
            if not staged.parent.exists():
                break
            if (root / "error.txt").exists():
                print(
                    "::error::"
                    + (root / "error.txt").read_text(encoding="utf-8-sig")[:500]
                )
                raise SystemExit(1)
            time.sleep(0.5)
        if (
            staged.parent.exists()
            or hashlib.sha256(exe.read_bytes()).hexdigest() != expected
        ):
            print("::error::Replacement failed " + str(list(root.rglob("*"))))
            raise SystemExit(1)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        main()
    else:
        root = Path(sys.argv[1]).parent
        updater.INSTALL = updater.INSTALL.replace(
            "[void][Reflection.Assembly]::LoadWithPartialName('PresentationFramework')",
            "[IO.File]::WriteAllText(([IO.Path]::Combine([IO.Path]::GetDirectoryName($target), 'error.txt')), $reason); exit 1",
        )
        updater.launch_installer(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
