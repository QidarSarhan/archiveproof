"""Give Windows-built source distributions portable Unix permissions."""

import os
import tarfile
from pathlib import Path

from setuptools.command.sdist import sdist


def _portable_mode(member):
    # Windows stat synthesizes 0777/0666. This project has no executable sources.
    member.mode = 0o755 if member.isdir() else 0o644
    return member


class SourceDistribution(sdist):
    def make_archive(self, base_name, format, root_dir=None, base_dir=None, **kwargs):
        if os.name != "nt" or format != "gztar" or not base_dir:
            return super().make_archive(base_name, format, root_dir, base_dir, **kwargs)

        output = Path(f"{base_name}.tar.gz")
        if not self.dry_run:
            output.parent.mkdir(parents=True, exist_ok=True)
            with tarfile.open(output, "w:gz", format=tarfile.PAX_FORMAT) as archive:
                archive.add(Path(root_dir or ".") / base_dir, arcname=base_dir,
                            filter=_portable_mode)
        return str(output)
