"""Run the installed scanner with python -I -m archiveproof."""

from .scripts.archiveproof import main

if __name__ == "__main__":
    raise SystemExit(main())
