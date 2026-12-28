# Doğrulama defteri

Bu paketteki ifadeler üç gruba ayrılır: 10 Aralık 2026'da kaynağından okunanlar, aynı gün bu makinede çalıştırılanlar ve doğrulanmadan aktarılanlar. Bir ifade ilk iki gruptan birinde değilse doğrulanmamıştır.

## Kaynağından okunanlar

Sayfalar bir alt ajan tarafından getirilmiş ve yalnızca sayfada yazanlar raporlanmıştır; ham sayfa içeriği bu pakette saklanmamıştır. Yayıncı sitelerinin engellediği kayıtlar için Crossref API kullanılmıştır.

| Kayıt | Soru | Okunan adres | Bulgu |
|---|---|---|---|
| V-01 | DueCredit kaydı | academic.oup.com (GigaScience) | Başlık, yazarlar, 2016, DOI uyuşuyor |
| V-02 | In-code citation practices | sciencedirect.com; api.crossref.org | **Okunamadı**: 403 ve 429 |
| V-03 | Denney ve ark. 2009 | eprints.soton.ac.uk | **Okunamadı**: 403 |
| V-04 | noWorkflow makalesi | api.crossref.org | Var; Information Systems 145, 102830; sayı tarihi 2027-04, kayıt 2026-11-20 |
| V-05 | FAIRSCAPE | api.crossref.org | Neuroinformatics 20(1); çevrimiçi 2021, basılı 2022 |
| V-06 | RO-Crate makalesi | pubmed.ncbi.nlm.nih.gov | **Okunamadı**: çerez ara sayfası |
| V-07 | Software citation principles | api.crossref.org | Uyuşuyor |
| V-08 | EDAM | pmc.ncbi.nlm.nih.gov | **Okunamadı**: bot denetimi. Alanlar V-07 kaydının kaynakçasından dolaylı alındı |
| V-09 | bio.tools 2026 | academic.oup.com (NAR) | Uyuşuyor; DOI 10.1093/nar/gkag420 |
| V-10 | PyPI'da `scievidence`, `sci-evidence` | pypi.org/pypi/…/json | İkisi de 404 |
| V-11 | setuptools alt sınırı, lisans alanları | packaging.python.org | `setuptools >= 77.0.3`; `license` SPDX ifadesi; tablo biçimi kullanımdan kalkmış |
| V-12 | Python sürüm durumları | devguide.python.org/versions | 3.11–3.13 güvenlik; 3.14–3.15 hata düzeltmesi; 3.10 ömrü 2026-10-01'de bitmiş |
| V-13 | CI eylemlerinin son sürümleri | github.com/actions/…/releases/latest | checkout v7.0.1; setup-python v7.1.0; upload-artifact v7.0.2 |
| V-14 | NASA-STD-7009 sürümü | standards.nasa.gov | Sürüm B, değişiklik 1; belge tarihi 03/05/2024 |
| V-15 | RFC 8785 | rfc-editor.org | JSON Canonicalization Scheme; Haziran 2020; Informational |
| V-16 | pip `--group` | pip.pypa.io (v26.3) | Seçenek belgelenmiş |

V-14 sayfasında "değişiklik tarihi 12/07/2016" da yazmaktadır; bu tarih belge tarihinden eskidir ve anlamı çözülmemiştir.

## Bu makinede çalıştırılanlar

Ortam: Windows 11, Python 3.12.1, pytest 9.0.2, jsonschema 4.22.0, ruff 0.17.2, mypy 2.1.0, build 1.5.0, pip 25.0.1.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-20 | `python -m pytest prototypes -q` | 130 geçti, çıkış 0 |
| V-21 | `python -m mypy --strict` (8 prototip modülü) | Sorun yok, çıkış 0 |
| V-22 | `python -m pip install --help` içinde `group` araması | Eşleşme yok (pip 25.0.1) |
| V-23 | Şablondan iskelet: `python -m build`; wheel'in temiz ortama kurulumu; `pip check`; içe aktarma; 3 test; `ruff check`; `ruff format --check`; `mypy` | Hepsi çıkış 0. `METADATA`: `License-Expression: BSD-3-Clause`, `Requires-Python: >=3.11`. Dosyalar: `dist-info/licenses/LICENSE`, `py.typed`, `resources/vocabulary.json`. `__file__` temiz ortamı gösterdi |
| V-24 | `python tools/check_blueprint.py` | 0 kusur, çıkış 0 |
| V-25 | `python -m ruff check prototypes tools --line-length 110` | Çıkış 0 |

V-23 notları: derleme yalıtılmış ortamda yapıldı ve setuptools'un gereken sürümü PyPI'dan indirildi (makinede kurulu sürüm 70.0.0). Lisans alanları yalnızca bu sınama için geçici bir değerle açıldı; şablonda yorum satırıdır. İskelet dosyaları geçici bir dizinde oluşturuldu ve pakete dahil değildir. İlk koşuda `ruff` bir satır uzunluğu hatası buldu; test düzeltildi ve şablondaki son hâli yeniden koşturuldu.

Prototip testlerinin kapsadıkları: dekoratörün aynı nesneyi döndürmesi ve imzayı koruması; bağlantı sırasından bağımsızlık; geçersiz ve çelişen bildirimlerin reddi; üç değerli bağlaçların dokuz girdi birleşimi; kapsam içerme tablosu; sürüm uyuşmazlığında `stale`; türetilmiş destek durumları; çalışılmış sınır örneğinin kesin değerleri (`0.003`, `0.011`, `0.01405`); sertifika denetleyicisinin altı ret durumu ve kayan noktalı, negatif ya da sayı olmayan beyanın reddi; biçimi bozuk kapsam kısıtının ve boş `all_of`/`any_of` gereksiniminin reddi; yeniden bağlanmış dekoratör adına güvenilmemesi; `metadata_of` kopyası üzerinden üstverinin değiştirilememesi; birden çok biçim taşıyan gereksinimin reddi; sonsuz, NaN, `bool` ve iç içe kapsam değerlerinin reddi; eksik anahtarlı ya da sıfır paydalı çizgenin denetimli kusura dönmesi; niteliği değiştirilen ya da dışarı verilen modül takma adına güvenilmemesi; kanonik JSON'un sıra ve Unicode biçiminden bağımsızlığı; içe aktarmada hata veren modülün çalıştırılmadan taranması; dört şemanın örnekleri kabul, dört tutarsız kaydı reddetmesi; not çekirdeğinde eksiksiz zincirin `grounded` olması, boşluğun ve gösterilmemiş önerinin yukarı taşınması, dayanağın yeni sürümünde bağımlıların `stale` olması, dayanak izi ve bağımlı sorguları, 21 bozuk notun hem prototip hem şema tarafından reddi, döngü ve yinelenen kimliğin reddi; kaydı olmayan sürüme sabitlemenin reddi, dayanak izinin sabitlenen sürümü okuması, türetilmiş notun denemeye dayanamaması, yanlış tipli alanların istisna yerine kusur vermesi, 5000 notluk zincirde yığının taşmaması, bağımlı sorgusunun eski sürümler üzerinden yürümesi.

Test standardındaki el hesabı (`A = [[1, 2], [0, 1]]`, `P = diag(4, 9)` için `A P Aᵀ = [[40, 18], [18, 9]]`) elle yeniden hesaplanmıştır; kod olarak çalıştırılmamıştır.

Deponun kendi CI'ı (`.github/workflows/ci.yml`) 10 Aralık 2026'da GitHub'da koştu. `003a070` commit'inde altı işin hepsi `check_blueprint.py` adımında kaldı (`.pytest_cache/README.md` belge sayılıyordu); `531db75` commit'inde altı iş de geçti: Python 3.11, 3.12 ve 3.13, Ubuntu ve Windows. Sonuçlar GitHub Actions API'sinden okundu; bu koşu yukarıdaki şablon CI'ını değil, yalnızca bu deponun iki komutunu sınar.

### 11 Aralık 2026, P0 paket iskeleti

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, ruff 0.16.9, mypy 2.3.1, setuptools 68.1.2, pip 24.0. Paket kurulmadı; testler `pyproject.toml` içindeki `pythonpath = ["src"]` ile kaynak ağacından koştu.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-26 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 243 geçti (115 `tests`, 128 `prototypes`), 0 kalan, 0 atlanan; çıkış 0 |
| V-27 | `ruff check src tests tools`; `ruff format --check src tests` | İkisi de çıkış 0 |
| V-28 | `mypy --strict src` | 8 kaynak dosyada sorun yok, çıkış 0 |
| V-29 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0 |
| V-30 | `python3 -m pip wheel . --no-deps --no-build-isolation -w /tmp/ykn-wheel` | **Başarısız**, çıkış 1: kurulu setuptools 68.1.2 `project.license` dizgesini (SPDX ifadesi) reddetti; yalnızca `file`/`text` tablosunu tanıyor. `pyproject.toml` `setuptools>=77.0.3` ister; derleme aracı kurulmadığı için wheel, `METADATA` ve `licenses/` dizini bu makinede incelenemedi |

V-26'daki içe aktarma yan etki testi `ykn` ve bütün alt modüllerini `-I -B` ile açılan alt süreçte, soket, yazma kipinde dosya açma, dosya sistemi değişikliği ve süreç başlatmayı reddeden bir denetim kancasıyla içe aktarır; aynı düzenek yedi kasıtlı ihlal modülünün her birini yakalamıştır.

### 11 Aralık 2026, M1 not katmanı

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından (`PYTHONPATH=src`) koştu.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-31 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 307 geçti (223 `tests`, 84 `prototypes`), 0 kalan, 0 atlanan; çıkış 0. Prototipin 44 not testinin hepsi `tests/unit/test_memory_notes.py` içinde pakete karşı koşar |
| V-32 | `ruff check src tests tools`; `ruff format --check src tests` | İkisi de çıkış 0 |
| V-33 | `mypy --strict src` | 11 kaynak dosyada sorun yok, çıkış 0 |
| V-34 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0 |
| V-35 | `PYTHONPATH=src python3 -m ykn check --store examples/notes` | `7 note(s), 0 defect(s)`, çıkış 0 |
| V-36 | Aynı komut, örnek deponun `mean_variance` dosyasının 5. satırındaki virgül silinmiş kopyasında | `example.stats.mean_variance@1.md:6: SE1001: the header is not valid JSON: Expecting ',' delimiter (column 3)`, notlar arası kuralların atlandığı uyarısı; çıkış 2 |

V-31'deki bütünleşme testi `check`, `show`, `why` ve `impact` komutlarını, soket, alt süreç, yazma kipinde dosya açma, içe aktarma, `exec` ve `compile` denetim olaylarını reddeden bir kancanın altında, yalıtılmış alt süreçte örnek depo üzerinde koşturur; dördü de `0` döndü ve hiçbir olay görülmedi. Bu yalnızca bu komutların bu girdide ağa çıkmadığını ve not içeriğinden kod derlemediğini gösterir; her girdi için bir ispat değildir. Sembolik bağ testi bu makinede koştu (atlanmadı); Windows'ta bağ oluşturulamazsa atlanır.

Bu makinede doğrulanmayan: Python `jsonschema` paketi `pattern` için `re.search` kullandığından `note.schema.json` sonu satır sonlu kimliği (`"example.stats.x\n"`) kabul eder; elle yazılmış denetleyici artık reddeder. İkisi bu noktada ayrışır (şemanın ECMA-262 anlamında doğru olduğu varsayılmıştır, denenmemiştir).

### 11 Aralık 2026, M2 dizin ve arama

Ortam: Linux konteyneri, Python 3.13.18, SQLite 3.45.1 (standart kütüphanenin `sqlite3` modülü), pytest 9.1.1, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından (`PYTHONPATH=src`) koştu.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-37 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 381 geçti (297 `tests`, 84 `prototypes`), 0 kalan, 0 atlanan; çıkış 0 |
| V-38 | `ruff check src tests tools`; `ruff format --check src tests` | İkisi de çıkış 0 |
| V-39 | `mypy --strict src` | 13 kaynak dosyada sorun yok, çıkış 0 |
| V-40 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0 |
| V-41 | Örnek deponun kopyasında `ykn search mean --store notes` (dizin yokken) | 4 eşleşme, `index_missing` uyarısı, çıkış 0 |
| V-42 | Aynı kopyada `ykn index build --store notes`, ardından `ykn search mean --json` | `indexed 7 note revision(s) from 7 file(s)`, çıkış 0; yanıt dizinden (`answered_from: index`), 4 eşleşme, uyarı yok |
| V-43 | Aynı aramanın JSON çıktısı, `notes/.ykn` silinip dizin yeniden kurulduktan sonra | `cmp` iki çıktıyı aynı buldu, çıkış 0 |
| V-44 | Bir not dosyasına satır eklendikten sonra aynı arama | `index_stale: ... (0 added, 0 removed, 1 changed); answered from the note files`, çıkış 0 |

V-37'deki bütünleşme testi `search` komutunu (dizinsiz ve taze dizinle) soket, alt süreç, yazma kipinde dosya açma, dosya silme ve taşıma, içe aktarma, `exec` ve `compile` olaylarını ve salt okunur olmayan `sqlite3.connect` çağrısını reddeden bir kancanın altında koşturur; iki çağrı da `0` döndü, hiçbir olay görülmedi ve dizin dizininin içeriği değişmedi. Bu yalnızca bu girdide gösterilmiştir. SQLite'ın C katmanındaki dosya işlemleri Python denetim olayı üretmez; salt okunurluk `mode=ro` bağlantısına ve dizin dosyasının baytlarının sorgudan sonra aynı kalmasına dayanır.

Bu makinede doğrulanmayan: Windows ve macOS'ta dizin kurma ve arama; FTS5 içermeyen ya da başka sürümlü SQLite ile koşu (tasarım FTS5'e dayanmaz, denenmedi); büyük depolarda kurma ve arama süresi (ölçülmedi); `method_id` ile kod kataloğu arasındaki bağ (P2 yazılmadı, `pending`).

### 11 Aralık 2026, M3 bağlam paketi

Ortam: Linux konteyneri, Python 3.13.18, SQLite 3.45.1, pytest 9.1.1, jsonschema 4.26, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından (`PYTHONPATH=src`) koştu.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-45 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 448 geçti (364 `tests`, 84 `prototypes`), 0 kalan, 0 atlanan; çıkış 0 |
| V-46 | `ruff check src tests tools`; `ruff format --check src tests` | İkisi de çıkış 0 |
| V-47 | `mypy --strict src` | 14 kaynak dosyada sorun yok, çıkış 0 |
| V-48 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0 |
| V-49 | Örnek deponun Git dışındaki kopyasında `ykn bundle example.stats.normal_interval --budget 1000 --store notes` | `complete`; 1000 tahmini belirteçten 353'ü kullanıldı, dayanak 353 ister; çıkış 0 |
| V-50 | Aynı komut `--budget 150` ile | `partial`; hedef girdi, dört dayanak notu `omitted` içinde; çıkış 0 |
| V-51 | `ykn bundle ... --budget 400 --question interval --body --json` dizin yokken, `ykn index build` sonrasında ve `notes/.ykn` silinip dizin yeniden kurulduktan sonra | `cmp` üç çıktıyı aynı buldu, çıkış 0; gövdelerle dayanak 487 ister, paket `partial` |

V-45'teki bütünleşme testi `bundle` komutunu soket, alt süreç, yazma kipinde dosya açma, dosya silme ve taşıma, içe aktarma, `exec`, `compile` ve her `sqlite3.connect` olayını reddeden bir kancanın altında koşturur; komut `0` döndü ve hiçbir olay görülmedi. Bu yalnızca bu girdide gösterilmiştir.

Bu makinede doğrulanmayan: tahmini belirteç sayısının herhangi bir modelin gerçek belirteç sayısına oranı (ölçülmedi; bütçe yalnızca belirlenimci bir boy ölçüsüdür); paketin bir modele verildiğinde yanıt kalitesine etkisi (deney yapılmadı); çalışma dosyalarının kaydedilen HEAD commit'iyle aynı olup olmadığı (`commit_check: pending`); Git çalışma ağacı ve alt modül biçimlerinin gerçek depolarda okunması (yalnızca sahte `.git` dizinleriyle ve bu klonla sınandı); büyük depolarda süre.

### 11 Aralık 2026, P1 dekoratörler, atıf deposu, çevrimdışı denetim ve `refs verify`

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, jsonschema 4.26, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından (`PYTHONPATH=src`) koştu. Ağ kullanılmadı: `refs verify` yalnızca enjekte edilmiş sahte aktarımla sınandı.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-52 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 659 geçti (585 `tests`, 74 `prototypes`), 0 kalan, 0 atlanan; çıkış 0. Prototipin dekoratör testleri `tests/unit/test_scimeta.py` içinde pakete karşı koşar; `prototypes/scimeta_shim.py` silindi |
| V-53 | `ruff check src tests tools`; `ruff format --check src tests` | İkisi de çıkış 0 |
| V-54 | `mypy --strict src` | 23 kaynak dosyada sorun yok, çıkış 0 |
| V-55 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0 |
| V-56 | `tests/fixtures/citations` içinde `ykn check --offline` | Bir uyarı (`SE2003`, konumsuz bağlantı); 2 kaynak, 1 yan bildirim, 2 bağlantı; çıkış 0 |
| V-57 | Aynı dizinde `ykn check --offline --policy release` | Aynı bulgu hata olarak; çıkış 1 |
| V-58 | Aynı dizinde `ykn refs verify --cache /tmp/ykncache` (`--online` yok) | İstek yapılmadan kullanım hatası; çıkış 2 |
| V-59 | `ykn check --store examples/notes` (bayraksız `check` değişmedi) | `7 note(s), 0 defect(s)`, çıkış 0 |
| V-60 | `python3 benchmarks/decorator_overhead.py` (200 işlev, durum başına 20 taze yorumlayıcı) | Sıcak yol: dekoratörsüz 28.4 ns, dekoratörlü 28.3 ns/çağrı (aynı nesne; fark gürültü). `@source` ve `@scientific_method` uygulaması: 7.52 µs/işlev, bir kez. İçe aktarma ortancası: dekoratörsüz modül 3.15 ms, dekoratörlü modül (`import ykn` dahil) 14.01 ms, yalnız `import ykn` 5.68 ms |

V-60 bu makinede tek koşudur, genel bir başarım iddiası değildir. Aynı betiğin ilk koşusunda yalnız `import ykn` 32.59 ms sürdü; `-X importtime` bunun yaklaşık 34 ms'sini (birikimli) `importlib.metadata` içe aktarımına bağladı. Bunun üzerine `__version__` ilk erişimde okunacak biçimde değiştirildi (PEP 562); V-60 değiştirilmiş kodla ölçüldü. Bütünleşme testi `check --offline` komutunu (iki politikayla) soket, alt süreç, yazma kipinde dosya açma, içe aktarma, `exec` ve `compile` olaylarını reddeden bir kancanın altında koşturur; çıkış kodları `[0, 1]`, hiçbir olay görülmedi.

Bu makinede doğrulanmayan: gerçek Crossref ve DataCite yanıtlarıyla `refs verify` (ağ yok; yanıt biçimleri hizmetlerin belgelerinden değil, kodda okunan alanlardan elle yazılmış sahte yanıtlarla sınandı, `pending`); Windows ve macOS'ta koşu; Kozmos pilotu (P1.6, depo bu ortamda yok, `pending`); M1 kipinde temiz ortamda kopyalanan dosyayla içe aktarma (ADR-0002 kabul testi, `pending`).

### 11 Aralık 2026, P2 yöntem sözleşmesi, statik katalog ve `method find`, `show`, `compare`

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, jsonschema 4.26, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından (`PYTHONPATH=src`) koştu. Ağ kullanılmadı. Taranan bütün projeler testlerin ya da `/tmp` altında elle yazılmış sentetik ağaçlardır; hiçbiri içe aktarılmadı.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-61 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 867 geçti (815 `tests`, 52 `prototypes`), 0 kalan, 0 atlanan; çıkış 0. Prototipin üç değerli mantık ve tarayıcı testleri `tests/unit/test_logic.py` ve `tests/unit/test_catalog_scan.py` içinde pakete karşı koşar; `prototypes/logic3.py` ve `prototypes/scan.py` silindi |
| V-62 | `ruff check src tests tools`; `ruff format --check src tests` | İkisi de çıkış 0 |
| V-63 | `mypy --strict src` | 31 kaynak dosyada sorun yok, çıkış 0 |
| V-64 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0; `check` ve `match` enumları artık `src/ykn/contracts/logic.py` ile karşılaştırılır |
| V-65 | `tests/unit/test_method_spec.py` | `schemas/method.schema.json` (`jsonschema` ile) ve elle yazılmış doğrulayıcı 96 örneğin hepsinde aynı kararı verdi; belgelenmiş dört daha katı yerde şema kabul, doğrulayıcı ret verdi |
| V-66 | İlk satırı `raise RuntimeError(...)` olan sentetik projede `ykn catalog build`, `ykn method find --operation uq.covariance.propagate --include-conditional --json` | Çıkış 0 ve 0; tek yöntem `conditional`, eksik koşullar `C.shape_compatible`, `A.finite_second_moments` |
| V-67 | Aynı projede kaynak dosyaya bir yorum satırı eklenip `ykn catalog check`, satır silinip yeniden | Çıkış 1 (`SE3006`), sonra 0 |
| V-68 | Bu deponun kaynağında `ykn catalog build --root src --output /tmp/ykn-self.json` iki kez, `cmp`; `ykn catalog check --root src --catalog /tmp/ykn-self.json` | 0 yöntem, 138 `unclassified` simge, 0 tanı; iki dosya bayt bayt aynı; `catalog is fresh`, çıkış 0 |

G2 (`unknown` hiçbir yolda `compatible` üretmez) `tests/unit/test_logic.py` içinde dört yoldan sınandı: `match_status` için dört değerin uzunluğu dörde kadar bütün birleşimleri, `assess` için iki koşulun bütün bildirim birleşimleri (bildirilmemiş dahil), çalışmayan denetleyici ve bildirilmemiş yetenek, `method find` için iki koşul ve bir yetenek isteğinin bütün birleşimleri (75 sorgu). Yol ayırıcısı ve dosya sırasından bağımsız özet, aynı dosyaların `PureWindowsPath` ile, karıştırılmış sırada ve CRLF satır sonlarıyla verilmesiyle benzetildi. Denetleyici testleri `eval`, `exec`, `compile`, `__import__` ve `breakpoint` yerleşiklerini tuzakla değiştirip değerlendirmeyi koşturur; hiçbiri çağrılmadı.

Bu makinede doğrulanmayan: iki gerçek işletim sisteminde aynı katalog özeti (yalnızca benzetim); katalogun wheel içinde dağıtımı ve CI'da iki kurulumun bayt karşılaştırması (ADR-0003; yazılmadı); kurulu wheel'in kaynaklarından üretilen dizin (P2 kabul listesinde, `pending`); ölçek kıyaslaması (P2.6; çalıştırılmadı, sayı yok, `pending`); E1 pilotu (P2.7; `pending`); gerçek bir bilimsel kod tabanında tarama.

### 11 Aralık 2026, P3 kanıt kayıtları, pytest eklentisi ve `evidence audit`

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, jsonschema 4.26, ruff 0.16.9, mypy 2.3.1, git (örnek depolar için). Paket kurulmadı; komutlar kaynak ağacından (`PYTHONPATH=src`) koştu. Ağ kullanılmadı. Bütün projeler ve kanıt kayıtları testlerin ya da `/tmp/p3demo` altında elle yazılmış sentetik projelerdir; hiçbiri içe aktarılmadı (örnek modülün ilk satırı `raise RuntimeError(...)`).

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-69 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 1115 geçti (1096 `tests`, 19 `prototypes`), 0 kalan, 0 atlanan; çıkış 0. Prototipin kapsam ve iddia testleri (33) `tests/unit/test_scope.py` ve `tests/unit/test_support.py` içinde pakete karşı koşar; `prototypes/scope.py` ve `prototypes/claims.py` silindi |
| V-70 | `ruff check src tests tools`; `ruff format --check src tests` | İkisi de çıkış 0 |
| V-71 | `mypy --strict src` | 41 kaynak dosyada sorun yok, çıkış 0 |
| V-72 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0 |
| V-73 | `tests/unit/test_evidence_records.py` | Üç şema (`jsonschema` ile) ve elle yazılmış doğrulayıcılar 9 örnekte ve 45 değişiklikte aynı kararı verdi; belgelenmiş daha katı yerlerde (`2.0` tamsayı, takvim tarihi, `date-time` biçimi) şema kabul, doğrulayıcı ret verdi; dosyasız `pass`, `fail` ve `inconclusive` reddedildi |
| V-74 | `tests/unit/test_evidence_audit.py` | Politika tablosunun sekiz satırı iki politikada ve on durumun her biri ayrı tanıyla (`SE4001`–`SE4010`) beklenen sonucu verdi; kod değişikliği ve sözleşme `revision` değişikliği kanıtı `stale` yaptı, yorum ve düzen değişikliği yapmadı; kanıtsız bir test dosyası iddiayı `unsupported` bıraktı |
| V-75 | `/tmp/p3demo`: `pytest -p ykn.evidence.pytest_plugin --ykn-evidence` (önce `CI` yok, sonra `CI=true`), `ykn evidence audit`, `ykn evidence audit --policy release --output audit.json` | `CI` yokken kayıt `self_declared`: `development` çıkış 0, `release` çıkış 1 (`SE4005`, Git dışında `SE4011`). Sözleşmedeki iddianın kapsamı boş olduğundan `points` kapsamlı kanıt `unknown` kaldı (`SE4003` uyarısı); hedef kapsamı veren iddia dosyasıyla `supported`. `CI=true` ile kaydedilip commit edilen depoda `release` çıkış 0; kaynağa yorum eklenince çıkış 1 (`SE4011`, iddia `supported` kaldı); kod değişip commit edilince çıkış 1 (`SE4002`) |
| V-76 | `tests/unit/test_worktree.py` | `git` ile kurulan örnek depolarda okuyucu temiz, değiştirilmiş, hazırlanmış, izlenmeyen, yok sayılan, silinmiş, kip değişmiş, süren birleştirme, çakışma, commit'siz depo, bağlı çalışma ağacı ve `git gc` sonrası paketlenmiş nesne durumlarında beklenen yanıtı verdi; bu klonda `git status --porcelain` ile aynı temiz ya da kirli kararı |

pytest eklentisi `pytester` ile süreç içinde ve bir kez yeni yorumlayıcıda (`runpytest_subprocess`, `-p ykn.evidence.pytest_plugin`, yalnızca `PYTHONPATH=src`) sınandı. Ham çıktı dosyasıyla uyuşmayan bir `pass` kaydı (başarısız koşunun üstüne yazılmış) denetimde `SE4001` verdi. İlk sürümde çalışma ağacı okuyucusu yalnızca boyut ve `mtime` karşılaştırıyordu; aynı boyutta yazılıp `mtime` değeri geri alınan bir dosyayı temiz saydı, `git status` ise kirli. Okuyucu artık `ctime` ve inode da karşılaştırır; test bunu `git status` ile karşılaştırır.

Bu makinede doğrulanmayan: kurulu paketteki `pytest11` giriş noktası (wheel kurulmadı; yalnızca `pyproject.toml` içeriği test edildi); Windows ve macOS'ta koşu ve çalışma ağacı okuyucusu; SHA-256 nesne biçimli, bölünmüş ya da seyrek dizinli depolar (okuyucu bunları `unknown` sayar, denenmedi); kayıtların imzalanması (yazılmadı; `ci_attested` yalnızca `CI` değişkeninin varlığını beyan eder); iç içe kapsamlar (yazılmadı); Uncertis pilotu (P3.6; depo bu ortamda yok, `pending`), dolayısıyla G3'ün gerçek kayıtlarla pilot koşulu karşılanmadı.

### 11 Aralık 2026, P4 bilimsel oturum, değer tutamaçları ve çıktıya özgü soy

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, jsonschema 4.26, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından koştu. Ağ kullanılmadı. Bütün koşular ve çizgeler testlerde elle kurulmuş sentetik örneklerdir; şema örnekleri sentetik bir koşudan üretildi.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-77 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 1259 geçti, 0 kalan, 0 atlanan; çıkış 0 (P3 sonunda 1115) |
| V-78 | `ruff check src tests tools`; `ruff format --check src tests` | İkisi de çıkış 0 |
| V-79 | `mypy --strict src` | 47 kaynak dosyada sorun yok, çıkış 0 |
| V-80 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0; `lineage_scope` enumu `lineage_report` şemasıyla karşılaştırıldı |
| V-81 | `tests/unit/test_trace_events.py` | Üç şema (`jsonschema` ile) ve elle yazılmış doğrulayıcılar 10 örnekte (6 geçerli, 4 geçersiz) ve 68 değişiklikte aynı kararı verdi; belgelenmiş daha katı yerlerde (RFC 3339 tarih-saat, `1.0` tamsayı sayılmaz) şema kabul, doğrulayıcı ret verdi; çizge doğrulayıcısı sarkan kenarı, çift üretimi, döngüyü, kendine döngüyü, sıra dışı olayı ve girdi dışı bağımlılığı reddetti |
| V-82 | `tests/unit/test_trace_session.py`, `tests/unit/test_trace_lineage.py`, `tests/integration/test_trace_cli.py` | P4 kabul durumları (kullanılmayan çağrı, yalnızca dal koşulunda kullanılan yöntem, ortak bağımlılık, çok çıktılı kapı, yerinde değişim ve takma ad, üreteç durumu, opak geri çağrı, yinelenen ve yeniden girişli çağrı, istisna, iş parçacığı ve görev yalıtımı, oturumlar arası tutamaç `SE5002`, serileştirme ve yeniden okuma, döngü reddi, kesilmiş iz, ayıklama) elle yazılmış beklenen çizgelerle aynı çıktı. G4 sayıları (oluşturulmuş örneklerde, belirlenimci): kullanılmayan çağrıda çağrı düzeyi iz 4 işlem, 4 yöntem, 6 değer; çıktı soyu 1, 1, 2. Dallanmada (iki dal da) çağrı düzeyi 3, 3, 4; çıktı soyu 2, 2, 3 (koşul denetim kenarıyla kalır, günlük çağrısı düşer). Koşul Python'da `.value` ile okunursa iz `incomplete`, neden `unrecorded_flow`, olası yöntem listede |
| V-83 | `python3 benchmarks/tracing_overhead.py` (1000 işlem, 21 yineleme; liste yükü 1000 kayan noktalı sayı) | İşlem başına medyan, µs. Skaler: kapalı 0,039; yalnızca üstveri 0,036; izleme 29,299; izleme ve soy 41,068. Liste: kapalı 2,951; yalnızca üstveri 2,970; izleme 187,226; izleme ve soy 188,742. Aynı makinede bir önceki koşu: skaler 0,037 / 0,037 / 29,911 / 42,827; liste 2,909 / 3,099 / 172,943 / 186,706 |

Ölçüm tek konteynerde, art arda iki koşudur; genel bir iddia değildir. Liste yükünde maliyetin çoğu girdi ve çıktı parmak izidir (yerinde değişim denetimi). Parmak izi kodlayıcısı iyileştirilmeden önceki bir koşuda liste yükünde izleme yaklaşık 1720 µs/işlemdi; kodlayıcı tek özet ve paketlenmiş kayan nokta yoluna geçirildi, yukarıdaki sayılar sonrasıdır. "Yalnızca üstveri" kipinde dekoratör aynı nesneyi döndürdüğünden kapalı kiple farkın ölçüm gürültüsü içinde olması beklenir.

Bu makinede doğrulanmayan: gerçek bir bilimsel hesapta açık çizge kurmanın kullanılabilirliği (ROADMAP risk satırı; pilot yok); keyfî Python için soy (iddia edilmez, kaydedilmemiş akış `incomplete` olur); süreçler arası ve eşzamansız dağıtık koşular; Windows ve macOS; DueCredit ile karşılaştırma (araştırma kapsamı).

### 11 Aralık 2026, P5 dışa aktarma paketi, PROV ve RO-Crate eşlemesi, soru üretimi

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, jsonschema 4.26.0, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından koştu. Ağ kullanılmadı. PROV, RO-Crate ve CFF için dış doğrulayıcı (`rocrate-validator`, `prov`, `cffconvert`) kurulu değildir ve kurulmadı. Bütün projeler, kaynaklar ve kanıt kayıtları testlerde kurulmuş sentetik örneklerdir.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-84 | `python3 -m pytest -q` (`tests` ve `prototypes`) | 1341 geçti, 0 kalan, 0 atlanan; çıkış 0 (P4 sonunda 1259) |
| V-85 | `PYTHONPATH=/tmp/epsim:src python3 -m pytest -q` (`pytest11` giriş noktası benzetimli) | 1341 geçti, 0 kalan, 0 atlanan; çıkış 0 |
| V-86 | `ruff check src tests tools`; `ruff format --check src tests`; `mypy --strict src` | Üçü de çıkış 0; mypy 57 kaynak dosyada sorun bulmadı |
| V-87 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0; `assessment`, `workflow_step`, `privacy_profile`, `conformance` enumları yeni şemalarla karşılaştırıldı |
| V-88 | `tests/integration/test_export_cli.py`, `tests/unit/test_export_adapters.py` | Dışa aktarılıp `read_package` ile yeniden okunan pakette kimlikler, `"1e-12"` ve `"2.5e-12"` ondalık dizgileri, iptal gerekçesi ve yerine geçme korundu; PROV'da iptal `prov:wasInvalidatedBy`, yerine geçme `prov:wasRevisionOf` olarak göründü; aynı `--generated-at` ile iki paket bayt bayt aynı; `public` pakette değer özeti yok, `private` pakette var; değiştirilen ve eklenen dosya yakalandı; bilinmeyen biçim, dolu dizin, bilinmeyen kaynak ve hatalı zaman çıkış 2. BibTeX düzenli ifade kullanmayan bağımsız bir okuyucuyla anahtar, tür, DOI ve LaTeX kaçışlı başlık için gidiş-dönüş verdi. PROV'un 8 ve RO-Crate'in 9 yapısal kuralının her biri en az bir ihlal örneğini reddetti; manifest şeması dış doğrulayıcı yokken `validated` değerini reddetti |
| V-89 | `tests/integration/test_questions_cli.py`, `tests/unit/test_workflows.py`, `tests/integration/test_workflow_cli.py` | Dört sorunun her biri `pass`, `unknown` ya da gerekçeli `not_applicable` yanıtıyla `--known` içine konunca yeniden sorulmadı, kalan sorular değişmedi; bütün `--json` yanıtları `questions_response` şemasından geçti; iki şablon şemadan ve elle yazılmış çizge kurallarından geçti; çerçeve ve birim uyuşmazlığı, çift bağlama, bağlanmamış girdi, döngü, yanlış `converts`, işlem adımında gizli dönüşüm ve sarkan çıktı reddedildi; plan aynı girdide aynı, hiçbir adım çalışmadı |
| V-90 | `/tmp/p5/proj` sentetik projesinde `python3 -m ykn export --output out2 --all-references --generated-at 2026-12-11T00:00:00Z`; `--format cff --json` | Çıkış 0, manifestle 11 dosya, `read_package` sorun bulmadı; PROV, RO-Crate ve BibTeX `partial` (yapısal denetimler geçti, dış doğrulayıcı koşmadı). `cff` biçimi çıkış 2, `unsupported_format` |

Bu makinede doğrulanmayan: PROV, RO-Crate ve BibTeX çıktısının dış profil doğrulayıcılarıyla denetimi (G5 gereği `partial` etiketli); Process Run Crate profil sürümü (`0.5`) kaynağından doğrulanmadı; `CITATION.cff` yalnızca zorunlu anahtarlar için satır taramasıyla denetlendi, `cffconvert` koşmadı; `revalidation.json` yazılmadı; gerçek bir projede ya da gerçek bir ajanla kullanım.

### 11 Aralık 2026, P6.2 sertifika biçimi ve bağımsız denetleyici

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, jsonschema 4.26.0, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından koştu. Ağ kullanılmadı. Lean kurulu değildir ve kurulmadı; P6.1 (yinelemenin Lean ispatı) yapılmadı. Bütün sertifikalar ve kanıt kayıtları testlerde kurulmuş sentetik örneklerdir; `formal_proof` türündeki kayıtlar yalnızca denetleyicinin `certified` dalını sınamak için uydurulmuş test verisidir, bir ispatı göstermez. `prototypes/` dizini bu adımda kaldırıldı; aşağıdaki sayılar yalnızca `tests` içindir.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-91 | `python3 -m pytest -q` (yalnızca `tests`) | 1532 geçti, 0 kalan, 0 atlanan; çıkış 0 (P5 sonunda 1341, `prototypes` içindeki 19 test dahil) |
| V-92 | `PYTHONPATH=/tmp/epsim:src python3 -m pytest -q` (`pytest11` giriş noktası benzetimli) | 1532 geçti, 0 kalan, 0 atlanan; çıkış 0 |
| V-93 | `ruff check src tests tools`; `ruff format --check src tests`; `mypy --strict src` | Üçü de çıkış 0; mypy 60 kaynak dosyada sorun bulmadı |
| V-94 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0; `certificate_status` enumu `certificate_report` şemasıyla karşılaştırıldı |
| V-95 | `tests/unit/test_certificate.py` (166 test) | 91 olumsuz durumun her biri beklenen kararı (62 `rejected`, 16 `unknown`, 13 `heuristic`) ve beklenen `SE` kodunu verdi; `SE1002`, `SE1003` ve `SE6001`–`SE6015` kodlarının hepsi en az bir durumda üretildi. Tasarımın olumsuz testleri (kaldırılmış yerel sınır, negatif sabit, bayat kapsam, eksik kenar, birim uyuşmazlığı, dal aşımı, bağıntılı yok olma, aralık taşması, ikili kayan nokta, döngü, iyimser sınır) bunların içindedir. 400 rastgele değişiklikte denetleyici istisna vermedi ve her rapor `certificate_report` şemasından geçti; 25 rastgele çizgede üreticinin sertifikası (sentetik ispat kayıtlarıyla) `certified`, bir sınırı düşürülmüş hâli `rejected` oldu. Çalışılmış örnek (`z` için `0.01405`) üreticinin sertifikasıyla `heuristic` (`SE6015`) verdi |
| V-96 | Bağımsızlık testleri (`tests/unit/test_certificate.py`, `tests/architecture/test_layers.py`) | Denetleyicinin AST içe aktarma kapanışında `ykn.experimental.bounds` yok; yeni bir yorumlayıcıda denetleyici içe aktarılınca üretici `sys.modules`'e girmedi; üretici de denetleyiciyi içe aktarmıyor. `experimental` yalnızca `_core`u ve standart kütüphaneyi içe aktarıyor; başka hiçbir katman onu içe aktarmıyor |
| V-97 | `tests/unit/test_bounds.py` (31), `tests/unit/test_schema_examples.py` (6) | Prototipin 19 testi (sınır ve şema) pakete karşı geçti; `prototypes/` kaldırıldıktan sonra da geçiyor. `test_certificate.py` içinde `bound_certificate` şeması ile elle yazılmış yapı denetimi örneklerde ve değişikliklerde aynı kararı verdi, belgelenmiş daha sıkı yerler hariç (`1.0` tamsayı sayılmaz, sırasız aralık) |

Bu makinede doğrulanmayan: yinelemenin ve denetleyicinin biçimsel ispatı (P6.1 bekliyor; Lean yok); gerçek bir bilimsel hesaptan üretilmiş sertifika; kanıt kayıtlarındaki H2–H4 iddialarının matematiksel doğruluğu (denetleyici yalnızca başvuruyu, sonucu, sürümü ve kapsamı denetler) ve sertifikadaki kanıt özetlerinin kanıt günlüğüyle karşılaştırılması.

### 11 Aralık 2026, P7 etki çözümlemesi ve yeniden doğrulama planı (deneysel)

Ortam: Linux konteyneri, Python 3.13.18, pytest 9.1.1, jsonschema 4.26.0, ruff 0.16.9, mypy 2.3.1. Paket kurulmadı; komutlar kaynak ağacından koştu. Ağ kullanılmadı. Bütün çizgeler, olaylar, eylemler ve maliyetler sentetiktir; eklenmiş hata kümesi tohumdan üretilen yapay dünyalardan oluşur, gerçek bir proje ya da test takımı değildir.

| Kayıt | Komut | Sonuç |
|---|---|---|
| V-98 | `python3 -m pytest -q` | 1700 geçti, 0 kalan, 0 atlanan; çıkış 0 (P6.2 sonunda 1532) |
| V-99 | `PYTHONPATH=/tmp/epsim:src python3 -m pytest -q` (`pytest11` giriş noktası benzetimli) | 1700 geçti, 0 kalan, 0 atlanan; çıkış 0 |
| V-100 | `ruff check src tests tools`; `ruff format --check src tests`; `mypy --strict src` | Üçü de çıkış 0; mypy 67 kaynak dosyada sorun bulmadı |
| V-101 | `python3 benchmarks/revalidation_faults.py` (varsayılanlar: tohumlar 1–5, dünya başına 16 yöntem, tür ve dünya başına 6 hata) | Çıkış 0. Her çeşitlemede 240 hata (8 türün her biri 30; 45'i kasıtlı yanlış eleme taşır). Kaçırılan kritik sonuç (kritik sonuç sayısı `complete` 1730, `flagged` 1796, `unflagged` 1916): `complete` çeşitlemesinde tam takım 421 (hepsi `source`: tam takım inceleme vermez), dosya düzeyi buluşsal yöntem 1549, statik ters bağımlılık 0, dinamik iz 447, geliştirme profili 45 (45 yanlış elemenin hepsi), sertifikalı profil 0 (kesinlik 0,9551, duyarlılık 1,0). `flagged`: tam takım 454, buluşsal 1605, statik ters 76, dinamik iz 374, geliştirme 37, sertifikalı 0 (kesinlik 0,524; tam takım 240 hatanın 188'inde zorunlu oldu). `unflagged` (varsayım bozuk, olumsuz sonuç): statik ters 83, sertifikalı 83, geliştirme 128, dinamik iz 414. Sertifikalı profilde plan maliyeti (`complete`): açgözlü 13894551 CPU ms ve 41448 insan dakikası, kesin 13686910 CPU ms ve 41448 insan dakikası; kesin arama 240 örneğin 240'ında en iyiyi kanıtladı ve 51'inde açgözlüden ucuzdu (`flagged` 2, `unflagged` 51; `unflagged` çeşitlemesinde 2 örnek 43 aday eylemle boyut sınırını (40) aşıp açgözlü plana döndü). Tam takım `complete` çeşitlemesinde toplam 78805682 CPU ms. Değerlendirmenin kendisi 2,9 s duvar saati, 2,9 s CPU sürdü. Sayılar tohumlara bağlı ve belirlenimcidir; ikinci koşu aynı sayıları verdi |
| V-102 | `python3 tools/check_blueprint.py` | 51 belge, 0 kusur, çıkış 0; `impact`, `change_kind`, `dependency_node`, `plan_strategy` ve `revalidation_verdict` enumları yeni şemalarla karşılaştırıldı |
| V-103 | `tests/unit/test_revalidation_impact.py` (22), `test_revalidation_plan.py` (16), `test_revalidation_faults.py` (13) | Her olay türü tasarımdaki varsayılan etkiyi verdi; çizgede olmayan hedef ve `graph_complete: false` hiçbir sonucu `unaffected` bırakmadı; belirsiz kenarla ulaşılan sonuç ulaşılmış sayıldı; sertifikalı profil elemeleri yok saydı. 300 rastgele çizgede sertifikalı profilin her `unaffected` sonucu ulaşılamaz ve eksik düğüme dayanmıyordu. Kesin plan 150 rastgele örnekte kaba kuvvetle aynı en düşük maliyeti buldu, açgözlü hiçbir zaman daha ucuz olmadı. G7: başarısız eylem `red`; koşmamış ya da `inconclusive` eylem, kapsanmayan ya da geçen eylemle karşılanmayan gereksinim `unknown`; destek yokken bütün testler geçse de `green` verilmedi |
| V-104 | `tests/unit/test_revalidation_schemas.py` (72), `test_revalidation_graph.py` (26), `tests/integration/test_revalidate_cli.py` (15) | 7 geçerli örnek kabul, 5 geçersiz örnek ret; elle yazılmış doğrulayıcılar şemalarla değişikliklerde aynı kararı verdi, belgelenmiş yerlerde (yinelenen kimlik, önekle tür uyuşmazlığı, sarkan ya da yinelenen kenar, önkoşul döngüsü) daha katı; rapor, plan ve değerlendirme örnekleri kodun bugünkü çıktısıyla aynı. Katalog, kanıt, iz ve not kurucuları örnek kayıtlardan çizge kurdu; not çizgesinde erişilen notlar `NoteStore.dependents` ile aynı. CLI çıkış kodları 0, 1, 2, 3; `--json` yanıtları şemalardan geçti; `ykn impact <kimlik>` not anlamını korudu, `ykn impact --changed` ve `ykn revalidate` kullanım hatası (2) |
| V-105 | `tests/architecture/test_layers.py` | `experimental` yalnızca `_core`, `evidence`, `tracing`, `memory` ve standart kütüphaneyi içe aktarıyor; `bounds` ve `certificate` yalnızca `_core`u; P7 modülleri P6.2 modüllerini içe aktarmıyor; `cli` dahil hiçbir katman `experimental`i içe aktarmıyor |

Bu makinede doğrulanmayan: gerçek bir projede, gerçek bir test takımında ya da gerçek bağımlılık çizgesiyle etki çözümlemesi (P8); gerçek CPU ve duvar saati maliyetleri (plan maliyetleri sentetik tahminlerdir); sonuç düzeyinde tolerans uyumu (ölçülmedi); kapsam içerme ve kanıt aktarımının yeniden değerlendirilmesi (yazılmadı); literatürdeki gerileme testi seçimi araçlarıyla karşılaştırma. Sertifikalı profilin sıfır kaçırması yalnızca gizli bağımlılıkların eksik işaretlendiği sentetik dünyalarda gösterildi; işaretlenmeyen gizli bağımlılıkta kaçırma vardır (V-101, `unflagged`).

### 12 Aralık 2026, P6.1 ve P2.6, Windows 11

Yerel temel `6c53daa`, Python 3.12.1. Aşağıdaki kayıtlar bu çalışma ağacı için geçerlidir. Önceki tarihlerin sonuçları kendi sürümlerine aittir.

Bu çalışmadaki dosyalar (V-106–109)

- İspat ve açıklamalar — `formal/Recurrence.lean`, `formal/lean-toolchain`, `formal/lakefile.toml`, `formal/lake-manifest.json`, `.gitignore`, `provenance/06_quantitative.md`, `src/ykn/experimental/{__init__,bounds,certificate}.py`, `tests/unit/test_certificate.py`. Python değişiklikleri bu grupta yalnızca açıklamaları günceller.
- Katalog ve kurulum — `benchmarks/catalog_scale.py`, `provenance/03_registry.md`, `tools/check_install.py`, `.github/workflows/ci.yml`.
- Platform testleri — `tests/conftest.py`, `tests/integration/test_revalidate_cli.py`, `tests/unit/test_{catalog_build,citation_check,config,memory_files,reference_store}.py`.
- Durum kayıtları — `README.md`, `ROADMAP.md`, `CHANGELOG.md`, `VERIFICATION.md`. `python tools/check_blueprint.py` 51 belgede 0 kusur, `git diff --check` 0 bulgu verdi. İki çıkış da 0.

#### V-106 · Yineleme · `verified in scope`

[Recurrence.lean](formal/Recurrence.lean) için sınır 30 dakikalık ilk denemeydi. `formal/` içinde `lake build` çıkış 0 verdi (3 iş başarılı). Lean 4.33.1, araç zinciri commit'i `819816b2e0a3bf405af45ae5c7af2491d8f5bee6`, doğrudan içe aktarma `Init`, mathlib yok. `#print axioms` çıktısına göre `YKN.recurrence` aksiyom kullanmıyor. `YKN.ratLaws` için liste `propext`, `Classical.choice`, `Quot.sound`. Kaynakta `sorry`, `admit` veya ek aksiyom bildirimi bulunmadı. Son ispat adımı bellekte `sorry` ile değiştirilince `lean --stdin` çıkış 1 verdi. `#guard_msgs` eklenen `sorryAx` bağımlılığını yakaladı.

- Önerme özeti SHA-256 (dosyanın sonuna `#check YKN.recurrence` eklenerek `lean --stdin`, çıktı başı ve sonundaki boşluklar atılmış, LF, UTF-8) `3579f8b380327bb4a008214b2eee1a348db9e10a2033955ee9ad91129c801ac5`.
- Kaynak SHA-256 (UTF-8, LF) `07bff35b908b7bb80e9d1c007e67bc77db529e4fb505f3cdddd55adc164605de`.
- [Varsayım eşlemesi](provenance/06_quantitative.md) H1–H4 altında her düğüm için hata üst sınırını kapsar. Bağımsız inceleme, belirli bir Python hesabına eşleme ve sertifika denetleyicisinin sağlamlık ispatı `pending`. İki sertifika alanı da varsayılan olarak `pending` kalır.

#### V-107 · Statik katalog · `verified in scope`

`python benchmarks/catalog_scale.py N` her satırda yeni bir süreçte bir kez çalıştı, dört çıkış da 0. Bellekte oluşturulan her Python modülü 100 sabit bildirim içerir. Kurulum süresi AST taraması, doğrulama, özet ve diske atomik yazmayı içerir. Sentetik kaynakları üretme süresi hariçtir. Dosyadan yeniden yükleme ve özet doğrulama ayrı ölçüldü. Yüklenen katalogda 100 ayrı işlem için birer `find_methods` ilk sayfa sorgusu çalıştı. Her sorgu kayıtların yüzde birini eşledi. p95 sıralı 100 sürenin 95'incisidir. Bellek, Windows'un süreç boyunca bildirdiği en yüksek çalışma kümesidir.

| Yöntem | Katalog (bayt) | Kurulum (ms) | Yükleme (ms) | Ortanca (ms) | p95 (ms) | Tepe bellek (bayt) |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 171873 | 70,51 | 13,75 | 0,090 | 0,117 | 29130752 |
| 1000 | 1714340 | 612,33 | 92,31 | 0,688 | 0,891 | 43294720 |
| 10000 | 17138992 | 6783,93 | 1315,58 | 8,496 | 10,217 | 225009664 |
| 100000 | 171385494 | 75218,29 | 13239,39 | 90,889 | 106,062 | 2046640128 |

Tek makine, küçük sözleşmeler ve sabit sorgu dağılımı kullanıldı. CLI başlangıcı ve dosya okuma her sorguda yinelenmedi. Gerçek projelerde süre ve bellek gereksinimi bu koşudan çıkarılamaz.

#### V-108 · Windows testleri · `verified in scope`

- Başlangıçta `python -m pytest -q tests/unit/test_bounds.py tests/unit/test_certificate.py` 197 geçti, 0 kalan, 0 atlanan, çıkış 0. Katalog kurulum ve CLI testleri 26 geçti, 1 kaldı, 0 atlandı, çıkış 1 (Windows 1314).
- İlk `python -m pytest -q --tb=line` 1689 geçti, 6 kaldı, 4 atlandı, 2 hata, çıkış 1. Dört test sembolik bağ oluşturamadı. İki Git testi yalıtılmış geçici dizinde 128 verdi ve normal geçici dizinde geçti. Aynı uzun parametre kimliği Windows ortam değişkeni sınırını kurulum ve kapanışta aştı. Girdi aynen korunarak kimlik kısaltıldı.
- Düzenlemeden sonra hedef takım (`test_bounds`, `test_certificate`, `test_catalog_build`, `test_catalog_cli`, `test_citation_check`, `test_config`, `test_memory_files`, `test_reference_store`, `test_revalidate_cli`) 375 geçti, 0 kalan, 6 atlanan, çıkış 0.
- `python -m ruff check --no-cache src tests tools benchmarks/catalog_scale.py`, `python -m ruff format --check --no-cache src tests benchmarks/catalog_scale.py`, `python -m mypy --strict --no-incremental src` çıkış 0. `python -m pytest -q tests/architecture` 49 geçti, 0 kalan, 0 atlanan, çıkış 0.
- Normal geçici dizinde `python -m pytest -q --tb=short` 1694 geçti, 0 kalan, 8 atlanan, çıkış 0. Altı sembolik bağ testi dosya sisteminde bağlantı oluşturulabildiğinde otomatik çalışır (bu makinede Windows 1314). Katalog, yapılandırma, yan bildirim, kaynak deposu, not ve yeniden doğrulama girdilerinin bağlantı davranışı bu koşuda sınanmadı. Diğer iki test Windows'ta Git çalıştırma bitini izleyemediği için atlandı. Bu iki kontrol çalıştırma bitini destekleyen ortam gerektirir.

#### V-109 · Temiz kurulum ve katalog · `verified in scope`

`python -m build` ilk denemede yalıtılmış ortamın derleme gereksinimleri kurulamadığı için çıkış 1 verdi. Ağ erişimli derleme çıkış 0 ile `ykn-0.0.1.dev0.tar.gz` ve `ykn-0.0.1.dev0-py3-none-any.whl` üretti. `python tools/check_install.py` çıkış 0 verdi. Wheel ve sdist ayrı geçici ortamlara kuruldu. İki ortamda da `pip check`, paket konumu, lisans, sürüm, Python alt sınırı, `py.typed`, `ykn --version`, `python -m ykn --version`, `ykn workflow list`, `ykn catalog build --root ykn` ve `ykn catalog check` geçti.

İki kurulu kaynaktan üretilen kataloglar bayt bayt aynıydı (160136 bayt, katalog özeti `sha256:51d0dd33f1da805bb22240f5bad4d7cdb3f0b9fac68aa2bacc6ec249b745240d`). Her ikisinde 304 sınıflandırılmamış simge, 0 yöntem ve 0 tanı bulundu. Bu, kurulumların tutarlılığını sınar. Gerçek bir yöntem kataloğunun kapsamı, iki işletim sisteminde karşılaştırma ve GitHub Actions koşusu `pending`.

#### V-110 · Rust çekirdeği ve yerel kurulum · `verified in scope`

12 Aralık 2026, Windows x64, Python 3.12.1, Rust 1.91.1 GNU, maturin 1.16.0.
[Dosyalar ve katmanlar](native/README.md), [karar](decisions/ADR-0010-native-workspace.md).
Başlangıçtaki iki hedefli Python koşusu 150 geçen, 2 atlanan, 1 seçilmeyen
ve 57 geçen, 1 seçilmeyen test verdi. Yeni Rust paketinin önceden çalışan bir testi yoktu.
Rust derlemesi yerel Zig araç zinciriyle, Windows geçici dosya adı değişiklikleri
korumalı alanda hata 650 verdiği için ilgili koşular dışarıda yapıldı.

| Komut | Çıkış ve gözlem |
|---|---|
| `cargo fmt --all -- --check`, `cargo clippy --workspace --release --locked --all-targets -- -D warnings` | 0, 0 |
| `cargo test --release --locked --workspace --quiet` | 0, 7 geçti, 0 başarısız, 0 atlandı |
| `cargo build --release --locked -p ykn-cli`, `maturin build --release --locked -i python` | 0, 0. Yerel CLI ve cp311-abi3-win_amd64 wheel |
| `python -m pip install --no-index --force-reinstall WHEEL` | 0, .venv/binding ortamı |
| `python -m pytest -q native/tests tests/unit/test_subject_dependencies.py tests/architecture --tb=short` | 0, 81 geçti, 0 başarısız, 0 atlandı. 62 test SDK takımıyla ortak |
| `python -m pytest -q --tb=short` | 0, 1.707 geçti, 0 başarısız, 8 atlandı. Altı sembolik bağ izni, iki Windows çalıştırma biti |
| `python -m build`, `python tools/check_install.py` | 0, 0. SDK wheel ve sdist temiz kurulumları aynı kataloğu üretti |
| `python -I -m ykn memory doctor .ykn/uncertis`, Rust CLI ile `doctor` | 0, 0. 47 öneri, yabancı anahtar, dizin ve kenar uyumsuzluğu yok |
| `python -I -m ykn memory ingest-git .ykn/uncertis . (git rev-parse HEAD) README.md --project uncertis --dry-run` | 0, tek öneri önizlendi. İnceleme kuyruğu boş kaldı |

Bağlayıcı testleri kullanılan wheel'i yükler. Python karar işleviyle 512 durum,
üç revizyonda tam grafikle SQL etki sonuçları, 51 kez güncellenen karar,
işlem içinde sonlanan yazıcı, bozuk nesne, eksik kenar, süre aşımı ve yedekten
dönüş denetlendi. Yazıcı testi SQLite işlemi sırasında süreci sonlandırır.
Fiziksel güç kaybı ve işletim sistemi düzeyinde kaynak yalıtımı denenmedi.

#### V-111 · Uncertis P3.6 · `verified in scope` ve yayın için `not validated`

[Kaynaklar ve tam komutlar](adoption/uncertis.md). Orijinal çalışma ağacındaki
katalog biçimi desteklenmedi. İlk keşif komutları SE3006 ile 2 döndürdü.
YKN içinde hazırlanan ilk kopyanın Git bağlamı pilot için geçersizdi.
Depo dışındaki 1.109 girdili kopya esas alındı. Hazırlama ve katalog derlemesi
0, seçili beş dosyada pytest 0 (43 geçti, 0 başarısız, 0 atlandı).
Katalog özeti `sha256:a4d22f1dbaa5b89a82a41cc4b4798433752503e1abdd44acd87ac13cbf616739`.
Development ve release denetimleri sırasıyla 1 ve 1 döndürdü.
Yerel denetim raporları `.ykn/uncertis-inputs.zip` içinde saklanır.

`python -B adoption/uncertis_workspace.py SNAPSHOT .ykn/uncertis` çıkış 0.
Aynı dosyadaki iki Lean teoreminin dosya bağı tekilleştirildikten sonra
aktarımın tekrarı da işlem 1'i verdi. `.ykn/uncertis-summary.json` ve
`ykn-memory export .ykn/uncertis .ykn/uncertis.zip --project uncertis` (0)
aynı manifest özetini verdi.
`sha256:437b9dcdb38056ec8d2fe6169746eb5fac57cd47dbac174c89b19f0df37aa87a`.
Kurulu CLI ile pilot raporundaki `impact` çıkış 0 ve 13 bağımlı,
`explain` çıkış 0 ve eksik `experimental_validation`, `ask` çıkış 4 ve
1.845 tahmini belirteç verdi. Bunlar bağımsız inceleme değildir.

#### V-112 · Sorgu ölçümü · `verified in scope`

`python benchmarks/workspace.py .ykn/uncertis` iki kez çıkış 0.
[Önceki plan](benchmarks/workspace_windows_before.json) ve
[indeksli plan](benchmarks/workspace_windows_indexed.json) nanosaniye cinsinden
ham gözlemleri içerir. Beş yeni süreç, beş ısınmış süreç, işlem başına yeni
bağlantı. Sentetik ikili ağaçta 10.000 kayıttan 9.999'unun etki listesi için
beşer çağrının medyanı 51.375,73 ms ve 43,79 ms. Her boyutta dönen kimlikler
tam taramayla eşleşti. Pilot etki sorguları aynı sırayla 4,71 ve 7,68 ms
medyan verdi. Makine yükü denetlenmedi, işletim sistemi önbelleği sıfırlanmadı.
Bu deneyden genel hızlanma, RSS kazancı veya kullanıcı zamanı sonucu çıkmaz.

#### V-113 · Dosya bağımlılıkları ve teslim kapsamı

`python -m pytest -q tests/unit/test_revalidation_graph.py tests/unit/test_subject_dependencies.py --tb=short`
değişiklik öncesi 38, sonrasında 39 geçen test verdi. Her iki çıkış 0.
Pilot kopyasındaki `development.json`, katalogdan kurulan `GraphBuilder` ve
`Workspace.explain` karşılaştırması çıkış 0 verdi. Yedi yöntem, 14 dosya
düğümü ve 11 eşleşen konu özeti bulundu.

`ykn memory impact .ykn/uncertis tests/test_aerospace_orbit_uncertainty.py --file --project uncertis`
çıkış 0, 2 yöntem dahil 19 kayıt. Aynı sorguda `science/ykn/cases.json`
çıkış 0, 7 yöntem dahil 34 kayıt. İki sonuçta da kapsam `declared_only`.
Bu dosyalara yazılmadı.

Son kontrollerde aşağıdaki komutların her biri çıkış 0 verdi.
Ruff 143 dosyayı, mypy 75 kaynağı, belge denetimi 54 Markdown dosyasını inceledi.
İlk dizin denetiminde ADR-0010 bağlantısı eksikti (çıkış 1). Bağlantı eklendi.

```sh
python -m ruff check --no-cache src tests tools native/python native/tests adoption/uncertis_snapshot.py adoption/uncertis_workspace.py benchmarks/workspace.py
python -m ruff format --no-cache --check src tests tools native/python native/tests adoption/uncertis_snapshot.py adoption/uncertis_workspace.py benchmarks/workspace.py
python -m mypy --strict --no-incremental src native/python
python tools/check_blueprint.py
git diff --check
```

Değişen dosyalar için `git status --short --untracked-files=all` esas alındı.
Bu turda `native/` içindeki altı Cargo paketi, SQL şeması, bağımlılık kilidi,
Python paketi ve testler, `adoption/uncertis*`, `benchmarks/workspace*`,
`src/ykn/cli.py`, `src/ykn/evidence/{audit,pytest_plugin,subject}.py`,
`src/ykn/experimental/graph.py`, `tests/unit/test_subject_dependencies.py`,
CI, gitignore, README, ROADMAP, CHANGELOG, VERIFICATION, karar dizini,
ADR-0010 ve `memory/04_deferred.md` değişti. V-106–109 dosyaları da
çalışma ağacında korunuyor. Yedek dalı `codex/backup-scievidence-20261212`
üzerinde `99163f1`. Ana dal `6c53daa`. Yeni çalışma yereldir.

#### V-114 · Bağlı projeler ve ortak not sözleşmesi · `verified in scope`

Windows x64, Python 3.12.1, Rust 1.91.1, Lean 4.33.1. Yerel çalışma
`0041783` üzerinden başladı. [ADR-0011](decisions/ADR-0011-linked-workspaces.md)
proje kapsamını ve yetki varsayımını kaydeder. Şema 1'e ait Uncertis
arşivi ayrı dizinde geri yüklendi. Önceki 11 karar, dokuz SDK notu ve
manifest özeti korundu. İkinci bir yapay proje eklendiğinde yöntem
etkisi yerelde 13, iki proje birlikte 14 kayıt oldu. Asıl depo korunuyor.

İlk pytest çağrısındaki dosya deseni PowerShell'de açılmadı, çıkış 4.
Dosya adlarını açarak yapılan başlangıç koşusu 241 geçti, 0 başarısız,
1 atlandı, çıkış 0. Yeni test ilk denemede SDK'nın kabul etmediği kısa
bir not kimliğiyle başarısız oldu (6 geçti, 1 başarısız, 0 atlandı,
çıkış 1). Örnekte geçerli ad alanı kullanıldı. SDK kuralları değiştirilmedi.

| Komut | Çıkış ve gözlem |
|---|---|
| `cargo test --release --workspace --locked --quiet` | 0, 7 geçti, 0 başarısız, 0 atlandı |
| `cargo clippy --workspace --release --locked --all-targets -- -D warnings`, `cargo build --release --locked -p ykn-cli`, `cargo fmt --all --manifest-path native/Cargo.toml -- --check` | 0, 0, 0. İlk ikisi native dizininden |
| `maturin build --release --locked -i python`, `python -m pip install --no-index --force-reinstall WHEEL` | 0, 0. Kurulu Windows abi3 wheel ile denendi |
| `python -m pytest -q native/tests tests/unit/test_memory_notes.py tests/unit/test_memory_files.py tests/unit/test_memory_bundle.py tests/unit/test_memory_search.py tests/unit/test_memory_index.py tests/architecture --tb=short` | 0, 255 geçti, 0 başarısız, 1 Windows sembolik bağ testi atlandı. 33 test native dizininden |
| `python -m pytest -q --tb=short` | 0, 1.707 geçti, 0 başarısız, 8 atlandı. Altı sembolik bağ, iki çalıştırma biti. Hedefli takımla ortak testler var |
| `python -m ruff check --no-cache src tests tools native/python native/tests adoption/uncertis_snapshot.py adoption/uncertis_workspace.py benchmarks/workspace.py` ve aynı yollarla `python -m ruff format --no-cache --check` | 0, 0. 145 dosya |
| `python -m mypy --strict --no-incremental src native/python`, `python tools/check_blueprint.py`, `git diff --check` | 0, 0, 0. 75 kaynak ve 55 belge |
| `lake build`, `lake env lean --stdin`, `python -I tools/lean_evidence.py --check-workspace .ykn/formal-linked` | 0, 0, 0. YKN.recurrence aksiyomsuz, YKN.ratLaws için V-106 listesi korundu. Makbuz development altında supported, release altında unsupported |
| `python benchmarks/workspace.py .ykn/uncertis` | 0. [Ham ölçümler](benchmarks/workspace_windows_linked.json) |

İkili ağaçtaki yaprak açıklaması 1.000 kayıttan 10, 10.000 kayıttan 14 kayıt
yükledi. Medyan süreler sırasıyla 5,08 ve 3,31 ms. Ölçüm sırasında başka
işler de çalıştı. Bu sayılar tepe bellek veya genel hızlanma ölçüsü değildir.
Uncertis'te 47 kaydın 3–8'i tek iddia açıklamasına, 21'i yörünge bağlamına
girdi. [Pilot notları](adoption/uncertis.md) önceki paket boyutlarını günceller.

`ykn memory ask .ykn/uncertis uncertis.orbital_cubature_transform --project uncertis --exact --budget 2000 --tokenizer-json LOCAL_JSON`
çıkış 4 verdi. 21 öğe sığdı, araştırma boşlukları açık kaldı. Teste özel
WordLevel tokenizer 0.23.3 ile `prompt` yeniden sayılınca 1.917 değeri eşleşti.
Belirli bir üretim modeli, sohbet şablonu ve uzaktaki CI çalışması `pending`.
Lean makbuzu ve deney kayıtları bağımsız inceleme sağlamaz.

Değişen dosyalar `native/crates/{domain,kernel,service,storage}/src/lib.rs`,
`native/python/ykn_workspace/{api,cli}.py`, `native/pyproject.toml`,
`native/tests/{test_workspace,test_linked}.py`, `tools/lean_evidence.py`,
`.github/workflows/ci.yml`, `benchmarks/workspace.py` ve yukarıdaki ham JSON,
`README.md`, `native/README.md`, `decisions/README.md`, ADR-0011, pilot
notları, `CHANGELOG.md` ve bu defterdir.

#### V-115 · İlişki keşfi, ispat eşlemesi ve ajan ölçümleri · `verified in scope`

Windows x64, Python 3.12.1, Rust 1.91.1, Lean 4.33.1. Başlangıçta
`python -m pytest -q native/tests --tb=short` 33, `python -m pytest -q
tests/unit/test_evidence_audit.py tests/architecture --tb=short` 85 test
geçirdi. İki çıkış da 0. `formal` altında `lake build` çıkış 0.

| Son denetim | Çıkış | Sonuç |
|---|---:|---|
| `python -m pytest -q native/tests tests/unit/test_agent_comparison.py tests/unit/test_evidence_audit.py tests/architecture --tb=short` | 0 | 124 geçti, 0 başarısız, 0 atlandı |
| `python -m pytest -q --tb=short` | 0 | SDK 1.711 geçti, 0 başarısız, 8 atlandı. Altısı Windows sembolik bağlantı izni, ikisi çalıştırma biti |
| `cargo fmt --all`, `cargo clippy --workspace --release --locked --all-targets -- -D warnings`, `cargo test --workspace --locked --release --quiet`, `cargo build --release --locked -p ykn-cli` | 0 | Rust 7 geçti, 0 başarısız, 0 atlandı |
| `maturin build --release --locked -i python`, `python -m build`, `python tools/check_install.py` | 0 | Yerel Rust wheel, SDK wheel ve kaynak paketi. Temiz SDK kurulumları sınandı |
| `python -I tools/lean_evidence.py --output RECEIPT --check-workspace NEW` | 0 | Beş derleme işi. Teorem ve eşleme aksiyomsuz. Geliştirmede destekli, yayında desteksiz, ilgisiz fiziksel önerme için `alignment_required` |
| `python -B adoption/uncertis_workspace.py SNAPSHOT NEW` | 0 | SDK ve Rust 11 kararda aynı sonucu verdi. Geliştirmede 9/11 destekli, 3.483 hata ve 5 uyarı. Çıkış aktarımın sonucudur |
| `ykn memory discover NEW --project uncertis --limit 100` | 0 | 7 sözleşme, 16 çift, 2 alternatif ve 5 ortak nicelik adayı. Kesilme yok |
| `Workspace.explain` ile 11 yayın kararı ve gradyan kaydı, `Workspace.doctor()` | 0 | Yayında 0/11. Gradyan eşlemesi eksik. Depo bütünlüğü geçti |
| `python benchmarks/agent_comparison.py PILOT --output benchmarks/uncertis_agent_aggregates.json` | 0 | [İki ayrı pilotun sayısal özeti](research/02_experiments.md#uncertis-ajan-deneyleri) |

İlk `python -m ruff check` çıkışı 1 oldu. PT018 için iki doğrulama
ayrıldı. Son `python -m ruff check` ve `python -m ruff format --check`
SDK, araçlar, Rust bağlantısı, testler, iki pilot ve iki kıyaslama betiğinde
çıkış 0 verdi. `python -m mypy --strict --no-incremental src native/python`
75 dosyada, `python tools/check_blueprint.py` 55 belgede çıkış 0 verdi.
`git diff --check` çıkış 0. Son `python -m pytest -q native/tests --tb=short`
çıkış 0, 35 geçti, 0 başarısız, 0 atlandı.

Hedefli testler geniş takımla örtüşür. [Pilot](adoption/uncertis.md)
yayın için `not validated`. Bağımsız fiziksel yorum, önerilen bağların
bilimsel incelemesi, bu sürümle yeni ajan deneyleri ve uçtan uca araştırma
süresi `pending`. Ham deney kayıtları ve çalışma alanları depoya eklenmedi.

Değişen dosyalar `native/crates/{domain,kernel,service,storage}/src/lib.rs`,
`native/crates/kernel/src/{discovery.rs,recurrence.json}`,
`native/python/ykn_workspace/{api,cli}.py`, `native/tests/{test_linked,test_workspace}.py`,
`formal/{Alignment.lean,lakefile.toml}`, `tools/lean_evidence.py`,
`src/ykn/evidence/audit.py`, `tests/unit/{test_agent_comparison,test_evidence_audit}.py`,
`benchmarks/{agent_comparison.py,uncertis_agent_aggregates.json}`,
`README.md`, `native/README.md`, `CHANGELOG.md`, `adoption/uncertis.md`,
`provenance/04_evidence.md`, `research/02_experiments.md` ve bu defter.

#### V-116 · Uncertis üzerinde iki sürümle gerçek ajan deneyi · `verified in scope`

13 Aralık 2026, Windows x64, Python 3.12.1, Codex CLI 0.177.4.
[Deney ve sınırları](research/02_experiments.md#uncertis-sürüm-karşılaştırması)
ile [sayısal sonuçlar](benchmarks/uncertis_replay_20261213.json) birlikte okunmalıdır.

* Başlangıçta `python -m pytest -q tests/unit/test_agent_comparison.py --tb=short`
  çıkış 0 verdi. 2 geçti, 0 başarısız, 0 atlandı. Kopyada
  `python -B -m ykn method find --operation orbit.state.moments --include-conditional --json`
  ve `python -B -m ykn method show uncertis.orbital_cubature_transform --json`
  çıkış 0 verdi.
* `git archive` ile önceki commit'ten alınan `native` altında
  `maturin build --release --locked --offline -i python` ve ayrı dizine
  `python -m pip install --no-index --target TARGET WHEEL` çıkış 0 verdi.
  Yeni sürüm V-115'te kurulan bağlayıcıyı kullandı. İki ayrı
  `python -B adoption/uncertis_workspace.py SNAPSHOT STORE` çıkış 0 verdi.
  Bu kod aktarımı doğrular. Pilotun yayın politikası `not validated`.
* Deneme isteminde `codex exec -m gpt-5.4-mini` çıkış 1 verdi.
  Hesapta desteklenmediği için kayıt öncesinde aday modeli
  `gpt-6-luna` olarak sabitledik. Aday ve hakem için ayrı READY
  oturumları çıkış 0 verdi. Kaynak seçimi ön denetiminde
  `python -B benchmarks/uncertis_context.py SNAPSHOT STORE OP FACETS`
  iki sürümde 24'er rota için çıkış 0 verdi.
* `python -B benchmarks/uncertis_replay.py PUBLIC_QUESTIONS.py SNAPSHOT`
  çıkış 0 verdi. Koşudan önce kaydedilen yerel tasarımın SHA-256 özeti
  `6e94c7b0523749ea3f2cc6a322593c5241138e991edf474a86c21d1893996d01`.
  Dosya ve istem özetleri sonuç belgesinde yer alır.
* Aynı komut `--run` ile çıkış 0 verdi. 48/48 yanıt ve 48/48 kör
  değerlendirme tamamlandı. 0 başarısız çağrı, 0 atlanan görev.
  `python benchmarks/uncertis_metrics.py .ykn benchmarks/uncertis_replay_20261213.json`
  çıkış 0 verdi. 24 soru çifti, eski sürümde 334.189, yeni sürümde
  340.416 aday belirteci. Yerel JSONL sayaçlarından ikinci bir
  `python -B -` hesabı çıkış 0 verdi. Eşlenmiş doğruluk sayıları, toplam
  belirteçler, süre toplamları, medyanlar ve kayıt özeti eşleşti.
* `python -m pytest -q tests/unit/test_uncertis_metrics.py tests/unit/test_agent_comparison.py --tb=short`
  çıkış 0, 7 geçti, 0 başarısız, 0 atlandı. `python tools/check_blueprint.py`
  çıkış 0, 55 belgede 0 hata. `git diff --check` çıkış 0.
* `python -m ruff check` ve `python -m ruff format --check` çıkış 0.
  `python -m mypy --strict --no-incremental` SDK, Rust bağlantısı
  ve üç deney betiğinde çıkış 0 verdi. 78 dosya incelendi.
  `python -m pytest -q tests/architecture --tb=short` çıkış 0,
  49 geçti, 0 başarısız, 0 atlandı.
* `python -m pytest -q --tb=short` çıkış 0 verdi. 1.716 geçti,
  0 başarısız, 8 atlandı. Windows'ta altı test sembolik bağlantı
  izni, iki test çalıştırma biti gerektiriyor. Hedefli sayılar bu
  toplamın içindedir. `python -m build` çıkış 0 verdi.
  `python tools/check_install.py` çıkış 0 verdi. Kaynak paketi ve
  wheel için temiz kurulum katalogları aynıydı (160.136 bayt).

Değişen dosyalar `benchmarks/uncertis_{context,replay,metrics}.py`,
`benchmarks/uncertis_replay_20261213.json`, `tests/unit/test_uncertis_metrics.py`,
`research/02_experiments.md`, `README.md` ve bu defterdir.
Yeni bağımlılık ve paket API değişikliği yoktur. Anahtar, soru bazında
notlar, ham yanıtlar, oturum kimlikleri ve yerel depolar yayımlanmadı.

#### V-117 · Kapsamlı güvence ve deney tasarımı (ADR-0021) · `verified in scope`

21 Aralık 2026, Windows 11, Python 3.12.1, taban 76004f8. Makine bu sırada başka projelerin koşularıyla yüklüydü; süreler bu yüzden tabanın yaklaşık dört katı.

* Tabanda `python -m pytest -q -p no:cacheprovider` çıkış 0 verdi: 2562 geçti, 11 atlandı. `ruff check`, `ruff format --check`, `mypy --strict src` (2.1.0) ve `python tools/check_blueprint.py` çıkış 0 verdi.
* 76004f8'de yazılan karşı örnek betiği A01, A02, A04, A05 ve A06'yı yeniden üretti; sonuçlar [ADR-0021](decisions/ADR-0021-scoped-assurance.md) "Bağlam" tablosunda.
* `git archive 76004f8` ile ayrı dizine açılan eski kod üstünde yeni testler: `tests/unit/test_study_design.py` çıkış 1, 11 testin 11'i kaldı; `test_regions.py` ve `test_scoped_assurance.py` eski kodda API olmadığı için toplanamadı (çıkış 2).
* Değişiklikten sonra tam takım çıkış 0 verdi: 2612 geçti, 0 kaldı, 11 atlandı (z3 yok, Windows dosya kipi, platforma bağlı testler; tabanla aynı 11). Eklenen 50 test: bölge birleşimi 18, kapsamlı profil 18, deney tasarımı 12, CLI 2.
* Anlamı değişen var olan testler güncellendi; sayı ve tolerans değişmedi. Çoğu tasarım beyanı ekler (`independence`, `run`, ikinci duyarlık; `test_reliability.py`, `test_order.py`, `test_verification_studies.py`); biri NEES kopyalarının artık `conditional` olduğunu, biri politika tablosunun 12 satır olduğunu bekler. Ayrıntı `git diff tests/`.
* İkinci okuma (aynı model ailesinden bir ajan, bağımsız inceleme sayılmaz) üç açık buldu. Üçü de yeniden üretildi, düzeltildi ve gerileme testi aldı (ADR-0021 "İkinci okuma").
* `ruff check` ve `ruff format --check` (CI yolları), `mypy --strict src` hem 2.1.0 hem 2.5.0 ile, `mypy --strict native/python/ykn_workspace` (2.5.0, `MYPYPATH=src`), `python tools/check_blueprint.py` (73 belge, 0 kusur) ve `python tools/sources.py verify` (28/28) çıkış 0 verdi.
* Koşulmayanlar: Rust (`cargo test`), Lean, paket derlemesi, z3 işi. Rust çekirdeğinde güvence profili olmadığı için değişiklik oraya taşınmadı.

#### V-118 · Hedefin içindeki karşı örnek (ADR-0022) · `verified in scope`

22 Aralık 2026, Linux x86-64, taban b19c44a.

* Tabanda `python -m pytest -q` (3.13) çıkış 0 verdi: 2601 geçti, 22 atlandı.
* Tabanın kodu üzerinde kurulan geçici projede `e = 5`'te kalan kayıt, `[0, 9]` üzerindeki iddiayı iki politikada da `supported` ve tanısız bıraktı. Aynı betik bu değişiklikle `review_required` ve `SE4010` veriyor.
* Tam takım beş sürümde çıkış 0 verdi: 3.11'de 2669 geçti, 35 atlandı; 3.12, 3.13, 3.14 ve 3.15'te 2682 geçti, 22 atlandı.
* Yeni denetim testlerinin sekizi tabanın `src/` ağacıyla kalıyor.
* Tabanda tasdikli bir `pass` ile tasdiksiz bir `fail` kaydı `development`ta `review_required`, `release`te `supported` ve tanısız sonuç verdi (B06); artık ikisi de `review_required` ve `SE4010` veriyor.
* Rust 1.97.0 ile `cargo fmt --check`, `cargo clippy --workspace --all-targets --locked -- -D warnings` ve `cargo test --workspace --locked` çıkış 0 verdi (29 test). CI 1.91.1 kullanır; bu makineden o sürüm indirilemedi.
* Yerel wheel ile `native/tests`: 64 geçti, 1 atlandı.

#### V-119 · Oracle bağımsızlığı, ortak nedenler, varsayım bakımı (ADR-0023) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13 ve 3.11.

* b19c44a'nın kodu, oracle'ı `none` olan (B01), LAPACK'i paylaştığını yazan (B02) ve paylaşım hakkında susan (B03) `independent_numerical_test` kayıtlarını `release` altında tanısız `supported` gösterdi. Aynı betik bu değişiklikle B01 ve B03'te `unsupported` ve `SE4017`, B02'de `SE4018` veriyor.
* NUREG-0492'nin `T = A + B·C` örneği `{A}` ve `{B, C}` olarak yeniden üretildi. 400 rastgele formülde minimal kesme kümeleri ve ortamlar, bütün alt kümelerin ayrı yazılmış bir değerlendiriciyle sayımıyla ve birbirinin eşi olmalarıyla karşılaştırıldı.
* Knight–Leveson'ın Tablo 1'inden aktarılan sayılarla `z = 100,21` bulundu; makaledeki değer 100,51. Sayılar sonradan raporun sayfa görüntüsüyle karşılaştırıldı ve doğru çıktı (V-130).
* Tam takım 3.13'te 2748 geçti, 22 atlandı; 3.11'de 2735 geçti, 35 atlandı. `ruff check`, `ruff format --check`, `mypy --strict src` ve `tools/check_blueprint.py` çıkış 0 verdi.

#### V-120 · Yanlışlama koşucusu (ADR-0024) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* Tek yanlı sınır `N = 100` ve %95 güvende 0,0295; Hoeffding sınırı 0,1358. 59 girdi %5'lik oranı %95 güvenle gösteriyor, 58 girdi göstermiyor.
* `10⁻⁴` yarıçaplı bir başarısızlık bölgesini 60 rastgele girdi kaçırdı, 140 yönlendirilmiş girdi buldu.
* `x − x³/6` yaklaşıklığının `[0, 1]` üzerindeki `10⁻³` iddiası bir pytest koşusuyla uçtan uca sınandı: karşı örnek iddiayı `contradicted` yaptı. Kalan marjları silinip `pass` yazılan aynı kayıt `SE4014` aldı ve sayılmadı.
* Tam takım çıkış 0 verdi: 2781 geçti, 22 atlandı.

#### V-121 · Yeniden denetlenen sertifikalar (ADR-0025) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* 60 rastgele sistemde (mertebe 1–4) sertifikanın hata sınırı, kesirlerle Cramer kuralından bulunan gerçek hatadan büyük ve iki katından küçük çıktı. 400 rastgele simetrik matriste ilk pozitif olmayan ana minörün mertebesi Leibniz determinantlarıyla aynı.
* `[[0,763774618976614, 0,2550690257394217], [0,2550690257394217, 0,0851824691148186]]` matrisinin kesin determinantı negatif; binary64 Cholesky'si `1,4·10⁻¹⁷` pivotla tamamlanıyor. Denetim matrisi reddetti.
* Mertebe 64'te doğrusal sistem denetimi 0,06 s, pozitif tanımlılık 0,58 s sürdü (tek ölçüm, tek makine).
* Tam takım çıkış 0 verdi: 3.13'te 2813 geçti, 22 atlandı; 3.11'de 2800 geçti, 35 atlandı.

#### V-122 · Türev kodu ve hedef nicelik (ADR-0026) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* 4×6'lık bir matrisin devriğinde tek öge `10⁻⁶` değiştirildi; `adjoint` çalışması üç rastgele durumun üçünde farkı gördü.
* `e^x`in %0,1 yanlış türevi 0,4–0,05 adımlarında ±0,2 mertebe toleransını geçti; hata kestirimi 0,01–0,00125 adımlarında `0,001` verdi ve çalışma kaldı.
* Yamuk kuralıyla `∫₀¹ eˣ dx`: `goal` çalışmasının verdiği hata gerçek hatadan büyük, 1,2 katından küçük. En ince ızgarada kestirimin %14'ü kadar sabit kayma eklenince oranlar 0,05 içinde kaldı, mertebe karşılaştırması çalışmayı reddetti.
* Tam takım çıkış 0 verdi: 3.13'te 2839 geçti, 22 atlandı; 3.11'de 2826 geçti, 35 atlandı.

#### V-123 · Kullanımdaki modelin izlenmesi (ADR-0027) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* On çarpanın her birinin beklenen değeri, ortalama hoş görülen sınırın içindeyken 1'i aşmadı (28 000 noktalı orta nokta kuralı ve iki değerli gürültü). Sınırdaki ortalama kayması çarpanlarında değer 1, sınırın 1,5 katında 1'den büyük.
* Ortalama tam sınırdayken `false_alarm_run = 40` ile 300 benzetimde ilk alarma kadar ortalama 126 adım geçti. 1000 akışta 50 adım içindeki yanlış alarm oranı `50/500` sınırını aşmadı.
* 90 günlük benzetilmiş kayıt 22 Aralık 2026 tarihiyle `supported`, 2 Ocak 2027 tarihiyle `stale` verdi. 61. günde başlayan kayma alarm verdi, başlangıcı bir adım içinde kestirildi.
* Tam takım çıkış 0 verdi: 3.13'te 2877 geçti, 22 atlandı; 3.11'de 2864 geçti, 35 atlandı.

#### V-124 · Silinen başarısızlık ve günlüğün kontrol noktaları (ADR-0028) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* Biri geçen biri kalan iki testi olan iddiada başarısızlığı ortadan kaldıran altı işlem `b19c44a` üzerinde iki politikada da `supported` verdi; bugünkü kod altısında da `review_required` veriyor.
* Kalan, geri çekilmiş ve itiraz edilmiş kayıt taşıyan üç küçük günlükte (5, 4 ve 4 dosya) boş olmayan her dosya kümesi silindi: baş biliniyorken 61 kümenin hiçbiri iki politikada da iddiayı `supported` yapmadı.
* Gerçek pytest koşularıyla: kalan test silindi, takım yeniden koşuldu, olay dosyası silindi; iddia `review_required` kaldı. Test düzeltilip geçince `supported` oldu.
* Yeni testler bir önceki işlemenin (`8924042`) kaynaklarıyla koşulduğunda 25'i kaldı; birkaçı orada kontrol noktası işlevi bulunmadığı için.
* Günlüğün başı YKN kullanılmadan, sıralı ve boşluksuz JSON'un SHA-256 özetiyle yeniden hesaplandı.
* Tam takım çıkış 0 verdi: 3.13'te 2929 geçti, 22 atlandı; 3.11'de 2916 geçti, 35 atlandı.

#### V-125 · İddiaların bileşimi (ADR-0029) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* Sabit tohumlu 1500 rastgele eşitsizlik sisteminde her yanıt testin kendi yazdığı yerine koymayla denetlendi: bulunan nokta bütün satırları sağladı, bulunan çelişki ya da türetim çarpanların toplamıyla çıktı. Dört yanıt türünün her birinden 100'den fazla örnek görüldü.
* Bozuk bir çözücünün yanıtları (yanlış çarpan, satırı bozan nokta, çelişmeyen satırlar) `ArithmeticError` ile reddedildi.
* 60 rastgele hata zincirinde bulunan sınır kapalı biçimdeki `Σ d_i Π L_j` değerine eşitti; aynı sınırın kesin eşitsizliği çıkmadı.
* Mutasyon: `linear.py`'nin denetim ve yanıt bölümündeki 57 değişiklikten sağ kalan 8'i eşdeğer bulundu. `composition.py`'deki 224 değişiklikten 50'si ilk koşuda sağ kaldı; hükmü, sınırı ya da yazılan metni etkileyenler için test eklendi, kalanlar boyut sınırları ve gösterim uzunluklarıdır.
* Tam takım çıkış 0 verdi: 3.13'te 3000 geçti, 22 atlandı; 3.11'de 2987 geçti, 35 atlandı.

#### V-126 · Kayıtlı şüpheler ve güvence vakası (ADR-0030) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* Açık şüphe iddiayı iki politikada da `review_required` yaptı ve sınanmış noktada `verification assertable` 1 ile çıktı. Yanıtlayan kayıt geri çekilince şüphe yeniden açıldı.
* 60 rastgele günlükte üretilen bütün vakalar gsn2x'in belgelenmiş kurallarına uydu (testte yeniden yazılan denetleyici). Desteklenmeyen her iddianın vakasında en az bir açık nokta vardı; sayılan her kayıt vakada bir kez yer aldı.
* Mutasyon: `case.py`'deki 77 değişiklikten 9'u, `doubts.py`'deki 31 değişiklikten 2'si ilk koşularda sağ kaldı; metin ve yerleşim için eklenen testlerden sonra kalanlar uzunluk sınırlarıdır.
* gsn2x aracı o gün çalıştırılmadı; araçla deneme V-152'dedir.
* Tam takım çıkış 0 verdi: 3.13'te 3037 geçti, 22 atlandı; 3.11'de 3024 geçti, 35 atlandı.

#### V-127 · Kanıt boşluğundan test iskeleti (ADR-0031) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* b19c44a'da planın iki adımı izlendi, iki test de geçti: iddia `unsupported` kaldı, `gaps` 0 boşluk saydı. Aynı betik şimdi tek adım alıyor ve iddia ilk turda `supported` oluyor.
* Altı kanıt türünün iskeleti üretildi, eklentiyle koşuldu ve atlandı; bir kişinin yazacağı değerlerle doldurulunca altı iddia da `supported` oldu. Hatalı uygulamada doldurulmuş iskelet `contradicted` verdi.
* 200 rastgele iddia kümesinin çıktısında `ruff check` (E, F, W, B, PT, SIM) ve `ruff format --check` (satır 100) çıkış 0 verdi. Bu denetim elle koşuldu, takımın parçası değildir.
* Mutasyon: `skeletons.py`'deki 117 değişiklikten 8'i sağ kaldı. Beşi satır genişliği ve metin kesme sınırıdır. Kalan üçünün biri aynı adlı üçüncü testin numarasını değiştirir, ikisi hiçbir girdide fark yaratmaz.
* Demo projesinin eksik senaryosu döngüye eklenince iddia `supported`, ayrı bir testle kapatılınca `unsupported` oldu; `plan` ikincisinde `one_record` istedi (`tests/integration/test_demo.py`).
* Tam takım çıkış 0 verdi: 3.13'te 3079 geçti, 22 atlandı; 3.11'de 3066 geçti, 35 atlandı.

#### V-128 · Hüküm modüllerinin mutasyon taraması ve son denetim · `verified in scope`

22 Aralık 2026, Linux x86-64.

* Sekiz modülde (`certificates`, `goals`, `monitoring`, `falsification`, `diversity`, `assumptions`, `regions`, `checkpoints`) karşılaştırma, aritmetik, bağlaç, sabit ve min/max üzerinde tek düğümlük değişiklikler denendi. İlk koşuda 908 değişiklikten 238'i sağ kaldı; eklenen testlerden sonra 906 değişiklikten 88'i. Kalanların listesi tek tek okundu: boyut sınırları, tam eşitlikteki `>` ile `≥` farkı, `strict=` bayrakları ve hiçbir girdide fark yaratmayan değişiklikler.
* Testlerin kaçırdığı en ağır değişiklik doğrusal sistem sertifikasındaydı: `‖I − RA‖` normu satır toplamlarının en büyüğü yerine en küçüğü alınsa, satırlarından biri bozuk bir yaklaşık tersle yanlış çözüm onaylanırdı.
* `meets`, `refutes` ve `union_coverage`, sürüm aralıkları ile birimli aralıklarda da ayrı yazılmış bir üyelik tanımıyla karşılaştırıldı (alan başına 500 rastgele durum).
* `falsify` girdi dizisi sabit değerlerle ve bir özetle donduruldu; 3.11, 3.13 ve 3.15 aynı özeti verdi.
* Tam takım beş sürümde çıkış 0 verdi: 3.11'de 3113 geçti, 35 atlandı; 3.12, 3.13, 3.14 ve 3.15'te 3126 geçti, 22 atlandı.
* CI'ın öteki işleri yerelde çıkış 0 verdi: z3 5.5.0 ile 84 test; Rust 1.97.0 ile `cargo fmt`, `cargo clippy` ve 29 test; yerel wheel ile `native/tests` (64 geçti, 1 atlandı); `python -m build` ve `tools/check_install.py`. RO-Crate doğrulayıcısı `w3id.org` adresine erişilemediği için, Lean adımı araç zinciri kurulu olmadığı için yerelde koşmadı; ikisi de aşağıdaki CI koşusunda geçti.
* GitHub Actions, cbc29d8, [51142835327](https://github.com/ayberkdt/YKN/actions/runs/51142835327): 15 işin 15'i başarılı. Linux 3.11–3.15, Windows ve macOS 3.11 ile 3.15, üç platformda Rust, Linux'ta Lean, z3, paket ve RO-Crate. Bir önceki koşuda (4c80cfb, 51140730033) Linux 3.12 işi kaldı: bir `falsify` testi iki koşunun aynı saniyeye düşmesine dayanıyordu. Test düzeltildi; takım, kayıt saatini her çağrıda ilerleten ve donduran iki kipte koşuldu ve saate bağlı başka test bulunmadı.
* numpy 2.5.5, scipy 1.18.1 ve z3 5.5.0 kurulu temiz bir ortamda takımın 13 testi kaldı; b19c44a'da da aynı 13'ü kalıyor (`cannot load module more than once per process`). `pytester`, iç koşunun ilk kez yüklediği modülü bellekten düşürüyor ve C uzantısı ikinci kez yüklenemiyor. `tests/conftest.py` bu kütüphaneleri artık önceden yüklüyor: 3143 geçti, 5 atlandı, çıkış 0.

#### V-129 · Hedefin parçaları üzerinden destek (ADR-0032) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13; Rust 1.97.0.

* Aynı dört durum iki sürümde koştu (`release`). b19c44a: durum başına üç test `unsupported`, üç değeri de yazan tek test `supported`, 5'te birleşen iki sınır `unsupported`. Bu değişiklikle üçü de `supported`; (3, 5) boşluğu olan iki sınır iki sürümde de `unsupported`, tanı boşluğu yazıyor.
* `regions.parts`: üç kapsam türünde 500'er rastgele hedefte her değer tek bir parçada ve onu tutan kayıtların listesiyle bulundu; iki boyutta 200 rastgele hedefte parçalar nokta nokta sayımla aynı çıktı.
* Kural, tanımın durum durum yeniden yazılmış hâliyle 1500 rastgele gereksinim ve kayıt kümesinde karşılaştırıldı. Parçalı desteğin dayandığı varsayımlar 300 rastgele formülde bütün alt kümelerin denenmesiyle aynı çıktı.
* Bir kaydı durumlarına bölmek hükmü değiştirmedi (14 rastgele proje, uçtan uca denetim).
* Rust çekirdeği: 66 bölünme ve 15 karar vakasında Python ile aynı yanıt (`cargo test --workspace` çıkış 0); `cargo clippy -D warnings` çıkış 0; yerel wheel ile `native/tests` 65 geçti, 1 atlandı.
* Tam takım 3.13'te 3236 geçti, 22 atlandı, çıkış 0.

#### V-130 · Knight ve Leveson'ın tablosu ile ASME yordamının tablosu · `verified in scope`

22 Aralık 2026.

* TR-85-11 raporunun s. 12, 15 ve 16 görüntüleri okundu. Tablo 1'in 27 sayısı testteki listeyle aynı, Tablo 2'nin toplamı 1255. Raporun formülü bu sayılarla kesin aritmetikte `z = 100,2134` verir; rapor 100,51 yazar. Tek duyarlıkta toplama sırasına göre 100,22 ve 100,31 bulundu.
* ASME yordamının Tablo 1'indeki üç örnek denklem 3–7 ile yeniden hesaplandı: `p` = 1,537, 0,752 ve 1,508 (basılı değerler 1,53, 0,75 ve 1,51); GCI %2,17, %1,07 ve %0,47 (basılı %2,2, %1,1 ve %0,5).

#### V-131 · Bağımsız testin aralık beyanı (ADR-0033) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13; Rust 1.97.0.

* f1e3f2a, aralık yazan tek bir geçen bağımsız testle [0, 9] hedefini ve `x = 4` hedefini tanısız `supported` gösterdi. Bu değişiklikle ikisi de `unsupported` ve `SE4023`.
* Aralıkta kalan aynı tür kayıt iddiayı `contradicted` yapmaya devam ediyor; geri çekilen kayıt yeniden bildirilmiyor; eski kayıt günlüğün okunmasını bozmuyor (`tests/unit/test_evidence_audit.py`).
* Rust çekirdeği aynı kaydı saymıyor (`cargo test -p ykn-kernel` 21 birim testi, çıkış 0).
* Tam takım 3.13'te 3244 geçti, 22 atlandı, çıkış 0.

#### V-132 · Sabit olmayan inceltme oranı (ADR-0034) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* `f = f₀ + a·hᵖ` ile üretilen 400 rastgele üçlüde mertebe 1e-9 bağıl hatayla geri bulundu; Richardson kestirimi `f₀`ı 1e-9'dan yakın verdi.
* ASME yordamının Tablo 1'indeki iki tekdüze örnek basılı değerleri veriyor (`p` ±0,01; GCI ±%0,05). Salınımlı üçüncü örnek hüküm almıyor.
* Eşit oranda sonuç kapalı biçimle aynı; NPARC örneği değişmedi.

#### V-133 · Noktalardan aralığa: `cover` (ADR-0035) · `verified in scope`

22 Aralık 2026, Linux x86-64, Python 3.13.

* Tek boyutta 3000 rastgele çalışmanın kararı, aralıkların bütün uçlarını ve aralarındaki orta noktaları kesirli sayılarla deneyen ayrı bir denetimle aynı. Boşluk diye yazılan nokta hiçbir komşulukta değil.
* İki ve üç boyutta 300 rastgele çalışmada "örtülü" denen kutudan çekilen 40'ar nokta en az bir komşulukta; "boşluk" denen nokta hiçbirinde değil. Bu sınama örtü kararını çürütebilir ama tek başına ispatlamaz.
* Köşeleri üzerinde duran karelerle paysız döşenen kutu `covered: null` alıyor ve doğrulanmış sayılmıyor.
* Uçtan uca: `sin x ≈ x − x³/6` iddiası 0–600 mrad aralığında `supported`; 0–1000 mrad aralığında karşı örneğin yerinde `contradicted`; eğim yanlış ya da nokta az olduğunda `unsupported`.
* Eğimin doğruluğu denetlenmez; yazarın beyanıdır.
* `cover.py` için 186 formül mutasyonu denendi, 131'i testlerde kaldı (7'si zaman aşımıyla). Yaşayanlardan anlam değiştirenler için test eklendi: köşeye tam yetişen komşuluk, `2⁻¹⁵⁰` genişliğinde boşluk, 4096 nokta, 8 boyut. Kalanlar sınır sabitleri, `strict=` bayrakları ve yalnızca arama sırasını etkileyen işlemlerdir. Tarama yeni testlerle yinelenmedi.

#### V-134 · Plan önce var olan kaydı onarır (ADR-0036) · `verified in scope`

23 Aralık 2026, Linux x86-64, Python 3.13 (testler) ve 3.12 (Uncertis).

* `excluded_by` değerleri denetimin kaynağındaki çağrılarla karşılaştırılır: listede olmayan ya da hiç kullanılmayan neden testi düşürür (`tests/unit/test_plan.py`).
* Uçtan uca: beyansız bağımsız test `release` planında `mend_record` alıyor, beyan yazılıp test yeniden koşunca adım kalkıyor (`tests/integration/test_mending_records.py`).
* Uncertis'in tam kaydında eski planın 4.379 "yeni kanıt" adımı 4.308 `mend_record`, 70 `run_skipped` ve 1 yeni kanıt oldu; öteki adımlar değişmedi.

#### V-135 · Uncertis'in bütün test takımıyla deneme · `verified in scope`

22–23 Aralık 2026. Ortam, sayılar ve sınırlar [raporda](adoption/uncertis_full_audit.md). `b19c44a` ile `f1e3f2a` aynı kayıtlarda karşılaştırıldı: `development` hükümleri aynı, `release` altında 4.304 iddia `SE4017` ile düştü. ADR-0032–ADR-0036'yı içeren kod aynı hükümleri verdi.

`YKN_UNCERTIS_ROOT` ile koşan ve başka yerde hep atlanan iki izleme testi de ilk kez güncel Uncertis (`a23d718`) üzerinde koştu. Biri yöntem sayısını sabit yazdığı için kaldı: Uncertis bu dosyalara 13 Aralık'tan sonra bir yöntem daha kaydetmiş. Test artık pilotun yedi yöntemini adlarıyla arıyor; ikisi de geçti.

#### V-136 · Denetimin hızı · `verified in scope`

23 Aralık 2026, 2 çekirdekli Linux, Python 3.12, Uncertis'in tam kaydı (9.248 iddia).

| Ölçülen | Önce | Sonra |
|---|---|---|
| `evidence audit --policy development` | 49,2 s | 25,9 ve 25,5 s |
| `evidence audit --policy release` | 49,0 s | 30,7 s |
| Kayıt eklentisinin tek dosyalık pytest koşusuna eklediği süre | 34,1 s (`b19c44a`) | 11,6 s |

`development` raporunun JSON'u, eklenen `excluded_by` alanı dışında öncekiyle aynı. Bellek 340–370 MB, değişmedi. Süreler tek makinede birer koşudur.

#### V-137 · Koşu bildirimi (ADR-0037) · `verified in scope`

23 Aralık 2026, Linux x86-64, Python 3.13. Aynı durumlar fb98879 ve bu değişiklikle, `release` altında, tasdikli gerçek pytest koşularıyla çalıştırıldı. fb98879 her birinde çıkış 0 ve tanısız `supported` verdi.

| Durum | Şimdi |
|---|---|
| Kalan test `-k` ile dışarıda | çıkış 1, `SE4024` |
| Kalan testin dosyası toplanamıyor | çıkış 1, `SE4024` |
| Kalan testin dosyası `importorskip` ile kendini atlıyor | çıkış 1, `SE4024` |
| Koşu `-x` ile iki işaretli testin arasında duruyor | çıkış 1, `SE4024` |
| Kod değişti, yalnızca geçen test yeniden koştu | çıkış 1, `SE4024` |
| Test sıkılaştırıldı ve `-k` ile dışarıda bırakıldı | çıkış 1, `SE4024` |
| Yeni bir test yazıldı, kalıyor, hiç kaydedilmedi | çıkış 1, `SE4024` |
| Atlanan testten sonraki koşu `--ignore` ile, alt dizinden ya da `collect_ignore` ile dosyanın üzerinden geçti | çıkış 1, `SE4024` |
| Kalan kayıt ham dosyasıyla birlikte silinmiş | çıkış 1, `review_required`, `SE4019` |

`tests/integration/test_run_manifests.py` bunlara bölünmüş takımı, silinen testi, değiştirilen bildirimi, kontrol noktasını ve tasdiki ekler. `tests/unit/test_marks.py` metinden okunan işaretleri pytest'in `iter_markers` ile verdikleriyle karşılaştırır: 18 işaretin hepsi aynı. Bütün takım pytest 8.0.0 ile de geçti. `pytest-xdist` ile elle bir deneme yapıldı (iki işçi, 13 test): `-m "not slow"` koşusundan sonra dışarıda kalan test `SE4024` aldı, bütün takım koşunca tanı kalktı.

Formül mutasyonu: `manifests.py` 134 mutantın 122'sini, `marks.py` 40 mutantın 36'sını testler yakaladı. Kalan 16'sı dosya boyu sınırları, JSON biçimi, gösterilen ad sayısı ve sonucu değiştirmeyen önbellek ile bildirim ayarlarıdır.

Uncertis kopyasında dört test dosyası bildirimle kaydedildi: işaretler bir eklentiyle geldiği halde 24 satırın hepsi adıyla ve atlama nedeniyle yazıldı. Tam kaydın denetimi bu sürümle aynı 9.248 hükmü verdi.

#### V-138 · Şüphenin kapsamı (ADR-0030) · `verified in scope`

23 Aralık 2026, Python 3.13. `tests/unit/test_doubts.py`: kapsamı hedefle kesişen, kesişmeyen ve karşılaştırılamayan şüphe; karara bağlanmış şüphe kapsamından etkilenmez. `tests/integration/test_case_command.py`: 150–200 km hakkındaki açık şüphe 50 km'deki cümleye izin verir, 150 ve 170 km'dekine vermez; hedefin dışındaki şüphe iddiayı tutmaz.

#### V-139 · CI'da kanıt tarifi · `verified in scope`

23 Aralık 2026, Python 3.13, git 2 ve bash. `tests/integration/test_ci_recipe.py` iki betiği [şablondan](templates/04_evidence_ci.md) okuyup geçici bir Git deposunda koşturdu: geçen koşu `ci_attested` kayıt ve kontrol noktasıyla `release` denetiminden geçti; kalan koşu da kaydedildi ve adım 1 ile bitti; bir dalın başarısızlığı, kontrol noktalarıyla ve bildirimlerle birlikte silmesi `SE4019` verdi; satır sonlarını değiştiren bir kopya kaydı bozmadı. İş akışı GitHub'da çalıştırılmadı.

#### V-140 · Bir kaydın bütün eksikleri (ADR-0036) · `verified in scope`

23 Aralık 2026, Python 3.13. Geliştirici makinesinde beyansız kaydedilen bağımsız test `release` altında tek adımda iki neden alır (`independence`, `trust`); 6082173 yalnızca ilkini veriyordu. Geri çekilen kayıt başka neden taşımaz. Onarılamayan ikinci bir nedeni olan kayıt için plan yeni kanıt ister. `tests/unit/test_plan.py` ve `tests/integration/test_mending_records.py`.

#### V-141 · Rust çekirdeğinde bağımsızlık beyanı (ADR-0023) · `verified in scope`

23 Aralık 2026, Linux x86-64, rustc 1.97.0. `cargo clippy --workspace --all-targets -- -D warnings` çıkış 0; `cargo test --workspace` 32 geçti. Yeniden derlenen wheel ile `native/tests` 77 geçti, 1 atlandı (`panic-test` özelliği kapalı). `test_attestation.py` altı oracle biçimini iki türle, tasdikli kayıtlarla dener ve çekirdeğin hükmünü Python denetiminin `SE4017` kuralıyla karşılaştırır: 12 durumun hepsi aynı.

#### V-142 · Eğimin dayanağı (ADR-0035) · `verified in scope`

23 Aralık 2026, Python 3.13. `tests/integration/test_cover_records.py`: eğimin dayanağı iddianın tek hata noktası olarak listelenir, `--without` iddianın desteğini yitirdiğini söyler, geri çekilince iddia `unsupported` olur. Eğimi gösteren başka bir iddianın kaydı bir şüpheyle bağlandı; o kayıt geri çekilince aralık iddiası `review_required` oldu.

#### V-143 · Yeni çalışma türleri gerçek fonksiyonlarda · `verified in scope`

23 Aralık 2026, Python 3.12, Uncertis `a23d718` kopyası. `ykn verification compile --claim` iskeletleri dolduruldu, dört kayıt alındı ve denetlendi: `cover` 167 ve 19 noktayla, `falsify` 300 denemeyle `verified`. Bileşim 0 m'den başlayan cümleyi `not_shown` (çıkış 1), 1 m'den başlayanı `holds` (çıkış 0) buldu. Beş kod bozmasından dördü görüldü; beşincisi yazılan iddiayı bozmuyordu. Ayrıntı ve sınırlar [deneme raporunda](adoption/uncertis_full_audit.md).

#### V-144 · Dağıtım, atıf dosyası ve başvuru kitaplıkları · `verified in scope`

23 Aralık 2026, Linux x86-64, Python 3.13.

* `python -m build` (build 1.6.1) ve `twine check --strict` (7.0.0): iki arşiv de geçti. Kontrol sırasında wheel'in 99, `sdist`'in 11 derlenmiş dosya taşıdığı görüldü. Düzeltmeden sonra ikisinde de yok; wheel 1.730.533 yerine 642.858 bayt. `tools/check_install.py` eski arşivleri reddediyor, yenileriyle çıkış 0 veriyor.
* `cffconvert --validate` (2.0.0): `CITATION.cff` CFF 1.2.0 şemasına uygun.
* Sınıflandırmaların hepsi `trove-classifiers` listesinde var.
* CI'daki yeni `reference` işi numpy 2.5.5, scipy 1.18.1 ve pytest 8.0.0 ile geçti ([koşu 51188083894](https://github.com/ayberkdt/YKN/actions/runs/51188083894), 6082173). V-128'de atlandığı yazılan karşılaştırmalar artık her itmede koşuyor.

#### V-145 · GitHub görünümü, demo defteri ve Kùzu · `verified in scope`

23 Aralık 2026.

* Depo ana sayfası ve README, oturum açmadan Linux'taki Chrome ile açıldı (b901291). Dört rozet, banner, tablolar ve kod blokları çiziliyor. Banner'ın alt yazısı Segoe UI olmayan sistemde iki yandaki düğümlere 4–10 birim yaklaşıyordu; genişliği `textLength` ile sabitlendi ve üç yazı tipiyle yerelde çizdirilip bakıldı.
* `examples/demo/walkthrough.ipynb` `nbclient` ile baştan koşturuldu, hatasız bitti ve çıktıları yenilendi. `tests/integration/test_demo.py` README'deki ve defterdeki `verification coverage` çıktısını komutun yazdığıyla karşılaştırır.
* [github.com/kuzudb/kuzu](https://github.com/kuzudb/kuzu): sayfa deponun sahibi tarafından 10 Ekim 2025'te arşivlendiğini ve salt okunur olduğunu yazıyor.

#### V-146 · Bütün projenin metin çıktısı · `verified in scope`

23 Aralık 2026, Uncertis'in deneme kopyası (9.251 iddia), Python 3.13.

* Kayıtsız kopyada `verification coverage` 55.509, `matrix` 9.252, `case` 101.643 ve `compile` 275.374 satırlık metin üretiyordu. Dördü de artık iki satır yazıyor; `gaps`, `plan`, `assumptions` ve `evidence audit` 12–168 satırdaydı ve değişmedi.
* Sınırın iki yanı, `--claim`, `--about`, `--output` ve `--json` ile verilen tam çıktı testte: `test_text_about_a_whole_project_stays_readable`, `test_a_case_too_long_to_read_is_not_printed`, `test_a_module_too_long_to_read_is_not_printed`.

#### V-147 · Güvence vakasının GSN bağları (ADR-0030) · `verified in scope`

23 Aralık 2026, Python 3.13.

* GSN Community Standard'ın birinci sürümü, bölüm 1.2.5, stratejiden çözüme bağ saymıyor. Astah'ın el kitabı aynı listeyi veriyor; ayrıntı ve okunma derecesi [literatür notunda](research/04_literature_2026-12.md), "Dokuzuncu tur".
* Testteki denetleyici bu listeye daraltıldı. Değişiklikten önceki `case.py` dosyanın o günkü 16 testinden 9'unda kaldı; yenisi 17 testin hepsinden geçiyor. 60 rastgele günlüğün bütün vakaları dar kurala uyuyor.
* Mutasyon: `case.py`'deki 85 değişiklikten 82'si yakalandı; kalan 3'ü satır genişliği, metin uzunluğu ve gösterilen yer sayısı sınırıdır.

#### V-148 · Geçerlemede güvenilirlik düzeyi (ADR-0038) · `verified in scope`

23 Aralık 2026, Linux x86-64, Python 3.13.

* Genişletme katsayıları GUM'un Tablo G.1'deki altı ve Tablo G.2'den alınan sekiz satırdaki 48 değerine basılı haneleriyle eşit çıktı. SciPy ile sekiz serbestlik derecesi ve dört kuyruk olasılığında bağıl fark `1e-8`in altındaydı.
* 4.000 rastgele tek tepeli dağılımın kuyrukları kesin hesaplandı; sekiz düzeyin hiçbirinde sınır aşılmadı. Sınırı tam tutturan dağılımlar iki eşitsizlik için de kuruldu: daha küçük bir katsayı yanlış olurdu.
* Beş gözlemin ortalamasıyla 20.000 benzetilmiş karşılaştırmada aralık %95 düzeyinde beklenen sıklıkla tuttu; serbestlik derecesi yok sayıldığında aynı aralık %90'ın altında kaldı.
* Eski kaynakla çalıştırılan aynı karşılaştırma `verified` aldı. Kovaryansını yarısı kadar bildiren süzgeç %95 düzeyindeki NEES testini üç koşuyla geçti ve eski kod bunun için ortak olasılığı 0,95 yazdı. Yeni kod ilkine `conditional` diyor, ikincisini toplama katmıyor.
* Mutasyon: `expanded.py`'deki 80 değişiklikten 76'sı yakalandı, kalan 4'ü eşdeğerdir.

#### V-149 · Monte Carlo aritmetiğinde basamak sayısının alt sınırı (ADR-0039) · `verified in scope`

23 Aralık 2026, Linux x86-64, Python 3.13.

* Kaynağın Tablo 4'ünden dört satırdaki 76 değer, yukarı yuvarlanmış üç haneleriyle aynı çıktı; Tablo 3'ten üç satırdaki 27 örnek sayısı eşit çıktı.
* Üç normal örnekli 4.000 benzetilmiş çalışmada alt sınır %95'ten sık tuttu. Eski kuralın kullandığı kestirim, `−log₁₀(σ/|μ|)` değerini bile çalışmaların yarısından çoğunda aştı.
* Yirmi beş koşudan biri çok sapan, normal olmayan bir dağılımda 59 örnekle bulunan sınır 400 çalışmanın %93'ünden çoğunda tuttu; 58 örnek reddedildi.
* 100.000 rastgele özdeş örnek kümesinin %6,8'inde hesaplanan ortalama örneklerden bir yuvarlama farklıydı. Eski kod böyle yedi örneğe "15,9 basamak, `verified`" dedi; yenisi reddediyor.
* Mutasyon: çalışmanın kodundaki 49 değişikliğin 49'u yakalandı.

#### V-150 · Ağ yakınsamasında limitin aralığı (ADR-0040) · `verified in scope`

23 Aralık 2026, Linux x86-64, Python 3.13.

* Kaynağın Şekil 2'sinin sağ panelinden okunan altı Matérn değeri, hesapla 0,06 içinde uyuştu. Aynı hesap Gauss çekirdeğiyle `h = 0,01`'de gerçek değeri kestirimden 6,7 standart sapma uzakta buldu; şekilde de öyledir.
* Altı model kesin kesir aritmetiğiyle `1e-8` içinde aynı çıktı. Üç değer için modellerin ağırlıkları ve limitin dağılımı sayısal integralle `1e-6` içinde uyuştu. Numpy ve SciPy ile yazılmış ikinci uygulama altı çalışmada aynı olasılığı ve aralığı verdi.
* Ölçüm: `python benchmarks/extrapolation_coverage.py --trials 200`, 18 tür veri, 3–8 ağ. Oran 2 ve 1,5'te %95'lik aralık en çok %7,5 oranında kaçırdı, yanlış `verified` en çok %1 oldu. Aynı betik `e3c7b3a` sürümüyle çalıştırıldığında aralık on üç türde en az bir ağ sayısında %97 ya da daha sık kaçırdı ve limiti olmayan bütün veriler `verified` aldı. Tablo [karardadır](decisions/ADR-0040-extrapolated-limit.md).
* Karardaki duyarlılık sayıları C ile yazılmış, depoda bulunmayan ayrı bir çekirdekle ölçüldü (tür ve ağ sayısı başına 300–400 çalışma). Çekirdek 120 rastgele çalışmada Python ile aynı olasılığı `1e-7`, aynı uçları aralığın binde biri içinde verdi.
* Tam düzgün logaritmik veri ağırlıkların taşmasını, rastgele uç girdiler de ilk kestirimin (sonsal ortalama) aralığın dışına düşebildiğini gösterdi. İkisi de düzeltildi. Sonraki 1.737 uç girdide aritmetik hata çıkmadı.
* Aynı veriler `grid` ve `lsq_grid` çalışmalarına verildi: limiti olmayan veri hiç kabul edilmedi, salt gürültü en çok %3 kabul edildi.
* Mutasyon: `extrapolation.py`'deki 300 değişikliğin 274'ü yakalandı. Kalan 26'sının 11'i `strict` seçeneği, ötekiler duyarlık sabitleri, eşitlik sınırları ve sonucu değiştirmeyen ölçekler.

#### V-151 · Son denetim · `verified in scope`

23 Aralık 2026, `75b462b`, Linux x86-64.

* Tam takım beş sürümde çıkış 0 verdi: 3.11'de 3639 geçti, 42 atlandı; 3.12, 3.13, 3.14 ve 3.15'te 3652 geçti, 29 atlandı. Atlananlar numpy, SciPy, z3, Uncertis kaynağı ya da Windows ister; 3.11'dekilerin 13'ü `sys.monitoring` ister.
* `ruff check`, `ruff format --check`, `mypy --strict src` (105 dosya) ve `tools/check_blueprint.py` çıkış 0 verdi.
* Rust 1.97.0 ile `cargo fmt --check`, `cargo clippy` ve 32 test; yeniden derlenen yerel wheel ile `native/tests`: 77 geçti, 1 atlandı.
* `python -m build`, `twine check --strict` ve `tools/check_install.py` çıkış 0 verdi.
* Uncertis'in 9.248 iddialık tam kaydı son kodla yeniden denetlendi: hiçbir iddianın desteği değişmedi. `development` politikası 36 saniyede çıkış 0, `release` 38 saniyede çıkış 1 verdi; desteksiz iddia sayısı 71 ve 4.379'dur. Uncertis kaynağını isteyen 5 izleme testi bu kopyayla geçti.
* GitHub Actions, `75b462b`, [51234752937](https://github.com/ayberkdt/YKN/actions/runs/51234752937): 16 işin 16'sı başarılı. numpy, SciPy ve en eski pytest ile çalışan işte 3673 test geçti, 8'i atlandı.

#### V-152 · Güvence vakasının gsn2x ile çizilmesi (ADR-0030) · `verified in scope`

23 Aralık 2026, Linux x86-64, Python 3.13. gsn2x 4.3.2, `9effad8` işlemesinden Rust 1.97.0 ve `cargo install --locked` ile derlendi.

* Testlerin ürettiği 249 vaka `gsn2x --check --extended-check` ile uyarısız, çıkış 0 verdi ve çizildi. SVG'lerdeki 4.182 öğenin metni dosyadakiyle aynıdır.
* Uncertis'in tam kaydındaki 9.248 iddianın her biri için iki politikada birer vaka üretildi. 18.496 vakanın hepsi aynı denetimden geçti ve çizildi; 198.734 öğenin metni, benzer karakterler asıllarının yerine sayıldığında, iddianın metnidir.
* Olumsuz denetim: bilerek bozulan 10 vakanın altısında araç çıkış 1, ikisinde uyarı verdi. Boş metni ve stratejiden çözüme bağı kabul etti; testteki denetleyici ikisini de reddediyor.
* Bulgu, metin: düzeltmeden önce Uncertis'teki 39 iddianın `4.0 * q * 10.0 * 2.0e6` formülü çizimde `4.0 q 10.0 * 2.0e6` oluyordu. `σ_x` ya da Türkçe tırnaktan sonra gelen bir adres aracı çökertiyordu (çıkış 101); `--check` bunu göstermiyor. Düzeltmeden sonra 100.000 rastgele metnin hepsi gerçek araçla yazıldığı gibi çizildi.
* Bulgu, boyut: araç 250.000 YAML düğümü taşıyan dosyayı okudu, 250.001 düğümlüyü reddetti. Uncertis'in bütün proje vakası bu sınırı aşıyor (`development`: 57.759 öğe, 522.067 düğüm); komut artık bunu yazıyor.
* Metin kurallarının testteki modeli araçsız koşar; 4.000 rastgele metinde araçla aynı çizimi, çökme beklediği ilk 40 metnin hepsinde de çökmeyi verdi.
* Mutasyon: yeni kodda 24 değişikliğin hepsi ve düzenli ifadelerdeki 43 bozuk sürümün 42'si araçsız testlerle yakalandı. Kalan biri aracın düğüm sınırıdır; onu aracı çalıştıran test yakalar.
* Gözle incelenen beş çizimde kutular ve metinler okunuyor. Paylaşılan bağlamlara giden çizgiler başka kutuların üstünden geçebiliyor; yerleşim aracındır.

#### V-153 · Denetlenen projeden gelen metin ve adlar (SSS-SEC-004) · `verified in scope`

23 Aralık 2026, Linux x86-64, Python 3.13. V-152'nin denemesi sırasında bulundu.

* Kaçış dizisi taşıyan iddia ve şüphe metinleri, UTF-8 olmayan dosya ve dizin adları, seçeneklerde bozuk bayt: 162 komutun önceki sürümde (`46fcd0e`) 28'i Python hata dökümüyle bitiyor, 7'si denetim karakterini çıktıya geçiriyordu. Şimdi ikisi de sıfır. Betik depoda değildir; aynı durumların testleri `tests/unit/test_robustness.py`, `tests/unit/test_text.py` ve `tests/unit/test_catalog_build.py` dosyalarındadır.
* `visible` bütün Unicode kod noktalarında sınandı: yalnızca denetim karakterleri (sekme ve satır sonu dışında), yazı yönü denetimleri, eşsiz vekiller, U+FFFE ve U+FFFF değişiyor. `--json` çıktısı okunduğunda metnin aslını veriyor.
* Yeni testlerin 10'u önceki kodda kalıyor. Korumalar birer birer kaldırıldığında 22 bozuk sürümün hepsi yakalandı.
* Kapsam dışı: `catalog.json` ve kanıt kayıtları gibi veri dosyaları U+007F–U+009F aralığını olduğu gibi taşır; bir dosyayı terminale döken okuyucu korunmaz.

#### V-154 · Vakada kısmi kanıt ve gerçekten eksik olan (ADR-0030, ADR-0032) · `verified in scope`

24 Aralık 2026, Linux x86-64, Python 3.13. İkisi de demo projesinin gsn2x çizimine bakılırken bulundu.

* Eksik durumların listesi (`lacking`) tanımın yeniden yazılmış hâliyle karşılaştırıldı: 1.200 rastgele gereksinim ve kayıt kümesi, üç tür, altı durum. Aralıklarda kalan bölge örneklerle sınandı.
* "Eksik" kuralı 1.500 rastgele gereksinim ve kayıt kümesinde tanımla aynı türleri ve aynı en küçük tamamlama kümelerini verdi. Destek hükmü hiçbirinde değişmedi.
* Rust çekirdeğiyle karşılaştırma ve `native/tests`: 417 geçti, 1 atlandı.
* Uncertis'in 9.248 iddiasının satırları iki politikada da önceki sürümle birebir aynıdır; o kayıtta kısmi kanıt yoktur. Yeni vakaların hepsi gsn2x ile yeniden denetlendi ve çizildi (18.496).
* Mutasyon: `support.py`'nin değişen işlevlerindeki 64 değişikliğin 63'ü, `coverage.py`'deki 10'un 10'u, `case.py`'deki 50'nin 48'i yakalandı. Kalanlar eşit uzunluklu iki listenin `strict` seçeneği, başka bir test dosyasının sınadığı güvenilirlik düzeyi metni ve sonradan testi eklenen "ve 1 tane daha" sınırıdır.
* Tam takım beş sürümde çıkış 0 verdi. gsn2x kuruluyken 3.13'te 3705 geçti, 29 atlandı; 3.11'de 3692 geçti, 42 atlandı. Araçsız 3.12, 3.14 ve 3.15'te 3702 geçti, 32 atlandı.
* GitHub Actions, `9d4bb4d`, [51437877680](https://github.com/ayberkdt/YKN/actions/runs/51437877680): 16 işin 16'sı başarılı.

#### V-155 · Güvence vakasının insan için sayfası (ADR-0030) · `verified in scope`

24 Aralık 2026, Linux x86-64, Python 3.13. Sayfalar Chromium 159.0.8154.112 ile açıldı.

* Vakayla karşılaştırma: 60 rastgele günlükte sayılan her geçen ve kalan kayıt sayfada bir kez yer aldı; vakanın eksik kanıt dışındaki her açık noktasına bir satır, iddianın eksik kanıtına bir boşluk karşılık geldi.
* Formüller: 20.000 rastgele formül dizildikten sonra, insanın işlem önceliğini kullanan ayrı bir okuyucuyla aynı değeri verdi (testte 3.000). Test ilk sürümdeki iki yanlışı buldu: `9.37 / 4e3`, "9.37 / 4 × 10³" olarak; `1 / 2*x`, "1 / 2 x" olarak diziliyordu.
* Uncertis: 9.248 iddianın her biri için iki politikada ayrı sayfa üretildi (18.496). Hepsi düzgün XML'dir, işaretleri denetimin hükmüyle aynıdır ve iddianın metni ya başlıkta ya da arkasında harfi harfine durur. Bütün iddiaların tek sayfası 2,3–2,6 saniyede üretildi, 5,5 MB tuttu ve tarayıcıda 1,0–1,4 saniyede açıldı.
* Düzen: 13 örnek sayfa 320–2.560 piksel arasındaki 19 genişlikte, ayrıntıları kapalı ve açık olarak ölçüldü. 494 düzenin hiçbirinde taşma ya da üst üste binme yoktur; bilerek bozulan sürümde aynı ölçüm 38 düzenin 32'sinde kusur buldu. Ölçüm deponun testlerinde yoktur, tarayıcı ister.
* Renk: her durumun yazısı iki görünümde de zeminiyle en az 4,5:1 karşıtlıktadır. Açık görünümde yeşil ile kırmızı, kırmızı-yeşil renk körlüğü benzetiminde ayırt edilemez (ΔE yaklaşık 1); işaretlerin dış hatları bu yüzden ayrıdır.
* Mutasyon: `wording.py`'deki 102 değişikliğin 101'i, `page.py`'deki 321'in 317'si yakalandı. Kalanlar 400 sınırı ve davranışı değiştirmeyen değişikliklerdir.
* Komut: `--output DOSYA.html` sayfanın aynısını yazar. Sayfada iddianın altında yöntemin adı yazıyordu, `--about` ise onu yalnızca reddediyordu. Artık `--about` ve `--claim` o yöntemin iddialarını öneriyor; bu işlevdeki yedi mutasyonun yedisi yakalandı. Bu ekten sonra gsn2x kurulu değilken 3.13'te 3791 test geçti, 32 atlandı; 3.11'de 3778 geçti, 45 atlandı.
* Tam takım gsn2x kuruluyken beş sürümde çıkış 0 verdi: 3.12–3.15'te 3788 geçti, 29 atlandı; 3.11'de 3775 geçti, 42 atlandı.
* Denenmedi: Firefox, Safari, ekran okuyucu ve gerçek okurlar.
* GitHub Actions, `c86ce85`, [51462000450](https://github.com/ayberkdt/YKN/actions/runs/51462000450): 16 işin 16'sı başarılı.

#### V-156 · Durumlarını adlandırmayan iddia ve kapsamda ondalık sayı (ADR-0041, ADR-0042) · `verified in scope`

24 Aralık 2026, Linux x86-64, Python 3.13 ve 3.11, rustc 1.97.0.

* Kusur: yeni bir projede `a³` yerine `a²` yazan bir periyot formülü, yalnızca `a = 1`'de koşan bir testle `supported` oluyor ve `ykn verification assertable` `established` yazıyordu. Aynı proje artık `unsupported` ve `SE4025` veriyor; kapsam yazılınca yanlış formül `contradicted` oluyor (`tests/integration/test_claims_name_their_cases.py`, gerçek pytest koşularıyla).
* Uncertis'in tam kaydı (9.248 iddia, 9.248 kayıt) iki politikada önceki sürümle karşılaştırıldı: destek durumu ve kayıt uygulanabilirliği değişmedi; kapsamı olmayan tek iddia yeni tanıyı aldı.
* Ondalık sayı: rastgele 4.000 sayı yazılıp aynen geri okundu; 3.000 aralık çifti, testte ayrıca yazılmış kesir aritmetiğiyle aynı sonucu verdi.
* Rust ile Python: ilk 120.000 rastgele sorunun 33'ünde yanıtlar ayrıldı. Nedenler Python'da iki işlevin `set` içindeki ondalık metni farklı değerlendirmesi ve Rust'ta 0,1'den küçük sayıların yanlış yazılmasıydı. Düzeltmeden sonra 200.000 soruda fark kalmadı. Karşılaştırma depoda değildir; 103 soruluk seçmesi `native/tests/parity/scope_cases.json` içindedir.
* Mutasyon: değişen kodda 501 değişikliğin 487'si yakalandı. Kalanların ikisi bozuk bir sözleşmenin okunmasıyla ilgilidir, 12'si geçerli girdide davranışı değiştirmez.
* Tam takım: 3.13'te 4045 test geçti, 34 atlandı; 3.11'de 4032 geçti, 47 atlandı. Rust: 23 birim ve 2 eşleşme testi geçti, `clippy` uyarı vermedi. Bu makinede rustc 1.91.1 indirilemediği için 1.97.0 kullanıldı; 1.91.1 ile CI koşar.
* Denenmedi: gerçek bir kullanıcının ilk projesi.

#### V-157 · Rust çekirdeğinin bağımlılıkları (SSS-SEC-006) · `verified in scope`

24 Aralık 2026, Linux x86-64, rustc 1.97.0, cargo-audit 0.23.0, RustSec veritabanı (1.691 bildiri).

* Eski kilit dosyasında (70 paket) üç bildiri vardı: `libsqlite3-sys` 0.35.0 için RUSTSEC-2026-0459, `pyo3` 0.27.2 için RUSTSEC-2026-0176 ve RUSTSEC-2026-0177. `cargo audit` çıkışı 1.
* Yükseltilen kilit dosyasında (66 paket) bildiri yok; çıkış 0. Bütün paketlerin istediği en düşük Rust sürümü 1.91 ya da daha eskidir.
* Rust: bütün çalışma alanının testleri ve `clippy --all-targets -D warnings` geçti. Tekerlek derlendi, temiz bir ortama kuruldu; Python tarafında 77 test geçti, 1 atlandı.
* Depo biçimi: SQLite 3.50.2 ile yazılan depo 3.54.1 ile, 3.54.1 ile yazılan depo 3.50.2 ile okundu ve yazıldı. Bütünlük denetimi temizdi, arama iki derlemede aynı yanıtı verdi (yedi notluk örnek).
* Denenmedi: Windows ve macOS (CI koşar); büyük bir depo.

#### V-158 · Kaydın adlandırdığı kod ve test (SSS-PRV-006, ADR-0028) · `verified in scope`

24 Aralık 2026, Linux x86-64, Python 3.13.

* Kusur: kaynakta `a³` yerine `a³·⁵` yazan bir formül, `PYTHONPATH` üzerinde projenin eski bir kopyası varken testlerinden geçti ve denetim iddiayı `supported` saydı. Test kopyayı koşmuş, kayıt kaynağın sürümünü yazmıştı. Aynı proje artık kayıt yazmıyor ve iki dosyayı adlandırıyor (`tests/integration/test_what_a_test_ran.py`, ayrı süreçteki pytest koşularıyla).
* Aynı kodun yorumu ve satır sonları değişmiş kopyası kaydedilmeyi sürdürüyor. `static-dependencies` açıkken çağrılan modülün kopyası da karşılaştırılıyor.
* Kusur: `parametrize` listesinde 42164 için yanlış yazılan beklenen değer düzeltilip test geçti, iddia `review_required` kaldı. Artık `supported` oluyor; hatalı durum listeden silinip yerine başka bir şey konmazsa ya da kalan koşuda zaten bulunan bir durum geçerse başarısızlık açık kalıyor.
* Mutasyon: `ykn.evidence.loaded` içinde 31 değişikliğin 31'i, denetimin değişen bölümünde 30 değişikliğin 29'u yakalandı; kalan biri için test eklendi.
* Denenmedi: kodu başka bir süreçte koşan test; kurulu paketin yalnızca `.pyc` taşıdığı durum.

#### V-159 · Public olmayan fonksiyon hakkında iddia (ADR-0041) · `verified in scope`

24 Aralık 2026, Linux x86-64, Python 3.13. YKN'nin kendi iddiaları yazılırken bulundu.

* Kusur: `ykn.evidence.reliability.runs_needed` modülün `__all__` listesinde yok. Yan dosyası `SE1001 missing required field 'backend'` aldı, geçen üç test `no subject revision` ile kaydedilmedi. Katalog public olmayan işlevi hiç yazmıyordu.
* Yan dosyanın adlandırdığı işlev artık bulunuyor: `__all__` dışında kalan, `_` ile başlayan ve özel bir sınıfın metodu olan. Özeti, aynı kod public iken verilen özetle aynıdır. Adlandırılmayan işlevler dışarıda kalır; kataloğun sabit özeti (`tests/unit/test_catalog_golden.py`) değişmedi.
* Bulunmayan ad artık iletide geçiyor: `no function p.m.gone in the source roots`.
* Mutasyon: `build.py`'nin değişen işlevlerinde 28 değişikliğin 27'si yakalandı; kalan biri için test eklendi.

#### V-160 · İlk iddia: `ykn start` ve `ykn test` (ADR-0043) · `verified in scope`

24 Aralık 2026, Linux x86-64, Python 3.13.

* Boş bir projeden gösterilmiş iddiaya giden yol ayrı süreçlerde koşuldu; sorular sözde bir uçbirimde tek tek yanıtlandı. `a³` yerine `a²` yazan formül `a = 1` için geçti, `a = 4` için iddianın karşısına yazıldı (`tests/integration/test_start_and_test.py`).
* README, ilk adımlar rehberi ve örneğin README'si komut komut izleniyor: yazılan düzeltmeler dosyalara uygulanıyor, basılan çıktı belgedekiyle satır satır karşılaştırılıyor (`tests/integration/test_first_steps.py`). Örnekteki iddia, test ve ayar dosyaları komutun yazdıklarıyla aynıdır; fark yalnızca beklenen değerlerdir.
* Yayımlanmış yedi pakette önerilen ilk işlevlere bakıldı. `filterpy` için ilk öneri metin döndüren bir yazdırma işleviydi; metin, üreteç ve hiçbir şey döndüren işlevler artık önerilmiyor.
* Üretilen test dosyası, örneğin bir kopyasında ruff'ın `E`, `F`, `I`, `UP`, `B`, `SIM`, `PT` ve `RUF` kurallarından ve biçim denetiminden geçti. `ykn test`, pytest-xdist'in iki işçisiyle ve `-W error` ile aynı sonucu verdi.
* Mutasyon: `first_claim.py` 284 değişikliğin 254'ü, `signatures.py` 75'in 65'i, `progress.py` 70'in 66'sı yakalandı. Kalanlar sayı sınırları, `dataclass` seçenekleri ve aynı sonucu veren yazımlardır.
* Denenmedi: YKN'yi ilk kez gören bir insan. Akışı bu kararı yazan ajan kurdu ve sınadı.

#### V-161 · Neyin neye dayandığı: `ykn graph` (ADR-0044) · `verified in scope`

24 Aralık 2026, Linux x86-64, Python 3.13.

* Çizilen çizgiler 450 rastgele çizgede tanımdan hesaplanan kümeyle karşılaştırıldı: atlanan çizginin yolu kalıyor, döngünün bütün çizgileri duruyor, kesin bir çağrı tahmin yüzünden atlanmıyor (`tests/unit/test_graph.py`).
* Kesişme: en az kesişmesi bütün sıralamalar denenerek bulunan 300 küçük çizgede toplam 1.486 kaçınılmaz kesişmeye 8 kesişme eklendi; 297 çizge en iyi sonuçtadır (ayrı bir ölçüm; `tests/unit/test_layout.py` 80 çizgede aynı karşılaştırmayı yapar). Yükseklikler en küçük karelerin koşullarını sağlıyor.
* Yayımlanmış yedi paketin kaynağı ayarsız çizildi: filterpy 2.0.0 (100 işlev), fluids 1.3.1 (799), lmfit 1.3.4 (134), pymsis 0.13.0 (3), sgp4 2.27 (28), skyfield 1.55 (193), uncertainties 3.2.3 (34). En uzunu 4 saniye sürdü. Bu denemede yerleşik türlerin metotlarına bağlanan yanlış çizgiler bulundu ve kural sıkılaştırıldı.
* Uncertis'in geçici kopyasında 6.617 işlev, 9.248 iddia: 3.899 gösterilmiş, 56 henüz gösterilmemiş, 2.662 iddiasız; 2 dakika 45 saniye. 1.000'den çok işlevi olan bir çevrede (`--about`) listelenmeyen işleve bağlantı kuran kusur test yazılırken bulundu ve düzeltildi; düzeltmeden sonra böyle üç sayfanın bütün bağlantıları yerini buluyor.
* Mutasyon: `graph.py` 138 değişikliğin 137'si, `graph_page.py` 145'in 134'ü, `layout.py` 280'in 230'u yakalandı (23'ü süre aşımıyla). Kalanlar ölçü sabitleri, `dataclass` seçenekleri ve kesişme aramasının aynı nitelikte başka sonuç veren adımlarıdır.
* Denenmedi: Firefox ve Safari; ekran okuyucu; sayfayı okuyan bir insan. "Bir test ona ulaşıyor" durağan bir çağrı yoludur.

#### V-162 · YKN'nin kendi iddiaları · `verified in scope`

24 Aralık 2026, Linux x86-64, Python 3.13.

* Çalışmaları yargılayan on bir işlevin iddiası `ykn start` ile kuruldu (`claims/`, `tests/claims/`): 32 durum, hepsi gösterildi. `ykn test --strict` 9 saniye sürüyor; CI onu öbür testlerle aynı sistemlerde ve Python sürümlerinde koşuyor.
* Beklenen değerlerin kaynağı testin içinde yazar: JCGM 100:2008 Tablo G.1 ve G.2, NASA NPARC'ın ağ yakınsaması örneği, kapalı biçimden elle hesap ve SciPy 1.18.1. Hiçbiri YKN'nin çıktısından alınmadı.
* Bu denemenin bulduğu kusur V-159'dur.
* Denenmedi: bağımsız inceleme. Durumları ve kaynakları kodu yazan ajan seçti; iddialar on bir işlevin adlandırılan durumlarını kapsar, YKN'nin bütün yargılarını değil.

#### V-163 · Kuramlar: türetim ve gereken varsayımlar (ADR-0045) · `verified in scope`

25 Aralık 2026, Linux x86-64, Python 3.11–3.15.

* **Denetim.** Örneklerin bütün türetimleri tek tek bozuldu: katsayı, çarpan, kuvvet, eksik ya da yabancı varsayım. Bozulmuş hiçbiri kabul edilmedi (`tests/unit/test_theory_proofs.py`). Bir ifadenin işareti hakkında söylenen, 120 rastgele kuramda 1.331 noktalık bir ızgarada Python'un kendi aritmetiğiyle tutuyor.
* **Gereken varsayımlar.** En küçük kümeler, 80 rastgele durumda önceden bilinen listeyle, küçük kuramlarda bütün alt kümelerin sayımıyla aynı çıktı. Bir yanıt belirsiz kaldığında listeye "tam" denmiyor.
* **Düzeltme.** "Varsayım şu kadar şaşarsa sonuç bu kadar şaşar" eşitliği, varsayımların hiçbirini sağlamayan rastgele sayılarla kesin olarak denendi.
* **Mutasyon.** Yargının dayandığı dört modülün kaynağı satır satır bozuldu: `proofs` 149 değişikliğin 143'ü, `signs` 186'nın 173'ü, `polynomials` 180'in 168'i, `formulas` 353'ün 315'i yakalandı (20'si süre aşımıyla). Kalanlar tek tek incelendi: sınır sayıları, `dataclass` seçenekleri, yazım sırası, aynı sonucu veren yazımlar ve aracın daha az şey görmesine yol açan iki değişiklik. İlk koşuda `cos(0)` ile `sqrt(4/3)`'ün yanlış değeri testlerden geçiyordu; kod doğruydu, eksik testler eklendi. Aramayı yapan modüllerde (`search`, `models`, `samples`) yakalanma oranı daha düşük. Oradaki bir hata yanıtı bulamamaya yol açar, yanlış yanıta değil; bulunan her şeyi ayrı bir modül denetliyor.
* Bu denemelerin gösterdiği iki kusur düzeltildi. Hatanın sınırı hesaplanırken kilometre ile metre aynı sayılıyordu. `sqrt(a)` geçen bir türetim, köke anlam veren `a > 0` işaretini kullandığını söylemiyordu.
* Denenmedi: bağımsız inceleme; aracı yazandan başka bir kullanıcı; sayfaların Chromium dışındaki görünüşü.

#### V-164 · Rastgele kuramlar, test takımının dışında · `verified in scope`

25 Aralık 2026, Linux x86-64, Python 3.13. mpmath ve SymPy ayrı bir ortamdaydı. Tohumlar geliştirme sırasında kullanılanlardan başkaydı.

* **7.000 kuram, cebir.** 3.060 türetim, varsayımların tuttuğu 33.046 ızgara noktasında denendi; ayrıca yalnızca kullandığını söylediği varsayımların tuttuğu 238.498 noktada. 2.311 karşı örneğin 2.244 tanesi kesirlerle yeniden hesaplandı; kalanında bir kök ya da boş bırakılmış bir değer vardı. Aykırı sonuç çıkmadı.
* **6.000 kuram, atılan küçük terimle.** Türetimlerin 2.686 tanesi küçük terimi atıyordu; düzeltme terimleri 21.835 rastgele noktada kesin olarak tuttu. 2.998 karşı örnek, terime iki küçük değer verilerek sınandı. Aykırı sonuç çıkmadı.
* **40.000 kuram, kök, üstel, logaritma ve açı işlevleriyle.** 20.073 türetim, yalnızca adını verdiği varsayım ve işaretlerin tuttuğu 6.888.621 noktada 40 basamakla denendi; 1.044 türetim için böyle bir nokta bulunamadı. 8.344 karşı örneğin biri dışında hepsi yeniden hesaplandı. Aykırı sonuç çıkmadı.
* **20.000 kuram, zamanla değişen büyüklüklerle.** SymPy varsayımların türevlerini kendi aldı, Newton yinelemesi onları sağlayan 28.817 durum buldu. 9.213 türetim bu durumlarda tuttu. 8.605 karşı örneğin 8.566 tanesi bütün hızlarıyla tamamlandı; kalan 39 tanesinde kök vardı ve denenmedi. Aykırı sonuç çıkmadı. Yinelemenin çift kök yakınında güvenilmez olduğu 43 durum sayılmadı.
* Geliştirme sırasında aynı denemeler iki yanlış "çıkmıyor" yanıtı, birkaç uydurma karşı örnek ve söylenmeyen işaretler buldu. Hepsi düzeltildi, örnekleri testlerdedir.
* Denenmedi: dörtten çok varsayımı olan rastgele kuramlar; derecesi yüksek formüller.

#### V-165 · Türetimler Lean teoremi olarak (ADR-0046) · `verified in scope`

25 Aralık 2026, Linux x86-64, Lean 4.33.1, kitaplıksız.

* Örneklerin 13 teoremi uyarılar hata sayılarak derlendi (iki çekirdekli makinede iki koşu, 26 ve 28 saniye). Yalnızca `propext`, `Classical.choice` ve `Quot.sound` aksiyomlarına dayanıyorlar (`tools/lean_evidence.py`, CI). Uncertis denemesinin 41 teoremi de kabul edildi.
* **Çeviri.** 3.000 rastgele kuramdan 2.521 teorem yazıldı. Adlar bilerek zor seçildi: Lean'in sözcükleri, ispatın adımlarının adları, sonuna çizgi eklenmiş eşleri. Lean metnini kendi kurallarıyla okuyan ayrı bir program sonucu 7.520, varsayımları 8.297 karşılaştırmada dosyadaki formülle aynı buldu. 34 teoremin formülü denenen noktaların hiçbirinde anlam taşımıyordu; onlar karşılaştırılamadı.
* Aynı 2.521 teoremin 2.443 tanesini Lean kabul etti. 78 tanesinde ispat adım ya da süre sınırında durdu; çoğu, bir toplamın karesine bölen formüllerdi. Bunlar yanlış çıkmadı, ama denetlenmiş de sayılmaz.
* Bu denemenin bulduğu kusurlar düzeltildi: `1/(a*b)^2` ayraçsız yazılıyordu, iki büyüklük tek ad alabiliyordu, `K` ve `r` adları başka şeyle karışıyordu, iki yanı aynı olan sonuç yazılamıyordu.
* Denenmedi: eşitsizliklerin aktarılması; Lean'in başka sürümleri.

#### V-166 · Başka ne çıkıyor, ne eksik (ADR-0047) · `verified in scope`

25 Aralık 2026, Linux x86-64, Python 3.13.

* AI-Noether'ın on iki sistemi (d033fd2) üzerinde `benchmarks/theory_noether.py`: 14 hedefin 14'ü türetildi ve her biri için tek yol var. Gereken 70 varsayım tek tek çıkarıldı. `missing` 63 durumda çıkarılanın kendisini, 5 durumda eşdeğerini, 2 durumda boşluğu kapatan başka denklemleri önerdi; hiçbir durum önerisiz kalmadı. Koşu 159 saniye sürdü.
* Bilinen yasalar söylenmeden bulundu: ikili yıldızın kütle fonksiyonu, Jacobi sabiti, roket denklemi, Euler denklemlerinin değişmezleri. Çıkarılan çekim yasası da geri geldi.
* Sabit kalan büyüklüklerin aranması, işi ölçeğe göre bölerek kısaltır. 40 rastgele sistemde bölmeden yapılan aramayla aynı sayıda büyüklük çıktı.
* Denenmedi: gürültülü hedef; birden çok varsayımın birlikte silinmesi. Bulunan hiçbir sonuç literatürde aranmadı.

#### V-167 · Uncertis'in teoremleri kuram olarak · `verified in scope`

25 Aralık 2026, Python 3.13, Uncertis `a23d718` (yalnızca okundu).

* 49 teorem 55 sonuç olarak yazıldı ve hepsi türetildi. Teoremler orada Lean ve Mathlib ile ispatlı olduğundan doğru yanıt biliniyordu. Ayrıntı ve bulunan kusurlar [nottadır](adoption/uncertis_theories.md).
* Beş teoremin varsayımı gereğinden güçlü. Beşi de SymPy ile ayrıca sınandı.
* `tests/integration/test_uncertis_theories.py` on iki dosyadaki 48 sonucu her koşuda yeniden türetiyor ve nottaki sayıları denetliyor.
* Denenmedi: aynı on dört Lean dosyasındaki öteki 130 teoremin yazılıp yazılamayacağı; dosyaların Uncertis'in kendi deposunda kullanılması.

#### V-168 · Kuramlarda dört düzeltme · `verified in scope`

25 Aralık 2026, Windows 11, Python 3.12.

* **Atılan terim.** `e^2 = 0` atılarak bulunan sonuç `using` ile taşındığında tam eşitlik sayılıyordu. `tests/unit/test_theory_chains.py` aynı soruyu ara sonuçla ve ara sonuçsuz soruyor, iki yanıt aynı olmalı. Testler düzeltmeden önceki kodda kaldı.
* **Takımın dışında.** Rastgele kuramlarda her soru ara sonuçla ve ara sonuçsuz soruldu; ara sonuç, onsuz çıkmayan bir şeyi çıkarmamalı. Aynı üç tohumla eski kod 400 soruda 20 kez çıkardı, yeni kod 416 soruda hiç çıkarmadı. Yeni kodda ara sonuçla gelen 63 türetimin 12'si atılan bir terime dayanıyor; örneklem küçük. Bu betik depoda değil.
* **Gönderilen kuramlar.** Örneklerin ve Uncertis'in 19 kuramında `check`, `needs`, sayfa ve Lean çıktısı düzeltmeden önce ve sonra karşılaştırıldı. Yalnızca matematik varsayımının adı eklendi; hiçbir yargı değişmedi, Lean metni aynı kaldı.
* **Matematik varsayımı, uzun sayı, dosyanın üzerine yazma.** Her biri için düzeltmeden önce kalan bir test var; komutla ilgili olanlar `tests/integration/test_theory_command.py` içinde.
* Denenmedi: bağımsız inceleme; kusurları bulan ve düzelten aynı ajan. Linux ve öteki Python sürümleri.

#### V-169 · Komut satırı modüllere bölündü (ADR-0048) · `verified in scope`

* **Çıktılar aynı.** Eski (`ced7d11`) ve yeni sürüm yan yana koşuldu: 65 yardım metni (bütün komutlar ve gruplar) ile 18 yanıt; `check --offline`, `doctor`, `graph`, `verification gaps`, `evidence audit`, `theory check` ve hatalı çağrılar, çoğu `--json` ile. Çıkış kodu, standart çıktı ve hata çıktısı zaman damgaları dışında aynı.
* **Başlama süresi.** Bu makinede (Linux, Python 3.13, beş koşunun en iyisi) `ykn --version` 0,23 → 0,07 s, `graph --help` 0,22 → 0,16 s, `evidence audit --help` 0,23 → 0,15 s, `method --help` 0,23 → 0,11 s, `theory check` 0,34 → 0,31 s. `ykn --help` bütün modülleri okuduğu için aynı kaldı (0,23 s).
* **Testler.** Komutun içine uzanan sekiz test dosyası yeni modüllere bakıyor; hiçbir testin beklediği sonuç değişmedi.

#### V-170 · Yuvarlama hatasının sınırı (ADR-0049) · `verified in scope`

* **İşlevler.** `exp`, `log`, `sin`, `cos`, `tan`, ters ve hiperbolik işlevler, `expm1`, `log1p`, `log2`, `log10` tam sayılarla hesaplanıyor. mpmath ile 3 × 18.000 rastgele değerde (30, 66 ve 200 bit; çoğu, basamakların kaybolduğu yerlere yakın) söz verilen hata hiç aşılmadı; en az beş bit pay kaldı. Test takımındaki karşılaştırma basılı basamaklara, işlevlerin birbiriyle özdeşliklerine ve `decimal`'a karşıdır.
* **Sınır.** Rastgele 440.000 program (1–25 işlem, 1–3 girdi) üretildi; üçte ikisinde sınır bulundu, kalanında kutuda tanımsız bir nokta vardı. 3,5 milyon noktada kayan noktalı sonuç 60 basamaklı sonuçla karşılaştırıldı: hata hiçbir noktada sınırı aşmadı, hiçbir adımın değeri kendi aralığının dışına çıkmadı. Koşu sırasında bulunan ve düzeltilen kusurlar: negatif üslerin ikinci türevi, kayan noktalı sayı olmayan üssün yuvarlanması, tek yuvarlamalı toplam, eksi sıfırın açısı. C kitaplığı için ilk seçilen 1 ulp varsayımını da bu koşu çürüttü (`tanh`). CI ise `log2` için aynı varsayımı Windows ve Python 3.11'de çürüttü (1,08 ulp); 2'ye çıkarıldı.
* **FPBench.** `python benchmarks/rounding_fpbench.py FPBench` (depo `408c85c`): 67 program, 53'ünde sınır var, 0 kusur. arXiv:1507.03331 çizelge II'deki 19 programın hepsinde sınır FPTaylor'ın yayımlanmış sınırından büyük değil. En uzun süren program 5,6 saniye.
* **Döngü.** Kepler denkleminin yirmi Newton adımı, `M` 0–3 ve `e` 0–0,5 için: sınır 4,8 · 10⁻¹⁶, görülen en büyük hata 2,7 · 10⁻¹⁶, 221 kutu, 1,8 saniye.
* Denenmedi: bugünkü FPTaylor, Satire ya da PRECiSA ile yan yana koşu; macOS ve Windows C kitaplıklarının doğruluğunun tam taraması (CI'daki test 400 noktaya bakar); bağımsız inceleme.

#### V-171 · Kodu formül olarak okumak (ADR-0050) · `verified in scope`

* **Okunan ile koşan aynı mı.** Okunan adımlar kayan noktalı sayılarla hesaplanıp işlevin kendi sonucuyla son bite kadar karşılaştırıldı. Test takımında 28 örnek işlev, bütün yollarıyla (dallar, döngüler, kapanışlar, veri sınıfları, anahtar sözcüklü çağrılar); NumPy'li yedi işlevde toplama sırası bilinmediği için on iki basamak. Dışarıda `fluids` 1.3.1: okunan ve yalnızca sayı alan 488 işlevin 481'i, 16.516 noktada aynı. Uncertis (`9797` işlev): karşılaştırılabilen 61 işlevin hepsi, 1.967 noktada aynı.
* **`fluids`'teki yedi fark** tanım kümesinin dışında: `try` içindeki hatanın yakalanması (3), sonucu kullanılmayan bir işlemin hata fırlatması (2), negatif sayının kesirli kuvveti (2). İlki yanıtta "taken for granted" satırı olarak yazıyor, ikincisi yazmıyor.
* **Kapsam.** Uncertis'in 9.384 açık işlevinden 3.882'si, hesap yapan 3.899 işlevinden 1.593'ü okunuyor. Kalanların çoğu uzunluğu bilinmeyen dizilerle çalışıyor. Bütün işlevler çökmeden geçildi.
* **Karşılaştırma.** Örnek projenin formülleri ders kitabındaki biçimleriyle: yörünge dönemi, ortalama hareket, konum, vis-viva, `r = a(1 - e cos E)`, beşinci Legendre polinomu. Hepsi kesin cebirle türetildi. Tek işareti, katsayısı ya da üssü değişen yakın formüllerin hepsi bir nokta ile çürütüldü.
* Denenmedi: başka birinin kodunda ve makalesinde kullanım; SciCoQA'nın uyuşmazlıkları (çoğu öğrenme kodunda ve formül değil); bağımsız inceleme.

#### V-172 · Kodu kuramdan türetmek ve tek zincir (ADR-0051) · `verified in scope`

* **Doğru ve yanlış işlevler.** Test takımında üç kuram ve yirmi beş kayıt: doğru formüller, bir katsayısı, üssü ya da işareti yanlış olanlar, dallananlar, veri sınıfı ve dizi döndürenler, yakınsayana kadar dönen bir çözücü. Her birinin yanıtı elle yazıldı. Dokuz işlev ayrıca kayan noktalı sayılarla çalıştırıldı: "follows" denenler varsayımların tuttuğu on iki noktada kuramla on iki basamak aynı, "does NOT follow" denenlerin hiçbiri değil.
* **Küçük değişiklikler.** Sekiz işlevin formülü tek tek yerlerinden değiştirildi (`+` yerine `-`, `*` yerine `/`, sabitin biri fazlası). 51 değişiklikten 43'ünde kod kuramdan ayrıldı ve bunu bir nokta gösterdi. Yedisi aynı değeri hesaplıyor (dalın eşiği, iterasyonun başlangıcı ve adım sayısı). Biri "karar verilemedi" yanıtını aldı: çözücüden artık kaydının söylediğinden başka bir şey istiyor.
* **Uncertis'in kodu**, deposu değiştirilmeden, dışarıda yazılan kuramlarla. `orbital_elements` altı parçasıyla ve dört yoluyla türetildi; dış merkezliği eksantriklik vektörünün boyundan hesaplayan kod, kuramdaki `e^2 = 1 + 2*En*H^2/mu^2` ile aynı çıktı, kuramın dışladığı iki yol da ölü olarak işaretlendi. Aynı işlevin geçici bir kopyasında 43 küçük değişiklik denendi: 22'sini bir nokta çürüttü, ikisi kararsız kaldı; kalan 19'un 11'i kuramda adı geçmeyen apoje değerlerinde, sekizi dalların eşiğindeydi. Roket denklemi, dikey yükselişin hızı ve yüksekliği, Euler denklemleri ve dönme enerjisi de türetildi. Yükseklikteki seri toplamı okunamıyor; onu hesaplayan yardımcı işlevin sözü tutuldu ve adı yazıldı.
* **Vis-viva.** Örnek projedeki `speed` yörünge enerjisini kullanıyor; kuram hızı konumun değişimi olarak tanımlıyor. İkisinin aynı olduğu Kepler denkleminden türetildi.
* **Aralıktan işaret.** Rastgele 1.500 toplamın bulunan işareti, rastgele noktalardaki değerleriyle hiç çelişmedi; aralık aritmetiği 20.000 rastgele çiftte sınandı. Var olan 944 kuram testi değişmeden geçti.
* **Zincir.** Düşme hesabı elle çözülen küçük çizgelerde sınandı: iki yollu sonuç, birbirini çağıran işlevler, iki adla kaydedilen aynı varsayım.
* Denenmedi: başka birinin projesinde; yüzlerce kaydı olan bir kuramda süre; bağımsız inceleme.

#### V-173 · Bir aralığın tamamı için iddia (ADR-0052) · `verified in scope`

* **Sınır tutuyor mu.** Dört işlev, ispatlanan kutunun 2.000 rastgele noktasında kayan noktalı sayılarla koşuldu ve otuz iki basamaktan uzun hesapla karşılaştırıldı: hata hiçbir noktada sınırı aşmadı. Göreli hataları izleyen yeni kuralla 20.000 rastgele program ve 160.728 nokta denendi; ne mutlak ne göreli sınır aşıldı. FPBench'in 67 programında sonuç V-170'teki gibi: 53'ünde sınır var, 0 kusur.
* **Küçük değişiklikler.** On ders kitabı formülünün kodu 60 yerinden tek tek değiştirildi. 55'inde bir karşı örnek bulundu, ikisi "gösterilemedi" yanıtını aldı. Kalan üçü kutunun dışında kalan bir eşiği değiştiriyor ve kutuda aynı değeri hesaplıyor. Aynı 57 değişikliği iki rastgele noktada koşan sıradan bir test de gördü; bu deney aralık ispatının hata yakalamada üstün olduğunu göstermez.
* **Gerçek kod.** Uncertis'in geçici bir kopyasında üç iddia gösterildi: özgül enerji, Tsiolkovsky denklemi ve dikey yükselişte hız. Tsiolkovsky işlevi yakın kütlelerde `log1p`, ötekilerde `log` kullanıyor; iki yol da türetildi ve göreli hata 7,3 · 10⁻¹⁶'nın altında çıktı (kütle oranı 1,0005 ile 5 arasında). İki kütlenin eşit olabildiği bir kutuda sonuç sıfıra indiği için göreli sınır bulunamıyor.
* **Kayıt fazlasını söyleyemiyor.** Testler şunları deniyor: kutudan geniş kapsam, adı yazılmayan varsayılan değer, başka bir işlev hakkında çalışma, sabiti başka dosyada değişen kod, sonradan bozulan ve başka biçimde yeniden yazılan kod, hata fırlatan girdi, formülün tanımsız olduğu nokta, dalın kenarı.
* **Süre.** Tek bir formülün yeniden ispatı bu makinede 0,05–1,2 saniye.
* Denenmedi: yazarından başka biri; yüzlerce böyle iddiası olan bir projede denetim süresi; bağımsız inceleme.

#### V-174 · Kuramlarda `pi` herhangi bir sayı sayılıyordu (ADR-0050) · `verified in scope`

* **Kusur.** `pi` bildirilmeden kullanılabilir olduğundan beri (V-171) cebir onu herhangi bir artı sayı sanıyordu. `S = pi*r^2` varken `S < 4*r^2` için `ykn theory` "does NOT follow" diyor, karşı örnek olarak da `pi` yerine 4 alıyordu. Türetilenler doğruydu; yanlış olan, `pi`'nin büyüklüğüne bağlı doğru sonuçların reddedilmesiydi.
* **Düzeltme.** `pi` artık sayının kendisi. Örnekler `pi`'nin kesirleriyle kesin hesaplanıyor: `pi` tam katsayılı hiçbir polinomun kökü olmadığı için (Lindemann, 1882) böyle bir ifadenin sıfır olup olmadığı kesin bilinir, işareti de yeterince basamakla çıkar. Türetim `3.14159265358979 < pi < 3.14159265358980` bilgisini kullanıyor ve kullandığını yazıyor. `sqrt(2)` gibi köklerin büyüklüğü de böyle biliniyor. `pi` adını başka bir büyüklüğe vermek artık hata.
* **Rastgele sınama.** Daire ve küre hakkında 600 rastgele ifade, mpmath ile altmış basamakta hesaplanan doğrularıyla karşılaştırıldı. Eski sürüm 188 doğru ifadeyi reddediyordu; yenisi 600'ünün hepsinde doğru yanıtı verdi.
* **Başka yanıt değişmedi.** Depodaki 20 kuram dosyasının yanıtları düzeltmeden önceki ile harfi harfine aynı.
* **Süre.** Karşı örnek araması tam sayılarla hesaplıyor ve denklemlerden çıkanı saklıyor. Örnek projenin kuramı 8,3–8,4 yerine 5,4–6,1 saniye işlemci süresi alıyor (yük altında, sırayla ikişer koşu); öteki kuramlarda belirgin bir fark yok.
* Bilinmeyen: `exp(1)` ve `sin(1)` gibi değerlerin büyüklüğü. Onlara bağlı sonuçlar "open" kalır, reddedilmez.

#### V-175 · Ajan, düzenleyici ve GitHub bağlantıları (ADR-0053) · `verified in scope`

* **Başkalarının istemcileriyle.** `mcp` 2.4.1'in istemcisi `ykn mcp`'ye hem el sıkışmasız 2026-07-28 sürümüyle hem de el sıkışmalı eski sürümle bağlandı; araçları listeledi, sordu ve yanlış argümana düzeltilebilir bir yanıt aldı. `pygls` 3.0.0'ın istemcisi `ykn lsp`'den işlev notlarını, formülü ve yazılmakta olan bir kuramın yanlışını aldı. CI'da bu üç test atlanırsa iş düşüyor.
* **Araçlar yalnızca okuyor.** On aracın hepsi örnek projede çağrıldı; sonrasında projenin hiçbir dosyası bayt bayt değişmemişti ve kullanıcının önbellek dizini boş kaldı. Proje dışındaki dosya, seçenek kılığındaki ad ve yanlış türde argüman geri çevrildi.
* **Bozuk ileti.** JSON olmayan, çok uzun, çok iç içe ve yarım kalan iletiler hata yanıtı alıyor, arkadan gelen ileti yine okunuyor. Araç çalışırken gelen `ping` hemen yanıtlanıyor; geri çekilen istek hiç koşmuyor.
* **Düzenleyici.** Testler sırasında bulunan ve düzeltilen kusur: kaydedilen dosyalara bakış, o sırada yazılmakta olan yanlışın işaretini siliyordu. Örnek projede iddialar bir saniyeden kısa sürede görünüyor. Kuramın denetimi ilk bakışta yaklaşık 10 saniye, sonrakilerde 0,02 saniye sürüyor; koddaki bir değişiklikten sonra 1–2 saniye.
* **Kaçış.** Biçim, HTML, satır sonu ve `::error::` içeren iddia cümleleri özet sayfasında, notta ve rozette düz metin kalıyor.
* **Eylem.** Betiği burada iki kez koşuldu: örnek projede çıkış 0 ve "2 shown, 1 not yet", formülü bozulunca çıkış 1 ve işlevin satırında hata. CI'daki `action` işi aynı ikisini `uses: ./` ile deniyor.
* Denenmedi: gerçek bir ajanın bu araçlarla daha doğru çalışıp çalışmadığı; Neovim, Helix ve VS Code'un kendisi; shields.io'nun `.json` rozetini çizmesi; bağımsız inceleme.

#### V-176 · Diziler NumPy'deki gibi okunmuyordu (ADR-0050) · `verified in scope`

* **Kusur.** `ykn read` ile kodu formül olarak okumaya başladığımızdan beri (V-171, 26 Aralık) dizilerde üç şey yanlıştı. Bir dizinin parçası kopya sayılıyordu; oysa `y = x[1:]; y[0] = 5` satırları `x`'i de değiştirir. Tam sayılardan yapılmış dizi kesirli sayı tutabiliyor sanılıyordu. `axis=1`, `dtype=int`, `k=1` gibi seçenekler sessizce geçiliyordu. `np.inner`, `np.vdot`, `np.cross` ve `np.prod` matrislerde yanlış okunuyordu.
* **Ne kadar yanlıştı.** NumPy'nin bu davranışlarını tek tek deneyen 73 küçük işlevden 23'ünün formülü yanlış çıktı. Rastgele üretilen 4.000 dizi programında eski sürüm 486'sını doğru, 135'ini yanlış okudu; kalanını okumadı.
* **Düzeltmeden sonra.** Aynı 4.000 programın 3.549'u okundu ve NumPy 2.5.5 ile aynı sayıyı verdi; hiçbiri yanlış çıkmadı. 349'u nedeni yazılarak geri çevrildi, 102'sinin bir parçası okunmadı. NumPy'nin bir davranışını gösteren 160 örnek işlev ve altı tohumla 360 rastgele program artık test takımında; CI'da NumPy'li iş bunları atlayamıyor.
* **Kimi etkiliyor.** Uncertis'in 9.380 açık işlevinden sekizinin yanıtı değişti (23'ünün de yalnızca okunmama nedeni). Üçü artık okunmuyor: ikisi biçimi bilinmeyen `@` çarpımını sayı çarpımı, biri `np.any(dizi)`'yi tek bir sayı sanıyordu. Yalnızca sayılarla çalışan işlevlerin formülü aynı kaldı. Örnek projede ve depodaki kuramlarda dizi yok, yanıtları değişmedi.
* **Neden daha önce görülmedi.** V-171'deki karşılaştırma dış projelerde yalnızca sayı alan işlevlere bakıyordu; test takımındaki dizi örnekleri de dizinin parçasını değiştirmiyordu.
* Denenmedi: `float32` ve karmaşık diziler (okunmuyor); üçten çok boyutlu diziler; bağımsız inceleme.

#### V-177 · Türetilen sonuca "is not shown" deniyordu (ADR-0051) · `verified in scope`

* **Kusur.** `ykn why`, `ykn impact` ve ajan araçları, bir sonucu aramadan önce onu altmış basamaklı sayılarla sınıyor. İki taraf bir noktada ayrılırsa sonuç türetilemez sayılıyor ve arama yapılmıyor. `E' = 0` gibi bir sonuçta sol taraf, birbirini götüren terimlerin toplamıdır. Yuvarlama bundan 10⁻⁵⁸ gibi bir şey bırakıyordu. Sağ taraf 0 olduğu için bu kalıntı da "bütünüyle farklı" sayılıyordu.
* **Ne kadar yanlıştı.** Depodaki ve Uncertis için yazılmış kuramların türetilen 65 sonucundan 11'i "is not shown" yanıtını alıyordu. `ykn theory` komutları bu ön sınamayı kullanmıyor; onlar baştan beri doğru yanıt veriyordu. Kusur bir şeyi yalnızca eksik gösterdi: gösterilmeyen hiçbir sonuç gösterilmiş sayılmadı.
* **Düzeltme.** Terimleri basamakların üçte ikisinde birbirini götüren toplamın değeri artık 0. Sayılar bir sonucu reddetmeden önce de aynı nokta 120 basamakla yeniden hesaplanıyor. Gerçek bir fark iki hesapta aynı kalır, yuvarlama kalıntısı küçülür. Aynı 65 sonucun hiçbiri artık reddedilmiyor.
* **Yeni testler.** Örnek kuramlardaki her sonuç bütün varsayımlarla ve yeten her varsayım kümesiyle sınanıyor. 5 ile 70 arasında basamağın birbirini götürdüğü on bir kuramda doğru sonuç reddedilmiyor; yanlış sonuç, altmış basamağın 38'i gidince bile reddediliyor. Düzeltme geri alınınca testler üç kuramda düşüyor.
* **İkinci kusur: `ykn impact` her çalıştırmada aynı yanıtı vermiyordu.** Bir işlevin yanındaki "calls …" notu ve JSON listesinin sırası, Python'ın kümeleri o çalıştırmada nasıl sıraladığına bağlıydı. Düşenlerin kendisi hep aynıydı. Sıra artık belli ve eksilen her şey yazılıyor. Örnek projede ve yedi örnek kuramda 60 komut üç ayrı sırayla çalıştırıldı; yanıtlar aynı çıktı.
* **Neden daha önce görülmedi.** Zincirin testleri `why` yanıtını, değişmeyen büyüklüğü olmayan kuramlarda denetliyordu. Çıktının her çalıştırmada aynı olduğuna bakan test yoktu.

#### V-178 · Kuramlarda vektörler ve alanlar (ADR-0054) · `verified in scope`

* **Operatörler, ayrı bir aritmetikle.** Testte her alan `x`, `y`, `z`, `t`'nin rastgele bir polinomudur; türevleri ve `div`, `curl`, `along` gibi operatörleri test kendi tanımıyla hesaplar. Düzlemde ve uzayda 520 rastgele formülün bütün bileşenleri kuram katmanının okuduğuyla aynı sayıyı verdi.
* **Özdeşlikler.** Ders kitaplarındaki 32 vektör özdeşliği tanımlardan türetildi. Her birinin bir yeri bozulmuş hâlinden türeyen olmadı.
* **Örnekler.** Beş yeni kuramda 17 sonuç var. Her birinin dayandığı varsayım kümeleri teste elle yazıldı ve aynen çıktı. Başka seçeneklerle nelerin düştüğü de öyle: Maxwell'in terimi olmayınca dört sonucun hepsi, basık gezegende uydunun üç sonucu.
* **SymPy ile, YKN kullanılmadan.** Denklemlerin kesin çözümleri kuruldu: potansiyelden türetilen bir elektromanyetik alan, Arnold-Beltrami-Childress akışı ve onun sürüklenen hâli, iki düzlem dalganın toplamı, tek soliton ve KdV'nin kesirli bir çözümü. Örneklerin varsayımları ve sonuçlarından 31 eşitlik bunlarda tuttu. Basık gezegenin ivmesi potansiyelin gradyanıyla, açısal momentumun değişimi de `r × a` ile aynı çıktı.
* **Rastgele denklemler.** `u' = F(u, u_x, u_xx)` biçiminde 40 denklemden, testin kendi hesabıyla çıkan sonuçlar türetildi; bir terimi değiştirilenler sayılarla çürütüldü.
* **Kaybolmayan yoğunluklar.** KdV, değiştirilmiş KdV, Burgers, ısı ve üç denklem daha: bulunan yoğunluklar bilinenlerin sayısı kadar ve onlarla aynı uzayı geriyor. Her yoğunluk ve akışı testte ayrıca türevi alınarak denetlendi, hiçbirinin diverjans olmadığı Euler-Lagrange türeviyle gösterildi. İlk sürüm değiştirilmiş KdV'nin üçüncü yoğunluğunu kaçırıyordu, çünkü akışı bir derece eksik arıyordu; düzeltildi.
* **Lean.** `formal/Theories.lean` 40 teorem oldu (önce 13); Lean 4.33.1 hepsini kabul etti. Vektör sonucunda her bileşen bir teoremdir.
* **Diziler ve vektörler.** NumPy kullanan 11 işlev bir vektör kuramına bağlandı, üçü bilerek yanlış. Yanlış bileşenler tek tek bulundu. İşlevler NumPy 2.5.5 ile on iki noktada çalıştırıldı ve kararla uyuştu.
* **Eski kuramlar.** Yirmi kuram ve üç bağlı örnek için `check` ve `needs` yanıtlarının 89'u, `laws`, `constant`, `groups` ve `missing` yanıtlarının 155'i önceki sürümle karşılaştırıldı; bir satırın girintisi dışında aynı. Yedi örnek kuramın sayfalarında üç şey değişti: bir biçim satırı, sarkaç sayfasındaki bir cümle ve satırlara bölünen uzun bir formül.
* Denenmedi: başka birinin kuramı; ızgarada çalışan kod; bağımsız inceleme. Sayfalara yalnızca Chrome'da, 1100 ve 390 piksel genişlikte bakıldı.

#### V-179 · Vektörler `ykn read`'de ve bulunan beş kusur (ADR-0050, ADR-0052) · `verified in scope`

* **Yazılan satır koddakiyle aynı mı.** Test, `a`, `b` ve `k`'den rastgele 60 vektör formülü kuruyor: toplam, `dot`, `cross`, `norm`, bir sayıyla çarpma ve bölme. Aynı formülün NumPy kodu okunuyor; `ykn read`'in yazdığı satırlar testin kendi aritmetiğiyle hesaplanıp kodun değeriyle dokuz basamakta karşılaştırılıyor. Hepsi tuttu. Geriye doğru, 260 rastgele formülün hepsi koddan kesin cebirle türetildi; binde bir kaydırılanların hepsi bir nokta ve iki değerle çürütüldü.
* **NumPy ile.** Örneklerdeki 17 işlev (iki cisim ivmesi, basık gezegen, altı sayılık hareket denklemi, açısal momentum, eksantriklik vektörü, sürüklenme) NumPy 2.5.5 ile 40 noktada koşuldu; okunan adımlardan en büyük göreli fark 8,5 · 10⁻¹⁶.
* **Ders kitabı.** NumPy ile sayı sayı yazılmış basık gezegen ivmesi, kitaptaki tek satırlık vektör formülüyle aynı çıktı. Formüldeki 2 katsayısı 1 yapılınca yalnızca üçüncü sayının yanlış olduğu söylendi.
* **Uncertis.** Deponun 9.797 işlevi eski ve yeni sürümle okundu: 9.737'si harfi harfine aynı, 41'inde yalnızca bir sonucun adı değişti (`m1_2` yerine `m1`), 17'sinde okunmama nedeni daha açık yazıyor. İkisi eskiden çöküyordu. Değeri değişen işlev yok. Uzunluğu bilinmeyen dizileri üç sayılık varsayınca 247 işlev okundu, 33'ü vektörle daha kısa yazıldı; `semi_major_axis_gradient` için `r = norm(position)` ve `2*a*a*position/r^3` gibi. Depoya yazılmadı.
* **Bulunan ve düzeltilen kusurlar.** Hiçbirini bir kullanıcı bildirmedi; vektörler eklenirken bulundular.
    - *Doğru formül çürütülüyordu* (26 Aralık'tan beri). Bir yanı 0 olan eşitlikte, birbirini götüren terimlerden kalan 10⁻⁵⁴ fark sayılıyordu: `T^2*mu - 4*pi^2*a^3 = 0` için "not the same". `prove_formula` bunu karşı örnek diye kaydediyordu. Artık fark ancak iki kat basamakta da duruyorsa sayılıyor. V-177'deki kusurun aynısı; orada yalnızca kuram zinciri düzeltilmişti.
    - *Dürüst kayıt suçlanıyordu* (26 Aralık'tan beri). Kod değişince eski `prove_formula` kaydı bugünün kaynağıyla yargılanıyor ve "recorded pass, but its formula study is not_verified" hatası alıyordu. Artık kayıt yalnızca bayat. Kod değişmeden yanlış söyleyen kayıt hâlâ hata.
    - *Hata verecek kod formül sayılıyordu* (26 Aralık'tan beri). `math.sqrt(a)`, `math.pow` ve `math.atan2` bir dizi alınca Python `TypeError` verir; okuyucu eleman eleman formül yazıyordu.
    - *Hata dökümü, binlerce terimde* (26 Aralık'tan beri). Çok derin bir toplamı yazarken özyineleme sınırı aşılıyordu. Uncertis'in iki işlevinde görüldü. Artık formül yerine parça sayısı yazıyor; sayılarla karşılaştırma ve yuvarlama sınırı çalışmaya devam ediyor.
    - *Hata dökümü, vektör işlemlerinde* (V-178'in gönderildiği birkaç saat). `--is "T = norm(a)"` ve `d(a, x)` `KeyError` ile bitiyordu.
* Denenmedi: başka birinin kodunda ve makalesinde kullanım; matrisler; üçten uzun vektörler; bağımsız inceleme.

#### V-180 · Okuyucu yayımlanmış altı pakette ve bulunan kusurlar (ADR-0050, ADR-0049) · `verified in scope`

* **Nasıl sınandı.** [`benchmarks/reading_packages.py`](benchmarks/reading_packages.py) altı paketin her modülündeki dışarıya açık işlevleri okuyor: `fluids` 1.3.1, `ht` 1.2.0, `chemicals` 1.5.2, `hapsira` 0.18.0 (yalnızca `core`), `skyfield` 1.55, `filterpy` 2.0.0. Sonra her birini kendi belgesindeki ilk örneğin girdileriyle ve bunların 29 değişiğiyle, örneği yoksa otuz rastgele girdiyle çalıştırıyor. Okunan formül aynı girdiler için altmış basamakla hesaplanıyor. İki sayı büyüğünün 10⁻⁹'undan az ayrılıyorsa aynı sayılıyor.
* **Sonuç.** 1.360 işlev 39.383 noktada aynı sayıyı verdi. 700 işlev okunmadı, 189'u okundu ama karşılaştırılacak bir sayı çıkmadı, biri yirmi saniyede bitmedi. 500 işlevin modülü bu ortamda içe aktarılamadı.
* **Ayrı çıkan üç işlev.** `time_v_terminal_Stokes` ile `Zabransky_quasi_polynomial` için okunan adımlar kayan noktalı sayılarla yürütülünce işlevin verdiği sayının aynısı çıkıyor; basamakları birbirini götüren terimler kaybettiriyor. `iapws95_d2Ar_ddelta2_delta_1` taşan üsteli kırpıyor. Okuyucu bunu "nothing is raised in the try at line 132" diye yazıyor.
* **Bulunan ve düzeltilen kusurlar.** Hepsi 26 Aralık'tan beri vardı (V-171), hiçbirini bir kullanıcı bildirmedi.
    - *Her girdiyi reddediyor sanılan işlevler.* Girdi kayan noktalı sayı sayıldığı için `if not isinstance(n, int): raise TypeError` satırında okuma bitiyor, yanıt "raises TypeError" oluyordu. Uncertis'in 9.797 işlevinden 2.263'ü yalnızca hata veriyor görünüyordu. Bunların şimdi 69'u öyle; çoğunun varsayılan değerleri birbirini tutmuyor (`lower=None, upper=None` gibi). 530'unda formül, 1.664'ünde okunmama nedeni yazıyor.
    - *Sessizce seçilen yollar.* Girdi bir metne, işleve, türe, `True`'ya, numaralandırma üyesine ya da sözlük anahtarına eşit mi diye sorulunca yanıt hep "hayır" idi. Uncertis'te 71 işlevin formülü böyle, kimsenin seçmediği bir yoldan geliyordu. Varsayılan değeri bir sabitin adı olan işlevler de (`edition=TENTH`) yanlış yoldan okunuyordu; bu, `fluids`'in kendi örnekleriyle ayrı düşünce görüldü.
    - *Nesneler.* `a + b`, sınıf `__add__` tanımlasa da sayı toplamı gibi okunuyordu. Veri sınıfının `len` ve `a[0]` yanıtı alan sırasından geliyordu.
    - *Değişen ve tükenen şeyler.* Modülün sonradan doldurulan listesi boş, ikinci kez dolaşılan `zip` dolu, liste ile demet eşit sayılıyordu.
    - *Söylenmeyenler.* `--with foo=3` işlevin öyle bir girdisi olmasa da kabul ediliyordu. Okuyucunun önerdiği `--with self.kind=uniform` işe yaramıyordu. Hata satırı başka bir dosyadaysa dosyanın adı yazmıyordu. Gövdesiz bir yöntem (`Protocol`) `None` döndürüyor sayılıyordu.
* **Uncertis.** Son sürümle 9.797 işlevin 2.995'inde formül, 6.731'inde okunmama nedeni, 71'inde yalnızca hata var. İki sürümün de formül verdiği işlevlerin 2.439'u, girdilere adlarına bağlı sayılar verilerek karşılaştırıldı: 2.435'inin sonuçları aynı, dördünde yeni sürüm bir çağrının daha içine giriyor ya da onu adıyla bırakıyor. Depoya yazılmadı.
* **Testler.** `test_reading_kinds.py`, `test_reading_choices.py`, `test_reading_objects.py` ve `test_changes.py`: her seçenek, her işleç ve her tür sorusu Python'da da çalıştırılıyor, okunan yolun sayısı son bitine kadar aynı çıkıyor.
* **Yuvarlama.** `asinh`, `acosh` ve `atanh` eklendi. Tam sayılarla hesaplanan 12.000 değer `mpmath` ile karşılaştırıldı; en büyük hata söz verilenin 0,00064'ü. Bu makinenin kitaplığı (GNU 2.39) 60.000 noktada en çok 1,97 ulp şaştı; kabul edilen sınırlar 2,5 ile 3,5 arasında.
* **`sinh` ve GNU 2.44.** Doğruluk raporuna göre bu sürümde `sinh` tek bir girdide 10¹⁹ ulp'ten fazla şaşıyor. ADR-0049'daki kabul orada tutmuyordu. YKN artık o girdiyi hesaplayıp bakıyor ve yanlış çıkarsa sınır vermiyor. 2.44'lü bir makinede denenmedi; test, bozuk bir kitaplığı taklit ediyor.
* **Neden daha önce görülmedi.** Eski karşılaştırmalar sayı alan işlevleri seçiyordu. Yalnızca hata verdiği okunan işlev de "karşılaştırılamadı" diye sayılıyordu; oysa 2.263 tanesi sorulmaya değerdi.
* Denenmedi: başka bir modülün değiştirdiği listeler; `__iadd__` ve üstsınıf (`metaclass`) kullanan sınıflar; bağımsız inceleme.

#### V-181 · Toplam ve kat kuralları, birbirinin üstüne kurulan sonuçlar (ADR-0045, ADR-0046) · `verified in scope`

* **Kurallar doğru mu.** Okuyucunun `exp`, `sin` ve `cos` için kullandığı her olgu rastgele kurulan açılarla sayılara konup denetlendi. Dokuz kısaltmanın (`sinh`, `log2`, `abs` …) değeri Python'daki işlevle aynı çıktı.
* **Özdeşlikler.** Kitaplardaki 26 özdeşlik türetildi: `cosh(asinh(x)) = sqrt(1 + x^2)`, `tan(x/2) = sin(x)/(1 + cos(x))`, `atanh(z)' = z'/(1 - z^2)` gibi. Bir yeri bozulmuş 11 özdeşlikten türeyen olmadı.
* **Yeni örnek.** [Gezegenin yanından geçen uzay aracı](examples/theories/flyby.theory.toml): hiperbolün denkleminden ve Kepler denkleminden uzaklık, vis-viva yasası ve alanlar yasası çıkıyor. İkincisi yalnızca varsayımlardan türetilemiyor; önce türetilen uzaklık üzerinden (`by way of radius`) çıkıyor.
* **Kusur: "there is no derivation" fazla kesin söyleniyordu** (25 Aralık'tan beri). Bu yanıt, varsayımların tuttuğu rastgele bir noktada sonuç bozuluyorsa veriliyor. Noktanın, bilinen işaretleri (`1 - e > 0`, bir kökün artı olması) tuttuğuna bakılmıyordu. Yakın geçişin hız yasası için araç "türetim yok" diyordu. Artık işaretler de denetleniyor; emin olunmayan yerde yanıt "open".
* **Eski kuramlar.** On iki örnek, bağlı örnek proje ve Uncertis için yazılmış on iki kuramda 132 soru eski ve yeni sürüme soruldu. İkisinin yazımı değişti, yanıtların hepsi aynı.
* **Hız.** Aynı 132 soru 106 saniye yerine 98 saniye sürdü. Örnek projenin `ykn theory check` yanıtı 9,2 saniyeden 5,6 saniyeye indi: örneğin olamayacağı yerde artık örnek sayı aranmıyor.
* **Lean.** `formal/Theories.lean` 43 teorem oldu (önce 40); Lean 4.33.1 hepsini uyarısız kabul etti. Yüz terimli bir özdeşlik için adım sınırı yirmi katına çıkarıldı.
* Denenmedi: başka birinin kuramı; `asinh(sinh(x)) = x` gibi türetilmeyen özdeşliklerin listesi çıkarılmadı; bağımsız inceleme.

#### V-182 · `log1p` ile bitmeyen komut (ADR-0049) · `implemented`

* **Kusur.** `ykn.rounding.functions` logaritmayı bir seriyle hesaplıyor ve sayının sıfırdan büyük olduğuna bakmıyordu. `log1p(-3)` için seri ıraksıyor, döngü hiç bitmiyordu. 26 Aralık'ta yazıldı (V-170); hiçbir kullanıcı bildirmedi. `chemicals` paketinin `COSTALD_compressed` işlevi okunurken görüldü.
* **Etkisi.** `math.log1p(x)` döndüren bir işlevde `ykn read f --is "f = log(1+x) + 1"` yirmi saniyede bitmedi ve durduruldu; düzeltmeden sonra 0,2 saniyede ayrıldıkları noktayı yazıyor. Verilmiş yanlış bir yanıt yok: komut ya doğru yanıtı veriyordu ya da hiç bitmiyordu.
* **Aynı yerde bulunan üç şey.** `log(0)` eksi sonsuz, `0`'ın eksi üssü artı sonsuz ya da 0, çok küçük bir sayının `acosh`'u sayının kendisi çıkıyordu. Python bu üçünde hata verir; artık burada da değer yok. Negatif bir sayının tam sayı olan ama girdiden gelen üssü (`(-2.0)**3.0`) de artık hesaplanıyor.
* **Testler.** `test_rounding_functions.py` ve `test_reading_compare.py`: tanımsız her nokta için aynı işlevin Python'da da hata verdiği denetleniyor. On sekiz işlev ±10⁻³⁹⁰ ile ±10³⁹⁰ arasındaki yirmi beş sayıda ayrıca denendi; bitmeyen kalmadı.

#### V-183 · Sayılarla ilgili üç kusur ve `--is`'in aldığı yazım (ADR-0050, ADR-0052) · `verified in scope`

* **Kusur: doğru formül "aynı değil" çıkabiliyordu** (26 Aralık'tan beri). Terimleri birbirini götüren bir hesap, değeri yüz yirmi basamakta bile 0 bulabilir: `x*y = 1520` iken `1 - tanh(x*y)` 10⁻¹³²⁰ kadardır. `1 - tanh(x*y)` döndüren işlev `2/(exp(2*x*y) + 1)` ile karşılaştırılınca yayımlanmış sürüm "at x = -89.4, y = -17: the code gives 0, the formula 1.65776437513e-132" diyordu. İki formül aynıdır. `prove_formula` da aynı karşı örneği kaydediyordu.
    - Fark artık, hesapta geçen en büyük sayıya göre gereken basamakla yeniden hesaplanıyor; 1.500 basamak yetmezse o nokta atlanıyor. `ykn theory` bundan etkilenmiyordu: aynı soruya orada karşı örnek gösterilmiyor.
    - Bu yanıtta bir değer 0 ya da çok küçüktür. **"Not the same" altında böyle bir değer gördüyseniz yeniden sorun; `prove_formula` testini yeniden koşun.**
* **Kusur: verilen kesir, yazılan sayı değildi** (26 Aralık'tan beri). `ykn read f --with e=0.1` 0,1'e en yakın kayan noktalı sayıyı alıyor, formülde `3602879701896397/36028797018963968` yazıyordu. `--is` içinde `0.1` geçiyorsa yanıt "not the same" oluyor ve yanında birbirinin aynı iki sayı duruyordu. `prove_formula(given={"e": 0.1})` hiç çalışmıyordu ("'0.1' is used as a number"). Artık ikisi de onda bir.
* **Kusur: birbirinden çok uzak iki değer komutu hata dökümüyle bitiriyordu** (26 Aralık'tan beri). `exp(exp(x))` ile `exp(-exp(x))`, `x = 14,004`'te 10^524377 ve 10^-524378 kadardır; oranları hesapta kullanılan en büyük sayıyı aşar. `ykn read k --where "x > 14" --where "x < 14.4" --is "k = exp(-exp(x))"` yanıt vermeden bitiyordu. Aynı taşma önce `ykn docs`'ta, `chemicals` paketine hata konurken görüldü, sonra yayımlanmış komutta yinelendi. Artık iki değer yazıyor.
* **Yuvarlanmış sayı artık adıyla söyleniyor.** Kod `0.017453292519943295` derken formül `pi/180` diyorsa ikisi gerçekten farklıdır. Yanıt şimdi farkın göründüğü kadar basamak yazıyor ve ekliyor: "they agree to 17 digits: a rounded number in one of the two would explain that". `fluids` paketinde 150/127 yerine kırk basamaklı bir sayı kullanan işlev böyle bulundu.
* **Yeni yazım.** `Nu = 0.023*Re^0.8*Pr^0.3`, `T = 2 pi sqrt(a^3/mu)`, `T = 2\pi\sqrt{\frac{a^3}{\mu}}`, `erf` ve `gamma` içeren formüller. Beklenen yanıtlar teste elle yazıldı; her birinin bir yeri değiştirilmiş hâli de var ve o "differs" çıkıyor. İspat isteyen komutlar bu yazımları reddediyor, bu da sınanıyor.
* Denenmedi: 1.500 basamağın yetmediği gerçek bir işlev; bağımsız inceleme.

#### V-184 · Uzunluğu yazılmamış listeler, olasılık işlevleri, kapanan karşılaştırmalar (ADR-0050, ADR-0049) · `verified in scope`

* **Uncertis'te.** 9.797 işlevin 4.684'ünden formül çıkıyor; V-180'deki sürümde 2.995'ti. Fark çoğunlukla listelerden geliyor: 1.616 işlev kısa bir uzunluk denenince okundu, 1.509'u üç sayıyla. 4.806 işlev hâlâ okunmuyor ve nedeni yazıyor, 305'i denenen her uzunlukta hata veriyor, ikisi bir dakikada bitmedi. Depoya yazılmadı.
* **Çalışan kodla.** Yeni okunan 1.615 işlevin 616'sı doğrudan çağrılabiliyor (ötekiler yöntem). Her biri on iki rastgele girdiyle çağrıldı: 294'ü 3.409 noktada okunan formülle aynı sayıyı verdi, 321'inde iki yanın da değeri olan girdi bulunamadı. Biri (`linear_gaussian_evsi`) tek noktada binde bir ayrıldı; sonuç orada 8,7·10⁻¹⁴, yani birbirini götüren sayılardan kalan yuvarlama.
* **Yayımlanmış paketlerde.** `benchmarks/reading_packages.py` bu sürümle yinelendi: 1.402 işlev 40.691 noktada aynı sayıyı verdi (V-180'de 1.360 ve 39.383), 670'i okunmuyor (700'dü). Ayrılan üç işlev V-180'dekilerle aynı.
* **Örneklerde.** `test_reading_lengths.py`: örnek işlevler çağrılıyor, okunan formül aynı sayıyı veriyor. Uzunluğun sessizce seçilmediği, söylenen uzunluğa dokunulmadığı, liste ile dizinin ayrıldığı yerde bunun yazıldığı da sınanıyor.
* **`erf`, `erfc`, `gamma`, `lgamma`, `cbrt`.** Altmış basamaklık değerler `mpmath` ile karşılaştırıldı (`test_reading_special.py`). Yuvarlama sınırı verilmiyor, çünkü C kitaplığının bu işlevlerdeki doğruluğu ölçülmedi.
* **Kapanan karşılaştırmalar.** `x < 0.5` tuttuktan sonra `x <= 1` artık yeni yol açmıyor. Uncertis'te 25 işlevden, hiçbir girdinin gidemeyeceği 69 yol kalktı. Formülü değişen işlev olmadı.
* **Kusur: başka yolun adı.** Aynı hesap iki yolda geçiyor ve kod ona yalnızca birinde ad veriyorsa `ykn read` ötekinde de o adı yazıyordu (26 Aralık'tan beri). Sayılar ve karşılaştırmalar bundan etkilenmiyordu. Adlar artık yola ait (`test_a_name_belongs_to_the_way_that_has_it`).
* **Denenirken bulunan ve gönderilmeden düzeltilenler.** Uzunluk tahmini bir ara 157 işlevin formülünü götürüyordu; artık tahmin tutmazsa uzunluksuz okumaya dönülüyor. Bir uzunlukta okunmayan, ötekinde yalnızca hata veren işlev için yanıt "raises" idi; artık okunmama nedeni.
* **Hız.** Bir işlevin gövdesi her çağrıda yeniden taranıyordu. Bir kez taranınca Uncertis'in en yavaş işlevlerinden biri 127 saniye yerine 51 saniyede okundu.
* Denenmedi: her uzunluk için geçerli formül; NumPy dizisi bekleyen bir kitaplığın listeyle çağrılması; bağımsız inceleme.

#### V-185 · Açıklamadaki formül ile kod: `ykn docs` (ADR-0055) · `verified in scope`

* **Örnekler.** `tests/fixtures/reading/src/samples/said.py`'de 96 işlevin yanıtı elle yazıldı (`test_docstring_check.py`). Farklı denenlerin sekizinde yanıttaki iki değer, çalıştırılan işlevle ve testte ayrıca yazılmış formülle karşılaştırılıyor.
* **Formüle konan hatalar.** Tutan her örneğin formülüne sırayla tek bir hata konuyor: bir rakam, bir işaret, ters çevrilmiş bir kesir, başka bir işlev. 127 denemenin hiçbirinden "aynı" çıkmıyor.
* **Yayımlanmış altı paket** (`benchmarks/docs_packages.py`; fluids 1.3.1, ht 1.2.0, chemicals 1.5.2, hapsira 0.18.0, skyfield 1.55, filterpy 2.0.0). Paketlerin kodu çalıştırılmadı.

  | Paket | Formülü olan işlev | Aynı | Sabitin eksik basamakları kadar fark | Başka birimde | Kısmen | Farklı | Karşılaştırılamadı | Kodu okunamadı |
  |---|---|---|---|---|---|---|---|---|
  | fluids | 459 | 278 | 11 | 14 | 38 | 9 | 79 | 30 |
  | ht | 195 | 117 | 0 | 5 | 26 | 3 | 28 | 16 |
  | chemicals | 397 | 103 | 1 | 23 | 27 | 10 | 185 | 48 |
  | hapsira | 34 | 9 | 0 | 0 | 3 | 0 | 12 | 10 |
  | skyfield | 2 | 0 | 0 | 0 | 0 | 0 | 1 | 1 |
  | filterpy | 10 | 1 | 0 | 0 | 0 | 0 | 6 | 3 |
  | Toplam | 1.097 | 508 | 12 | 42 | 94 | 22 | 311 | 108 |

  Bir işlevin formüllerinden birinin tutması "aynı" saymaya yetmiyor: tuttuğu yollar, dayandığı büyüklükler ve denenmeyen çağrılar yanıtta duruyor.
* **"Farklı" denen yirmi iki işleve tek tek bakıldı.** Hepsinde formül ile kod gerçekten ayrı. Hangisinin doğru olduğu kaynaklarına bakılmadan bilinmez; bakılmadı ve paketlerin yazarlarına bildirilmedi.

  | İşlev | Açıklamada | Kodda |
  |---|---|---|
  | `fluids` `Cv_to_K` | 1,56 | 1,156 |
  | `fluids` `Brauer` | 3 | 3,1 |
  | `fluids` `K_globe_valve_Crane`, `K_angle_valve_Crane`, `K_lift_check_valve_Crane` | `0,5(1−β²) + (1−β²)²` | aynı terim `β` ile çarpılı; ilk ikisinde `0,5(1−β)²` |
  | `fluids` `one_phase_dP_acceleration` | `0,5(ρₒvₒ² − ρᵢvᵢ²)` | `0,5ρ(vₒ² − vᵢ²)`, ρ ikisinin ortalaması; yaklaşık iki katı |
  | `fluids` `Q_weir_rectangular_full_Kindsvater_Carter` | 0,0832 ve `h + 0,00125` | 0,075, `h + 0,001` ve `b − 0,001` |
  | `fluids` `SA_ellipsoidal_head` | bütün yüzey | yarısı; açıklama bunu sözle söylüyor |
  | `fluids` `Reynolds_factor` | en çok 1 | sınır yok |
  | `ht` `Nu_cylinder_Whitaker` | `Pr^0,4` | `Pr^0,3` |
  | `ht` `turbulent_Sandall` | `f/8` | `√(f/8)` |
  | `ht` `Lehrer` | kesit `(π/4)(D_jacket² − D_tank²)` | `H·δ` |
  | `chemicals` `Meissner` | 2,08 | 20,8 |
  | `chemicals` `vibration_frequency_cm_to_characteristic_temperature` | `frequency` yok | var |
  | `chemicals` `Miqueu` | 0,487 | 0,25 |
  | `chemicals` `sigma_Flynn` | üs 5/4 | üs 6/5 |
  | `chemicals` `radius_of_gyration` | `MW` kg/mol olarak | g/mol olarak |
  | `chemicals` `BVirial_Abbott` | `0,083 + 0,422/T_r^1,6` | `0,083 − 0,422/T_r^1,6` |
  | `chemicals` `BVirial_Tsonopoulos` ve `…_extended` | `−0,423/T_r³` iki kez | bir kez |
  | `chemicals` `Viswanath_Natarajan_3` | `B/(T + C)` | `B/(C − T)` |
  | `chemicals` `Yoon_Thodos` | "1 9.40" | 19,4 |

* **`ht`'de iki kusur.** `P_NTU_method`'un "kısmen" yanıtına bakılırken çıktı, paket kendi ortamında çalıştırılarak doğrulandı. `UA` istenip 1. taraf soğuk olunca "No solution possible gives such a low P1" hatası geliyor, oysa aynı eşanjör `UA` verilince çözülüyor. `T1i = 0.` verilince çıkış sıcaklıkları `None` dönüyor, çünkü 0 verilmemiş sayılıyor. Yazarlarına bildirilmedi.
* **Kesin cebirle ikinci kez.** Rastgele girdilerde tutan eşitliklerin 587'si kesin cebirle de türetildi, 54'ünde türetim bulunamadı, 13'ünde bir dakika yetmedi. Cebirin yanlış bulduğu yok. 506 eşitlik sorulmadı; bunlar birim değiştirenler ve işlevin içindeki büyüklüklerdir.
* **Koda konan hatalar.** Tutan 562 işlevin her birinin koduna rastgele bir yerde tek bir hata kondu: bir işlem, bir sabit.

  | Yanıt | İşlev |
  |---|---|
  | farklı | 293 |
  | kısmen | 54 |
  | karşılaştırılamadı | 151 |
  | aynı, bir sabitin eksik basamakları dışında | 3 |
  | aynı, ama dışarıda bıraktığını söylüyor | 60 |
  | aynı | 1 |

  Dışarıda bıraktığını söyleyen altmış yanıtta hata, açıklamanın ne olduğunu yazmadığı bir büyüklükte (39), varsayılanında bırakılan bir seçenekte (11), adı yazılan bir birim çevirisinde (7), görülmeyecek kadar küçük bir terimde (2) ya da kabul edilen bir `try` satırında (1) duruyor. Son satırdaki hata sonucu değiştirmiyor: `[0.0]*N` listesinin sonradan üzerine yazılan değeri.
* **Uncertis** (salt okunur kopya; iki çekirdekte sekiz dakika). Formülü olan 1.809 işlevden 150'si formülünü hesaplıyor, 47'si kısmen. Farklı çıkan yok. 734'ü karşılaştırılamadı, çoğunda formüldeki bir harfin kodda karşılığı yok; 878'inin kodu okunamadı. Uncertis'in açıklamaları çoğunlukla kuramı anlatıyor; komut orada her on işlevden birini denetleyebiliyor.
* **Denenirken bulunan ve gönderilmeden düzeltilen yanlış yanıtlar.** Kurallar bu paketlerde ve Uncertis'te görülen yanlış yanıtlardan çıktı; ilk sürüm onlarca işlevi haksız yere "farklı" sayıyordu. Koda konan hatalardan yirmi altısı da başta uyarısız "aynı" çıkıyordu. En yaygın nedeni, basınç düşüşünden geri hesaplanan sürtünme katsayısının her katsayı için doğru çıkmasıydı. Aynı paketlerde bugün çıkan sonuç bu yüzden kuralların yeni bir projede ne kadar tutacağını göstermez.
* Denenmedi: bu komutu bilmeyen birinin kendi projesinde kullanması; açıklaması İngilizce olmayan bir proje; bağımsız inceleme. Literatür sonradan tarandı ([on beşinci tur](research/04_literature_2026-12.md)).

#### V-186 · YKN ile ve YKN'siz: görmediği paketlerde ne görüyor · `verified in scope`

* **Kural sonuçtan önce.** [07](research/07_real_errors_protocol.md) ve eklerinin commit'leri: `9b260c2`, `dcf5e6d`, `1fbad8e`. YKN `4071efb`'de donduruldu. Ölçülen paketler bu sürüme kadar hiç kullanılmamıştı; hiçbirinin kodu çalıştırılmadı.
* **Geçmişteki hatalar** (`benchmarks/real_errors/history.py`). 268 paketin geçmişinden bugünkü sürüme geri konan 2.758 düzeltmenin hiçbirini `ykn docs` yakalamadı. YKN'yi bilmeyen bir okura göre kurayla çekilen 200'ün 57'si gerçek hata; onlardan `ykn docs` 0'ını, `ruff` 3'ünü görüyor. 57 işlevin 3'ünün açıklamasında formül var, `ykn read` 4'ünü okuyabiliyor.
* **Bugünkü açıklamalar** (`benchmarks/real_errors/today.py`). 267 paketin 3.803 formüllü işlevinden 265'i karşılaştırılabildi. Bir okurun değerlendirmesi ve ayrılan maddelerin hesabından sonra otuz "farklı"nın 8'i, altmış "aynı"nın 59'u doğru.
* **Bulunan kusurlar** (V-187'de düzeltildi). Okunamayan bir işlevin yerine rastgele değer konup "farklı" deniyor (22 boş alarmın 15'i). İşlev başına süre sınırı yok; qutip on beş dakikada bitmedi. Bir satırdaki `\hspace` ile ayrılmış iki eşitlik tek eşitlik diye okunuyor.
* **Ölçeğin denetimi.** Açıklamasında formül olan bir işleve hata konunca `history.py` onu yakalanmış sayıyor (`test_a_mistake_against_the_docstring_counts_as_caught`).
* Koşulmadı: ajanların YKN ile ve YKN'siz karşılaştırması. 535 aday işlevi çalıştırma adımını ortamın izin denetimi durdurdu; sahibin izni gerekiyor. İki pilotta (üç hata, dört koşu) fark yok.
* Tablolar, sekiz ayrılık ve sınırlar: [sonuçlar](research/09_comparison_results.md).

#### V-187 · Okunamayan hakkında hüküm vermemek, kısmi okuma, süre sınırı (ADR-0056) · `verified in scope`

* **V-186'nın bulduğu kusurlar düzeltildi.** Okunamayan bir işlevin yerine rastgele değer konup "farklı" denmiyor (`b72e275`). Bir işlev kendi süresini aşınca bırakılıyor, ötekiler sürüyor (`d5cae1e`; `--seconds`, varsayılan 120). Başka bir paketteki adın değeri tahmin edilmiyor (`90cfac6`).
* **İlk ölçümün yanıtları yeniden soruldu.** Yirmi iki boş alarmın hiçbiri kalmadı, sekiz gerçek ayrılığın sekizi de duruyor. Kurallar o alarmlara bakılarak yazıldı; bu sayı yeni bir pakette ne olacağını göstermez. Onu V-189 ölçüyor.
* **Rastgele programlar** (`tests/unit/test_reading_partly_random.py`; aynı sınama ayrıca 4.000 programla). Program çalıştırılıyor, okunmayan her ifadeye koşuda ne çıktıysa o veriliyor, okunan formül programın döndürdüğüyle karşılaştırılıyor. 16.000 girdinin 15.923'ünde iki sayı aynı, hiçbirinde farklı değil. Kalanlarda karşılaştırılacak bir şey yok: 60'ında program, okurun izlemeden geçtiği bir yerden dönebiliyor ve bunu söylüyor, 12'sinde program okunmuyor, 3'ünde hiçbir yol uymuyor, 2'sinde program hata veriyor.
* **Kısmi okuma ne kazandırdı.** Aynı işlevler, önce `4071efb`, sonra `50c5ae9`.

  | Yanıt | Altı paket, önce | sonra | İlk ölçümün 267 paketi, önce | sonra |
  |---|---:|---:|---:|---:|
  | aynı, yakın ya da başka birimde | 561 | 570 | 193 | 288 |
  | kısmen | 94 | 120 | 42 | 107 |
  | farklı | 22 | 23 | 30 | 10 |
  | karşılaştırılamadı | 312 | 378 | 667 | 3.257 |
  | okunamadı ya da süresi yetmedi | 108 | 6 | 2.871 | 100 |

  İlk ölçümün paketlerinde karşılaştırılabilenlerin payı %7,0'dan %10,8'e çıktı. Artık okunan işlevlerin çoğunda formül yine karşılaştırılamıyor: formüldeki bir ad kodda yok ya da sonucu okunmayan bir çağrı veriyor. İki toplam arasındaki 41 işlevde açıklamadaki eşitliğin bir formül olmadığına karar veriliyor.
* **Yeni çıkan üç "farklı" kaynaklarında okundu.** İkisi doğru: pyGIMLi `depthWeighting`'in kodunda açıklamada olmayan bir 2 çarpanı var; pyrocko `distance_accurate50m`'nin açıklamasında `r = √(S/C)`, kodunda `√(S·C)/w` yazıyor. Üçüncüsü boş alarmdı: `ht` `Thome`'nin açıklamasındaki `\text{m}` birimi, işlevin `m` argümanı sanılmış. Birimler artık böyle okunmuyor.
* Denenmedi: bağımsız inceleme; `--in-part`'ı bilmeyen birinin yanıtı doğru okuyup okumadığı.

#### V-188 · Kodun kendisiyle çeliştiği yerler: `ykn slips` (ADR-0057) · `verified in scope`

* **Örnekler.** `tests/unit/test_slips.py`: sorulması gereken 34 yer, sorulmaması gereken 62 yer; yer değiştirmiş argümanlar için ayrı bir küçük proje. `tests/integration/test_slips_command.py`: komutun çıktısı, çıkış kodları, `# ykn: meant`, okunamayan dosya, testlerin dışarıda kalması.
* **Geçmişteki hatalar** (ilk ölçümün 2.758 düzeltmesi; `50c5ae9`). On ikisinde soru hatalı sürümde var, düzeltilmişinde yok. Tersi hiç çıkmadı. Bağımsız okurun gerçek hata dediği 57'nin altısı bu on ikinin içinde: `iris` `_xy_range`, `VIAME` `setup_harn`, `prysm` `fresnel_rp`, `pyGIMLi` `createParaMeshPLC`, `MintPy` `model2hdf5_dataset`, `pvlib` `julian_day_dt`. Kurallar bu 57 hataya da bakılarak yazıldı.
* **Bugünkü 268 paket.** 36.083 dosyada, 12.440.886 satırda 179 soru; 184 pakette hiç yok. Kural kural: `same-branch` 65, `same-twice` 29, `left-over` 23, `asked-twice` 16, `old-loop` 16, `half-plane` 12, `crossed` 9, `swapped` 8, `no-radians` 1. Elli üç dosya, kullanılan sürümde geçerli Python olmadığı için okunmadı. V-189'dan sonra daraltılan kurallarla soru sayısı 162.
* Denenmedi: adları ve açıklamaları İngilizce olmayan bir proje; komutu bilmeyen birinin sorulara nasıl yanıt verdiği; bağımsız inceleme.

#### V-189 · Görülmemiş 200 pakette ikinci ölçüm · `verified in scope`

* **Kural sonuçtan önce.** [10](research/10_second_measurement_protocol.md) `8119152` ile, paketlerin listesi çekilmeden yayımlandı. YKN `50c5ae9`'da donduruldu; yanına ilk ölçümün sürümü `4071efb` kondu. Hiçbir paketin kodu çalıştırılmadı.
* **`ykn docs`.** Formülü olan 1.426 işlevin 101'i karşılaştırılabildi (%7,1), eski sürümle 67'si (%4,7). Üç "farklı"nın biri, altmış "aynı"nın elli dokuzu bağımsız okura göre de öyle.
* **`ykn slips`.** 3,4 milyon satırda 114 soru. Kurayla çekilen 100'ün 26'sında gerçek bir yanlış, 40'ında zararsız bir artık var; 50 rastgele satırda yanlış yok. `ruff` 26'nın ikisinde bir şey söylüyor. Okur beş yere daha yanlış dedi; orada YKN'nin sorusu boş, yanlış başka.
* **Geçmişteki hatalar.** 59 gerçek hatanın birini `ykn slips` sorardı, hiçbirini `ykn docs` yakalamazdı, ikisinde `ruff` bir şey söylüyor.
* **Ölçümden sonra düzeltilenler.** Boş çıkan 34 sorunun 31'ini soran kurallar daraltıldı, `ykn docs`'un iki boş alarmı giderildi. Yeni hâl başka paketlerde ölçülmedi. Yeniden sorulduğunda aynı 26 yanlışın ve 40 artığın hepsi duruyor, geçmişteki tek hata ise artık sorulmuyor.
* **Betiklerde bulunan iki kusur.** Denetim karakteri taşıyan bir commit iletisi toplamayı durduruyordu; binden çok işlevde pay aralığı taşıyordu. İkisi de düzeltildi; ilk ölçümün sayılarını değiştirmiyorlar.
* Koşulmadı: ajanların YKN ile ve YKN'siz karşılaştırması; bulunan yanlışların kod çalıştırılarak gösterilmesi. Paketlerin sahiplerine bildirilmedi.
* Tablolar ve yanlışların listesi: [sonuçlar](research/11_second_measurement_results.md).

#### V-190 · Cümle içinde yazılmış formüller · `verified in scope`

* **Nasıl bulundu.** V-189'un sonuçları yazılırken, bir mühendisin yazacağı gibi düz yazıyla yazılmış 116 küçük işlev denendi ([`samples/words`](tests/fixtures/reading/src/samples/words)). Ölçümler bu boşluğu göstermemişti, çünkü okunamayan düz yazı formülü listeye girmiyordu.

  | 116 örnek | `1376118` | sonra |
  |---|---:|---:|
  | kod açıklamadaki formülü hesaplıyor (44): "aynı" ya da başka birimde aynı | 23 | 41 |
  | aynı 44: haksız yere "farklı" | 1 | 0 |
  | kodda bir hata var (37): "farklı" | 6 | 33 |
  | aynı 37: "aynı" | 1 | 0 |
  | kod doğru, cümle başka bir şeyden de söz ediyor (35): haksız yere "farklı" | 7 | 0 |

  Örnekleri ve düzeltmeleri aynı ajan yazdı; bu bir ölçüm değildir.
* **Ne kusurluydu.** `F = m a where a is the acceleration` cümlesindeki formül, ardından gelen sözcükler yüzünden karşılaştırılmıyordu. `rho = P/(R T)`, harflerini kod bilmediği için kesiliyordu. `E` ve `P` hiç okunmuyordu. `v² = …` yazılınca kare görülmüyor, doğru koda "farklı" deniyordu. Hacmi hesaplayan bir işlev, "The surface is S = 4 pi r^2" cümlesi yüzünden suçlanıyordu.
* **Gerçek paketler.** İki ölçümün paketleri artık gelişim verisidir. İkincisinin 1.426 işlevinden karşılaştırılabilen 101'den 110'a, ilkinin 3.762 işlevinden 405'ten 432'ye çıktı. Kazanç küçük: o paketlerde formüllerin çoğu LaTeX ile yazılmış genel kuram. V-189'un iki boş alarmı kalmadı. Yeni tek "farklı", Pynite'ın bir test işlevi: açıklamasında `ρA`, kodunda `ρA/g` var. Altı pakette 1.100 işlevin 570'i formülünü hesaplıyor, 121'i kısmen; 22'sinde açıklama koddan başka bir şey söylüyor.
* **Uncertis** (`a23d718`, geçici kopya). Formülü olan 1.885 işlevin 161'i formülünü hesaplıyor, 89'u kısmen; V-185'te 1.809 işlevde bu sayılar 150 ve 47 idi. Farklı çıkan yok. `ykn slips` 1.075 dosyada soru sormuyor. Bütün projeye `ykn docs` sormak iki çekirdekte 33 dakika sürüyor, V-185'te 8 dakikaydı: artık okunan işlev de, denenen yol da daha çok.
* **Sınamalar.** `tests/unit/test_docstrings_in_words.py` bu 116 işlevi, `test_docstring_check.py` 39 yeni örneği tutuyor. Tutan formüllerin her birine konan tek hatanın hiçbiri "aynı" çıkmıyor. `test_docstring_formulas.py`: cümle içinden alınan formüller, birimler, notlar, koşullar.
* **Aynı sırada bulunan çökme.** Bir modül sabiti okunmayan bir değerden hesaplanıyorsa `ykn docs` o işlevde "list index out of range" hatası veriyor, işlevi okunamadı sayıyordu (`5bcaa7f`).
* Denenmedi: görülmemiş paketlerde ölçüm; İngilizce olmayan açıklamalar.

## Doğrulanmayanlar

| Konu | Durum |
|---|---|
| ADR-0022–ADR-0040'ın gerçek bir projede kullanımı | Denetim, plan ve kayıt Uncertis'in tam kaydında (V-135), `cover`, `falsify`, iskelet ve bileşim üç fonksiyonunda denendi (V-143). Sertifikalar, izleme, `goal`, `diversity`, `mca`, `gauss_richardson` ve güvenilirlik düzeyi gerçek bir projede kullanılmadı; bir projenin sahibi hiçbirini henüz kullanmadı |
| `ykn start`, `ykn test` ve rehberin yeni gelen birine yettiği | Hiçbir insan denemedi; yol ayrı süreçlerde ve sözde uçbirimde koşuldu (V-160) |
| Sayfaların (`verification case`, `graph`, `theory page`) Firefox ve Safari'deki görünüşü, ekran okuyucuyla okunuşu | Yalnızca Chromium'da bakıldı (V-155, V-161, V-163) |
| Türetim denetleyicisinin (`ykn.theory.proofs`) kendisi | İspatlanmadı, bağımsız incelenmedi. Eşitlikleri Lean ikinci kez denetliyor (V-165); eşitsizlikler yalnızca sayılarla sınandı (V-164) |
| `ykn theory`'nin bulduğu yasa ve genişletmelerin literatürde bilinip bilinmediği | Hiçbiri aranmadı (V-166, V-167) |
| `ykn docs`'un görülmemiş bir projede haksız yere "farklı" demediği | Sınandı, diyor: ilk ölçümde otuz "farklı"nın yirmi ikisi (V-186), ikincisinde üçünün ikisi boş alarm (V-189). Nedenleri düzeltildi. Düz yazıyı okuyan bugünkü sürüm (V-190) görülmemiş paketlerde ölçülmedi |
| `ykn slips`'in daraltılmış kurallarının kaçta kaç doğru sorduğu | Ölçülmedi. Daraltılmadan önce görülmemiş 200 pakette yüz sorudan 26'sı gerçek bir yanlışa götürdü (V-189) |
| YKN'nin bir ajana yardım ettiği | Ölçülmedi. Kural yazıldı, işlevler toplandı, ajan koşuları izin bekliyor (V-186) |
| `ykn theory`'nin onu yazandan başkasına yettiği | Hiç kimse denemedi. Uncertis'in teoremlerini de aynı ajan yazdı (V-167) |
| Kozmos, RPL ve Toporlogy'nin güncel durumu, Uncertis'in pilot dışı kapsamı | Uncertis için V-111 ve V-135 kapsamı incelendi |
| İlgili çalışmaların içeriği ve "katkı" özetleri | v0.1'den aktarıldı; hiçbir tam metin okunmadı |
| V-02, V-03, V-06 kayıtlarının bibliyografik alanları | Sayfalar okunamadı |
| [Şablondaki](templates/01_bootstrap.md) CI iş akışı | Şablon olarak çalıştırılmadı. Bu deponun CI'ı aynı eylem sürümlerini 3.11–3.15 ile, derleme işini ve `upload-artifact@v7`'yi kullanıyor |
| [Kanıt tarifi](templates/04_evidence_ci.md) iş akışı | GitHub'da çalıştırılmadı; iki betiği geçici bir depoda koşturuldu (V-139) |
| Bellek katmanının faydası | Ölçülmedi. Not çekirdeği, M1 komutları, M2 dizini ile araması ve M3 bağlam paketi yalnızca yedi notluk yapay örnekle ve test verisiyle sınandı; gerçek notla M0 ölçümü yapılmadı |
| `memory/04_deferred.md` içindeki süre ölçümleri | Özgün paketin referans koduyla tek makinede tek koşu; yinelenmedi, 6 saniyelik aykırı değerin nedeni araştırılmadı |
| Özgün bellek paketinin 23 kaynağı | Açılıp okunmadı; `REFERENCES.md` içine alınmadı |
| PyPI adının alınabilirliği | 404 yalnızca kayıtlı proje olmadığını gösterir; benzer ad kuralları ve marka denetlenmedi |
| P7 etki çözümlemesinin yararı | Yalnızca sentetik eklenmiş hata kümesinde ölçüldü (V-101); gerçek proje ve test takımıyla değerlendirme P8'e kaldı |
| Hata sınırının Python ile eşlemesi | Yineleme V-106'da denetlendi. Python denetleyicisinin sağlamlık ispatı ve gerçek girdilere eşleme bekliyor |
| Standart belgelerindeki genel mühendislik bilgisi (örneğin `python -O` ve `assert`, `log1p`, `SeedSequence.spawn`, OIDC ile yayın) | Yaygın bilgiye dayanır; bu sürümde kaynağından okunmadı |
| Dergi kapsamları (JOSS, JoCS, CiSE, TOMS, SISC) | v0.1'den aktarıldı; denetlenmedi |

## Bu defterin bakımı

Bir ifade doğrulandığında ilgili satır üst tablolardan birine, komutu ya da adresiyle taşınır. V-20 ve V-24 bu deponun CI'ına bağlıdır; onlar için geçerli olan CI çıktısıdır, bu tablo değil. V-21 ve V-25 prototipler içindi ve CI'da koşmazdı; `prototypes/` P6.2'de kaldırıldı; P0'da CI'a `src`, `tests` ve `tools` için `ruff` ve `src` için `mypy --strict` bağlanmıştır (V-27, V-28 bu makinedeki karşılıklarıdır).
