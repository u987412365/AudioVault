"""Build one Windows distribution and verify the executable icon resources."""

import argparse
import struct
import sysconfig
from pathlib import Path


def build(mode):
    import pefile
    import PyInstaller.__main__

    icon = Path("assets/SoundVault.ico")
    options = [
        "--noconfirm",
        "--windowed",
        "--" + mode,
        "--name",
        "SoundVault",
        "--icon",
        str(icon),
        "--add-data",
        "assets:assets",
        "--collect-all",
        "_sounddevice_data",
        "--collect-all",
        "_soundfile_data",
        "--collect-all",
        "av",
    ]
    libs = Path(sysconfig.get_path("platlib")) / "av.libs"
    if libs.is_dir():
        options.extend(["--add-binary", f"{libs}:av.libs"])
    PyInstaller.__main__.run([*options, "soundvault.py"])
    exe = Path("dist") / ("SoundVault" if mode == "onedir" else "") / "SoundVault.exe"
    # Compare the actual RT_ICON images with the ICO directory entries.
    data = icon.read_bytes()
    count = struct.unpack_from("<H", data, 4)[0]
    with pefile.PE(str(exe), fast_load=True) as pe:
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
        )
        icons = next(e for e in pe.DIRECTORY_ENTRY_RESOURCE.entries if e.id == 3)
        images = set()
        for entry in icons.directory.entries:
            resource = entry.directory.entries[0].data.struct
            images.add(pe.get_data(resource.OffsetToData, resource.Size))
        for i in range(count):
            length, offset = struct.unpack_from("<II", data, 6 + 16 * i + 8)
            if data[offset : offset + length] not in images:
                raise RuntimeError(f"Missing icon image {i} in {exe}")
    print(f"Verified {count} icon images in {exe}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["onedir", "onefile"])
    build(parser.parse_args().mode)
