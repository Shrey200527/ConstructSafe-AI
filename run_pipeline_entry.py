"""Load the staged AI package and invoke its command-line entry point."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

# This local environment provides the Windows OpenCV wheel used by this setup.
PPE_SITE_PACKAGES = Path.home() / "OneDrive/Desktop/Projects/PPE/.venv/Lib/site-packages"
if PPE_SITE_PACKAGES.is_dir():
    sys.path.append(str(PPE_SITE_PACKAGES))

from ai.src.pipeline import main


if __name__ == "__main__":
    main()
