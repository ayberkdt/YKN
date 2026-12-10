# Başlangıç şablonları

Aşağıdaki `pyproject.toml`, bu sürüm hazırlanırken en küçük bir iskeletle (boş `__init__.py`, `py.typed`, bir paket verisi dosyası, üç test) derlenmiş, temiz bir sanal ortama kurulmuş ve sınanmıştır; komutlar ve çıktılar [VERIFICATION.md](../VERIFICATION.md) V-23 kaydındadır. CI iş akışı çalıştırılmamıştır. Paket adı, lisans ve desteklenen sürümler kopyalamadan önce karara bağlanır ([ADR-0001](../decisions/ADR-0001-name-and-license.md), [0005](../decisions/ADR-0005-python-support.md), [0006](../decisions/ADR-0006-build-backend.md)).

## pyproject.toml

```toml
[build-system]
requires = ["setuptools>=77.0.3"]
build-backend = "setuptools.build_meta"

[project]
name = "scievidence"
version = "0.1.0.dev0"
description = "Scientific method contracts and evidence provenance"
readme = "README.md"
requires-python = ">=3.11"
# ADR-0001 karara bağlanınca açılır:
# license = "<SPDX ifadesi>"
# license-files = ["LICENSE"]
dependencies = []

[project.optional-dependencies]
dev = ["pytest>=8", "hypothesis", "ruff", "mypy", "build", "jsonschema"]

# cli:main yazıldığında açılır:
# [project.scripts]
# scievidence = "scievidence.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
scievidence = ["py.typed", "resources/*.json"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra --import-mode=importlib --strict-markers"
xfail_strict = true
markers = [
    "slow: long-running tests",
    "external: requires network or an external service",
    "formal: proof checks",
    "validation: physical validation against locked data",
    "benchmark: performance measurements",
]

[tool.ruff]
target-version = "py311"
line-length = 100
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM", "PT", "RUF"]

[tool.mypy]
python_version = "3.11"
strict = true
files = ["src"]
```

v0.1 şablonuna göre farklar: setuptools alt sınırı PyPA kılavuzundaki `77.0.3` değerine çekildi; `benchmark` işareti eklendi (test standardı onu anıyor, şablon tanımlamıyordu); `xfail_strict` açıldı ([SSS-TST-004](../standards/03_testing_vv.md)); `twine` bu makinede kurulu olmadığından `twine check` adımı sınanamadı ve şablondan çıkarıldı (yayın iş akışına eklenecek); `jsonschema` şema testleri için eklendi. Derleme sınamasında lisans alanları geçici bir değerle açıktı: wheel üstverisi `License-Expression` alanını taşıdı ve `LICENSE` dosyası `dist-info/licenses/` altına yerleşti.

Geliştirme bağımlılıklarının alt sınırları örnektir; CI'da sınanan sürümler kilit dosyasında kaydedilir.

## İlk dosyalar

| Dosya | İçerik |
|---|---|
| `src/scievidence/__init__.py` | Docstring ve `__all__: list[str] = []` |
| `src/scievidence/py.typed` | Boş |
| `tests/unit/test_import.py` | Public yüzey, kurulu sürüm, paket verisi, yan etkisiz içe aktarma |
| `tests/architecture/test_import_rules.py` | Katman kuralları (P1'de ilk iki katmanla anlam kazanır) |
| `decisions/` | Karara bağlanmış ADR-0001, 0005, 0006 |

Yan etki testi içe aktarmayı, soket açmanın ve yazma kipinde dosya açmanın engellendiği bir alt süreçte yapar ve ağır modüllerin yüklenmediğini denetler ([SSS-PKG-004](../standards/04_release_security.md)):

```python
import subprocess
import sys

HEAVY = {"numpy", "scipy", "requests", "urllib3"}

CODE = f"""
import builtins, socket, sys
def deny(*a, **k): raise RuntimeError("side effect during import")
socket.socket = deny
real_open = builtins.open
def guarded(file, mode="r", *a, **k):
    if any(c in mode for c in "wax+"): raise RuntimeError("write during import")
    return real_open(file, mode, *a, **k)
builtins.open = guarded
before = set(sys.modules)
import scievidence
loaded = {{m.split(".")[0] for m in set(sys.modules) - before}}
assert not loaded & {HEAVY!r}, loaded
"""


def test_import_has_no_side_effects() -> None:
    subprocess.run([sys.executable, "-c", CODE], check=True)
```

İlk test her zaman geçen boş bir test değil, bu duman testidir.

## .gitignore

```gitignore
__pycache__/
*.py[cod]
*.egg-info/
*.dist-info/
.eggs/
.venv/
venv/
build/
dist/
.pytest_cache/
.mypy_cache/
.ruff_cache/
.hypothesis/
.coverage*
htmlcov/
.ipynb_checkpoints/
.env
.env.*
!.env.example
.DS_Store
.science/
release-evidence/
```

JSON ve BibTeX dosyaları toptan dışlanmaz ([depo düzeni](../architecture/01_repository.md)). `.gitignore` gizli bilgi taramasının yerini tutmaz ([SSS-SEC-005](../standards/04_release_security.md)).

## CI iskeleti (GitHub Actions)

```yaml
name: quality
on: [push, pull_request]
permissions:
  contents: read
jobs:
  test:
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest]
        python: ['3.11', '3.12', '3.13', '3.14', '3.15']
        include:
          - {os: windows-latest, python: '3.11'}
          - {os: windows-latest, python: '3.15'}
          - {os: macos-latest, python: '3.11'}
          - {os: macos-latest, python: '3.15'}
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v7          # yayına almadan önce commit SHA'sına sabitle
      - uses: actions/setup-python@v7
        with:
          python-version: ${{ matrix.python }}
      - run: python -m pip install -e ".[dev]"
      - run: python -m ruff check .
      - run: python -m ruff format --check .
      - run: python -m mypy
      - run: python -m pytest -m "not external and not slow and not validation and not formal and not benchmark" --junitxml=test-results.xml
      - run: python tools/check_blueprint.py
  package:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: '3.12'
      - run: python -m pip install build
      - run: python -m build
      - run: |
          python -m venv /tmp/clean
          /tmp/clean/bin/python -m pip install dist/*.whl pytest
          cd /tmp && /tmp/clean/bin/python -m pip check
          cd /tmp && /tmp/clean/bin/python -c "import scievidence; print(scievidence.__file__)"
      - uses: actions/upload-artifact@v7
        with:
          name: dist
          path: dist/
          retention-days: 14
```

Bu iş akışı çalıştırılmamıştır. Eylem ana sürümleri 10 Aralık 2026'da en son sürümlerle eşleşir (V-13); üretimde etiket yerine incelenmiş commit SHA'sı kullanılır ([SSS-SEC-002](../standards/04_release_security.md)). Matris [ADR-0005](../decisions/ADR-0005-python-support.md) önerisini izler. Temiz kurulum işi wheel'i depo dışına kurar; sdist'ten yeniden derleme ve tam takım sürüm iş akışına eklenir ([SSS-PKG-002](../standards/04_release_security.md)).

## Yerel komutlar

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1          # POSIX: source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest
python -m build
python tools/check_blueprint.py
```

Temiz kurulum için depo dışında yeni bir sanal ortam açılır, wheel tam yoluyla kurulur, `python -m pip check` koşar ve `scievidence.__file__` değerinin o ortamı gösterdiği denetlenir.
