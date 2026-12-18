"""Fetch stable releases from GitHub and stage a verified Windows executable."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

VERSION = "1.1.0"
REPO = "u987412365/SoundVault"
URL = "https://github.com/" + REPO
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "SoundVault.exe"


@dataclass(frozen=True)
class Release:
    tag: str
    size: int
    digest: str
    notes: str

    @property
    def url(self):
        return f"{URL}/releases/download/{self.tag}/{ASSET}"


def newer(tag):
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag)
    if not match:
        raise ValueError("버전 정보를 읽지 못했습니다.")
    return tuple(map(int, match.groups())) > tuple(map(int, VERSION.split(".")))


def parse_release(data):
    tag = data["tag_name"]
    if data.get("draft") or data.get("prerelease") or not newer(tag):
        return None
    for asset in data["assets"]:
        if asset["name"] != ASSET or asset["state"] != "uploaded":
            continue
        release = Release(
            tag,
            asset["size"],
            asset.get("digest") or "",
            (data.get("body") or "")[:1000],
        )
        if (
            asset["browser_download_url"] != release.url
            or not re.fullmatch("sha256:[0-9a-f]{64}", release.digest)
            or not 0 < release.size <= 512 * 1024**2
        ):
            raise ValueError(
                "릴리스 파일의 주소, 크기 또는 SHA-256 정보를 확인할 수 없습니다."
            )
        return release
    raise ValueError(
        "새 버전의 실행 파일이 아직 준비되지 않았습니다. 잠시 후 다시 확인하세요."
    )


def latest():
    request = urllib.request.Request(
        API,
        headers={
            "User-Agent": f"SoundVault/{VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            data = json.loads(response.read(2 * 1024**2))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError(
                "공개 릴리스를 찾을 수 없습니다. 최신 릴리스 페이지를 확인하세요."
            ) from exc
        raise
    return parse_release(data)


def download(release, target, cancelled, progress):
    # Keep staging on the target volume for Windows File.Replace.
    folder = Path(tempfile.mkdtemp(prefix=".soundvault-", dir=target.parent))
    staged = folder / ASSET
    try:
        digest = hashlib.sha256()
        received = 0
        deadline = time.monotonic() + 600
        request = urllib.request.Request(
            release.url, headers={"User-Agent": f"SoundVault/{VERSION}"}
        )
        with (
            urllib.request.urlopen(request, timeout=15) as response,
            staged.open("xb") as output,
        ):
            if not response.geturl().startswith("https://"):
                raise ValueError("안전한 다운로드 연결이 필요합니다.")
            while chunk := response.read(512 * 1024):
                if cancelled.is_set() or time.monotonic() > deadline:
                    raise InterruptedError("다운로드가 중단되었습니다.")
                received += len(chunk)
                if received > release.size:
                    raise ValueError("다운로드 크기가 일치하지 않습니다.")
                output.write(chunk)
                digest.update(chunk)
                progress(received * 100 // release.size)
        if received != release.size or "sha256:" + digest.hexdigest() != release.digest:
            raise ValueError("실행 파일 검증에 실패했습니다. 기존 버전을 유지합니다.")
        return staged
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


# All variable data is passed through the environment, never interpolated as code.
# The PyInstaller onefile parent can hold the executable briefly after Python exits.
INSTALL = r"""
$ErrorActionPreference = 'Stop'
$target = $env:SV_TARGET
$staged = $env:SV_STAGED
$backup = $staged + '.previous'
$env:PYINSTALLER_RESET_ENVIRONMENT = '1'
$installed = $false
try {
    try { $old = [Diagnostics.Process]::GetProcessById([int]$env:SV_PID) }
    catch [ArgumentException] { $old = $null }
    if ($old -and !$old.WaitForExit(60000)) { throw 'SoundVault is still running.' }
    if ($env:SV_BOOT_PID) {
        try { $boot = [Diagnostics.Process]::GetProcessById([int]$env:SV_BOOT_PID) }
        catch [ArgumentException] { $boot = $null }
        if ($boot -and $boot.Path -eq $target -and !$boot.WaitForExit(60000)) {
            throw 'The previous launcher is still running.'
        }
    }
    $sha = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($staged)
    try { $hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
    finally { $stream.Dispose(); $sha.Dispose() }
    if ($hash -ne $env:SV_SHA256) { throw 'File verification failed.' }
    for ($i=0; $i -lt 60; $i++) {
        try {
            [IO.File]::Replace($staged, $target, $backup)
            $installed = $true
            break
        } catch {
            if ($i -eq 59) { throw }
            [Threading.Thread]::Sleep(500)
        }
    }
    $start = [Diagnostics.ProcessStartInfo]::new($target)
    $start.UseShellExecute = $false
    $start.WorkingDirectory = [IO.Path]::GetDirectoryName($target)
    # Reopen the installed file and hold a read lock through process creation.
    # Sync providers and virus scanners may delay access after File.Replace.
    for ($i=0; $i -lt 30; $i++) {
        $stream = $null
        $sha = [Security.Cryptography.SHA256]::Create()
        try {
            $stream = [IO.File]::OpenRead($target)
            $hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '')
            if ($hash -ne $env:SV_SHA256) { throw 'Installed file verification failed.' }
            $app = [Diagnostics.Process]::Start($start)
            break
        } catch {
            if ($i -eq 29) { throw }
            [Threading.Thread]::Sleep(500)
        } finally {
            if ($stream) { $stream.Dispose() }
            $sha.Dispose()
        }
    }
    if ($app.WaitForExit(15000) -and $app.ExitCode -ne 0) {
        throw 'The new version exited with an error.'
    }
    $installed = $false
    try {
        [IO.File]::Delete($backup)
        [IO.Directory]::Delete([IO.Path]::GetDirectoryName($staged))
    } catch { }
} catch {
    $reason = $_.Exception.Message
    if ($installed -and [IO.File]::Exists($backup)) {
        [IO.File]::Replace($backup, $target, $staged)
    }
    [void][Reflection.Assembly]::LoadWithPartialName('PresentationFramework')
    [System.Windows.MessageBox]::Show($reason, 'SoundVault update failed') | Out-Null
    exit 1
}
"""


def launch_installer(target, staged, digest):
    powershell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    env = dict(
        os.environ,
        SV_TARGET=str(target),
        SV_STAGED=str(staged),
        SV_SHA256=digest.removeprefix("sha256:"),
        SV_PID=str(os.getpid()),
        SV_BOOT_PID=str(os.getppid()) if getattr(sys, "frozen", False) else "",
    )
    # A restarted onefile app must not inherit the old extraction directory.
    for key in list(env):
        if key.startswith("_PYI_"):
            del env[key]
    return subprocess.Popen(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", INSTALL],
        env=env,
        cwd=powershell.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
