"""Standalone first-install and SDK release verifier. Requires Python 3.10+ and OpenSSL."""
import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory

TRUST = Path("/etc/melitra/release-keys")
VERSION_PATTERN = r"(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}"


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(VERSION_PATTERN, value):
        raise ValueError("Invalid release version.")
    return tuple(int(part) for part in value.split("."))


def verify_manifest(raw, trust=TRUST):
    if len(raw) > 4096:
        raise ValueError("Oversize release manifest.")
    manifest = json.loads(raw)
    if not isinstance(manifest, dict) or set(manifest) != {"version", "sha256", "signer", "signature"}:
        raise ValueError("Expected a signed CLI release.")
    version, digest, signer = (manifest[key] for key in ("version", "sha256", "signer"))
    if not all(isinstance(value, str) for value in manifest.values()):
        raise ValueError("Invalid release manifest.")
    if not re.fullmatch("[0-9a-f]{64}", digest) or not re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", signer):
        raise ValueError("Invalid digest or release signer.")
    if version_tuple(version) < version_tuple((trust / "minimum-version").read_text().strip()):
        raise ValueError("Release is below the trusted minimum version.")
    signature = base64.b64decode(manifest["signature"], validate=True)
    payload = f"melitra-cli-release-v1\n{signer}\n{version}\n{digest}\n".encode("ascii")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "signature"
        path.write_bytes(signature)
        result = subprocess.run(
            ["/usr/bin/openssl", "dgst", "-sha256", "-verify", str(trust / (signer + ".pem")),
             "-signature", str(path)], input=payload, capture_output=True, timeout=4,
        )
    if result.returncode:
        raise ValueError("CLI release signature verification failed.")
    return version, digest


def verify_wheel(manifest_path, wheel, trust):
    with manifest_path.open("rb") as stream:
        version, digest = verify_manifest(stream.read(4097), trust)
    if wheel.name != f"melitra-{version}-py3-none-any.whl":
        raise ValueError("Wheel filename differs from the signed release.")
    checksum = hashlib.sha256()
    with wheel.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            checksum.update(chunk)
    if checksum.hexdigest() != digest:
        raise ValueError("Wheel differs from the signed digest.")
    return wheel.resolve().as_uri() + "#sha256=" + digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    try:
        pinned_wheel = verify_wheel(args.manifest, args.wheel, TRUST)
        if args.install:
            try:
                current = metadata.version("melitra")
            except metadata.PackageNotFoundError:
                current = None
            release = args.wheel.name[len("melitra-"):-len("-py3-none-any.whl")]
            if current and version_tuple(current) > version_tuple(release):
                raise ValueError("Refusing a downgrade.")
            subprocess.run([sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check",
                            "install", pinned_wheel], check=True)
        else:
            print("CLI release verified.")
    except (OSError, ValueError, subprocess.SubprocessError):
        parser.exit(1, "Release verification or installation failed. Check your trusted release policy and files.\n")


if __name__ == "__main__":
    main()
