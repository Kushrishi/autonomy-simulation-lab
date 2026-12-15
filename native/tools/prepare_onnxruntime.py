#!/usr/bin/env python3
"""Stage the pinned official NuGet CPU runtime for the existing CMake layout."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import xml.etree.ElementTree as ET
import zipfile

VERSION = "1.30.0"
PACKAGE_SHA256 = "30df119bd9164eaa187666d93147448fdd4a9a1a3caf83f1505daf7af2d1c5d2"
PACKAGE_URL = (
    "https://api.nuget.org/v3-flatcontainer/microsoft.ml.onnxruntime/1.30.0/"
    "microsoft.ml.onnxruntime.1.30.0.nupkg"
)
LIBRARIES = {
    "linux-x64": ("libonnxruntime.so", "libonnxruntime_providers_shared.so"),
    "linux-arm64": ("libonnxruntime.so", "libonnxruntime_providers_shared.so"),
    "osx-arm64": ("libonnxruntime.dylib",),
}


def prepare(package: Path, runtime: str, output: Path) -> None:
    with package.open("rb") as stream:
        checksum = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
        digest = checksum.hexdigest()
    if digest != PACKAGE_SHA256:
        raise ValueError("ONNX Runtime package SHA-256 mismatch")
    if output.exists() or output.is_symlink():
        raise FileExistsError("runtime output already exists")
    with zipfile.ZipFile(package) as archive:
        metadata = ET.fromstring(archive.read("Microsoft.ML.OnnxRuntime.nuspec"))
        ns = {"n": "http://schemas.microsoft.com/packaging/2013/05/nuspec.xsd"}
        if (metadata.findtext("n:metadata/n:id", namespaces=ns) != "Microsoft.ML.OnnxRuntime"
                or metadata.findtext("n:metadata/n:version", namespaces=ns) != VERSION):
            raise ValueError("unexpected ONNX Runtime package identity")
        headers = [name for name in archive.namelist()
                   if PurePosixPath(name).parent == PurePosixPath("build/native/include")]
        if "build/native/include/onnxruntime_cxx_api.h" not in headers:
            raise ValueError("package lacks the C++ API headers")
        members = {name: Path("include") / PurePosixPath(name).name for name in headers}
        members.update({f"runtimes/{runtime}/native/{name}": Path("lib") / name
                        for name in LIBRARIES[runtime]})
        members.update({name: Path(name) for name in ("LICENSE", "ThirdPartyNotices.txt",
                                                   "Microsoft.ML.OnnxRuntime.nuspec")})
        # Validate every required member before creating output. Do not extract
        # arbitrary package paths, other platforms, or managed-language clients.
        for name in members:
            archive.getinfo(name)
        output.mkdir(parents=True)
        (output / "include").mkdir()
        (output / "lib").mkdir()
        for source, target in members.items():
            with archive.open(source) as src, (output / target).open("xb") as dst:
                shutil.copyfileobj(src, dst)
    # NuGet ships unversioned filenames; each binary's loader identity uses .1.
    if runtime.startswith("linux-"):
        (output / "lib/libonnxruntime.so.1").symlink_to("libonnxruntime.so")
    else:
        (output / "lib/libonnxruntime.1.dylib").symlink_to("libonnxruntime.dylib")
    (output / "VERSION_NUMBER").write_text(VERSION + "\n", encoding="utf-8")
    (output / "PACKAGE_SOURCE.json").write_text(json.dumps({
        "url": PACKAGE_URL, "sha256": digest, "version": VERSION, "runtime": runtime,
    }, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("runtime", choices=LIBRARIES)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        prepare(args.package, args.runtime, args.output)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError) as error:
        parser.error(str(error))
    print(f"Prepared ONNX Runtime {VERSION} ({args.runtime}): {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
