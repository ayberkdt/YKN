"""Public surface and version of the root package (SSS-PKG-003)."""

from __future__ import annotations

import importlib.metadata
import importlib.resources

import ykn


def test_public_surface_is_only_the_version() -> None:
    assert ykn.__all__ == ["__version__"]


def test_version_comes_from_distribution_metadata_or_is_marked_unknown() -> None:
    try:
        installed = importlib.metadata.version("ykn")
    except importlib.metadata.PackageNotFoundError:
        # Imported from the source tree without installation (pytest pythonpath).
        assert ykn.__version__ == ykn.UNKNOWN_VERSION == "0+unknown"
    else:
        assert ykn.__version__ == installed


def test_py_typed_marker_is_package_data() -> None:
    assert importlib.resources.files("ykn").joinpath("py.typed").is_file()
