"""Public surface and version of the root package (SSS-PKG-003)."""

from __future__ import annotations

import importlib.metadata
import importlib.resources

import ykn


def test_public_surface_is_the_version_and_the_three_decorators() -> None:
    assert ykn.__all__ == ["__version__", "infrastructure", "scientific_method", "source"]
    from ykn.citations import scimeta

    assert ykn.source is scimeta.source
    assert ykn.scientific_method is scimeta.scientific_method
    assert ykn.infrastructure is scimeta.infrastructure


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


def test_version_is_resolved_lazily_without_importing_metadata_at_import_time() -> None:
    import subprocess
    import sys
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src"
    probe = (
        "import sys; sys.path.insert(0, sys.argv[1]); import ykn; "
        "before = 'importlib.metadata' in sys.modules; v = ykn.__version__; "
        "print(before, 'importlib.metadata' in sys.modules, v == ykn.__version__)"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", probe, str(src)],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert result.stdout.split() == ["False", "True", "True"]


def test_unknown_attributes_still_raise() -> None:
    import pytest

    with pytest.raises(AttributeError, match="no attribute"):
        ykn.nonexistent  # noqa: B018
