"""Check verified native package staging and load the host platform's real runtime."""
import argparse
import ctypes
import importlib.util
from pathlib import Path
import platform
import tempfile
import zipfile

TOOL = Path(__file__).resolve().parents[1] / "tools/prepare_onnxruntime.py"
spec = importlib.util.spec_from_file_location("prepare_onnxruntime", TOOL)
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("runtime", choices=prepare.LIBRARIES)
    args = parser.parse_args()
    expected_host = {
        "linux-x64": ("Linux", "x86_64"),
        "linux-arm64": ("Linux", "aarch64"),
        "osx-arm64": ("Darwin", "arm64"),
    }
    assert (platform.system(), platform.machine()) == expected_host[args.runtime]
    with tempfile.TemporaryDirectory(prefix="asl-runtime-package-") as temporary:
        root = Path(temporary)
        invalid = root / "unverified.nupkg"
        invalid.write_bytes(b"unverified package")
        try:
            prepare.prepare(invalid, args.runtime, root / "invalid")
        except ValueError as error:
            assert "SHA-256" in str(error)
        else:
            raise AssertionError("unverified package accepted")
        assert not (root / "invalid").exists()
        output = root / "runtime"
        prepare.prepare(args.package, args.runtime, output)
        with zipfile.ZipFile(args.package) as archive:
            for name in prepare.LIBRARIES[args.runtime]:
                assert (output / "lib" / name).read_bytes() == archive.read(
                    f"runtimes/{args.runtime}/native/{name}")
            for name in ("LICENSE", "ThirdPartyNotices.txt"):
                assert (output / name).read_bytes() == archive.read(name)
        assert (output / "include/onnxruntime_cxx_api.h").is_file()
        assert (output / "VERSION_NUMBER").read_text().strip() == "1.30.0"
        alias = "libonnxruntime.so.1" if args.runtime.startswith("linux-") else "libonnxruntime.1.dylib"
        assert (output / "lib" / alias).is_symlink()
        library = ctypes.CDLL(str(output / "lib" / alias))
        version_function = ctypes.CFUNCTYPE(ctypes.c_char_p)

        class ApiBase(ctypes.Structure):
            _fields_ = [("GetApi", ctypes.c_void_p), ("GetVersionString", version_function)]

        library.OrtGetApiBase.restype = ctypes.POINTER(ApiBase)
        assert library.OrtGetApiBase().contents.GetVersionString() == b"1.30.0"
        marker = output / "keep.txt"
        marker.write_text("keep existing runtime")
        try:
            prepare.prepare(args.package, args.runtime, output)
        except FileExistsError:
            pass
        else:
            raise AssertionError("existing runtime overwritten")
        assert marker.read_text() == "keep existing runtime"
    print(f"Verified package bytes, rejection, loader identity and ONNX Runtime 1.30.0 ({args.runtime})")


if __name__ == "__main__":
    main()
