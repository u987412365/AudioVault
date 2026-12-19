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

VERSION = "1.1.5"
REPO = "u987412365/AudioVault"
URL = "https://github.com/" + REPO
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "AudioVault.exe"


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
            "User-Agent": f"AudioVault/{VERSION}",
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
    folder = Path(tempfile.mkdtemp(prefix=".audiovault-", dir=target.parent))
    staged = folder / ASSET
    try:
        digest = hashlib.sha256()
        received = 0
        deadline = time.monotonic() + 600
        request = urllib.request.Request(
            release.url, headers={"User-Agent": f"AudioVault/{VERSION}"}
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
$target = $env:AUDIOVAULT_TARGET
$staged = $env:AUDIOVAULT_STAGED
$backup = $staged + '.previous'
$env:PYINSTALLER_RESET_ENVIRONMENT = '1'
$installed = $false
try {
    try { $old = [Diagnostics.Process]::GetProcessById([int]$env:AUDIOVAULT_PID) }
    catch [ArgumentException] { $old = $null }
    if ($old -and !$old.WaitForExit(60000)) { throw 'AudioVault is still running.' }
    if ($env:AUDIOVAULT_BOOT_PID) {
        try { $boot = [Diagnostics.Process]::GetProcessById([int]$env:AUDIOVAULT_BOOT_PID) }
        catch [ArgumentException] { $boot = $null }
        if ($boot -and $boot.Path -eq $target -and !$boot.WaitForExit(60000)) {
            throw 'The previous launcher is still running.'
        }
    }
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    [Windows.Forms.Application]::EnableVisualStyles()
    $notice = [Windows.Forms.Form]::new()
    $notice.Text = 'AudioVault Restart'
    $notice.FormBorderStyle = 'None'
    $notice.ControlBox = $false
    $notice.StartPosition = 'CenterScreen'
    $notice.TopMost = $true
    $notice.BackColor = [Drawing.ColorTranslator]::FromHtml('#0e151a')
    $notice.ForeColor = [Drawing.ColorTranslator]::FromHtml('#40f2cb')
    $notice.Font = [Drawing.Font]::new('Malgun Gothic', 12)
    $message = [Windows.Forms.Label]::new()
    $message.Text = 'AudioVault를 다시 실행하는 중입니다…'
    $message.Font = $notice.Font
    $message.TextAlign = 'MiddleCenter'
    $message.Dock = 'Fill'
    $notice.ClientSize = [Drawing.Size]::new(($message.PreferredWidth + 72), ($message.PreferredHeight + 60))
    $notice.Controls.Add($message)
    $bar = [Windows.Forms.ProgressBar]::new()
    $bar.Style = 'Marquee'
    $bar.Dock = 'Bottom'
    $bar.Height = 5
    $notice.Controls.Add($bar)
    $notice.add_FormClosing({ param($sender, $eventArgs)
        if ($eventArgs.CloseReason -eq 'UserClosing') { $eventArgs.Cancel = $true }
    })
    $notice.Show()
    $notice.Refresh()
    $sha = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($staged)
    try { $hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
    finally { $stream.Dispose(); $sha.Dispose() }
    if ($hash -ne $env:AUDIOVAULT_SHA256) { throw 'File verification failed.' }
    for ($i=0; $i -lt 60; $i++) {
        try {
            [IO.File]::Replace($staged, $target, $backup)
            $installed = $true
            break
        } catch {
            if ($i -eq 59) { throw }
            [Windows.Forms.Application]::DoEvents()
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
            if ($hash -ne $env:AUDIOVAULT_SHA256) { throw 'Installed file verification failed.' }
            $app = [Diagnostics.Process]::Start($start)
            break
        } catch {
            if ($i -eq 29) { throw }
            [Windows.Forms.Application]::DoEvents()
            [Threading.Thread]::Sleep(500)
        } finally {
            if ($stream) { $stream.Dispose() }
            $sha.Dispose()
        }
    }
    # The onefile child owns the actual Qt window, not the launcher.
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $name = [IO.Path]::GetFileNameWithoutExtension($target)
    while (!$app.WaitForExit(100) -and $timer.Elapsed.TotalSeconds -lt 90) {
        [Windows.Forms.Application]::DoEvents()
        $main = Get-Process -Name $name -ErrorAction SilentlyContinue | Where-Object {
            $_.MainWindowTitle -like 'AudioVault v*' -and $_.Path -eq $target
        }
        if ($main) { break }
    }
    $notice.Dispose()
    $remaining = [Math]::Max(0, (15000 - [int]$timer.ElapsedMilliseconds))
    if ($app.WaitForExit($remaining) -and $app.ExitCode -ne 0) {
        throw 'The new version exited with an error.'
    }
    $installed = $false
    try {
        [IO.File]::Delete($backup)
        [IO.Directory]::Delete([IO.Path]::GetDirectoryName($staged))
    } catch { }
} catch {
    $reason = $_.Exception.Message
    if ($notice) { $notice.Dispose() }
    if ($installed -and [IO.File]::Exists($backup)) {
        [IO.File]::Replace($backup, $target, $staged)
    }
    [void][Reflection.Assembly]::LoadWithPartialName('PresentationFramework')
    [System.Windows.MessageBox]::Show($reason, 'AudioVault update failed') | Out-Null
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
        AUDIOVAULT_TARGET=str(target),
        AUDIOVAULT_STAGED=str(staged),
        AUDIOVAULT_SHA256=digest.removeprefix("sha256:"),
        AUDIOVAULT_PID=str(os.getpid()),
        AUDIOVAULT_BOOT_PID=str(os.getppid()) if getattr(sys, "frozen", False) else "",
    )
    # A restarted onefile app must not inherit the old extraction directory.
    for key in list(env):
        if key.startswith("_PYI_"):
            del env[key]
    return subprocess.Popen(
        [str(powershell), "-NoProfile", "-STA", "-NonInteractive", "-Command", INSTALL],
        env=env,
        cwd=powershell.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
