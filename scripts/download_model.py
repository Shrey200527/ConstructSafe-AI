"""Download and verify the configured Constructelligence checkpoint."""
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen

URL = "https://huggingface.co/constructelligence/construction-site-safety-hazards/resolve/main/buildvision-hazards-v0.3.pt"
SHA256 = "ab31a6b2ddcd21a081d6393a11e8062a058c218c333be11481fc0678a9c67e2e"
DESTINATION = Path(__file__).resolve().parents[1] / "weights" / "buildvision-hazards-v0.3.pt"


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    if DESTINATION.exists():
        if file_hash(DESTINATION) != SHA256:
            raise ValueError(f"Existing checkpoint has an unexpected SHA-256: {DESTINATION}")
        print(f"Verified: {DESTINATION}")
        return
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=DESTINATION.parent, delete=False) as output:
            temporary = Path(output.name)
            with urlopen(URL, timeout=60) as response:
                for chunk in iter(lambda: response.read(1024 * 1024), b""):
                    output.write(chunk)
        if file_hash(temporary) != SHA256:
            raise ValueError("Downloaded checkpoint has an unexpected SHA-256.")
        os.replace(temporary, DESTINATION)
        print(f"Downloaded and verified: {DESTINATION}")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
