# Mimari: parçalar, katmanlar ve depo

YKN tek bir soruya yanıt verir: kodun bir sonucu hakkında ne gösterildi, hangi durumlar için ve neye dayanarak? Bu belge yanıtın hangi parçalardan geçtiğini, parçaların birbirini nasıl kullandığını ve dosyaların nerede durduğunu anlatır. Komutlar, ayarlar ve iki politika [SDK tasarımında](02_sdk_design.md), kayıtların biçimi [veri modelinde](03_data_model.md), tehditler [ayrı bir belgede](04_threat_model.md) durur. İngilizcesi kısa bir özet: [nasıl çalışır](../docs/how_it_works.md).

## Varsayımdan iddiaya

Bir sonucun arkasında beş şey vardır. YKN her birini kendi dosyasında tutar ve aralarındaki halkaları kurar.

```mermaid
flowchart LR
    A[Varsayım] -->|türetilir| F[Formül]
    F -->|kod bunu mu hesaplıyor| C[İşlev]
    C -->|test koşar ya da ispatlanır| R[Kayıt]
    R -->|denetlenir| I[İddia]
    N[Not, koşul, kaynak] -.-> A
    N -.-> I
```

`ykn why` bu zinciri iddiadan varsayıma, `ykn impact` varsayımdan iddiaya doğru izler. Halkalardan biri eksikse zincir orada biter ve eksik olan söylenir.

Hiçbir halkaya onu kuran kod karar vermez. Bir yanıt ya ikinci bir yoldan yeniden hesaplanır ya da neyin kabul edildiği adıyla yazılır:

| Halka | Kuran | Yeniden bakan | Kabul edilen |
|---|---|---|---|
| Varsayımdan formüle | `theory.search` türetimi arar | `theory.proofs` iki yanı açıp karşılaştırır; eşitlikleri [Lean](../formal/Theories.lean) bir kez daha | Varsayımın doğa için doğru olduğu |
| İşlevden formüle | `reading` kaynağı okur, çalıştırmaz | Karşılaştırma `theory` ile kesin cebirde yapılır; dizi için bulunan vektör satırı sayılara geri açılır | Okuyucunun Python'u ve NumPy'yi doğru anladığı. İspatlanmadı; çalışan kodla karşılaştırıldı |
| Formülden kayan noktalı sayıya | `rounding` hatayı aralıklarla sınırlar | Sınır, rastgele programların 3,5 milyon noktasında 60 basamaklı sonuçla karşılaştırıldı; testler bunun bir bölümünü yineler | C kitaplığının ölçülen doğruluğu |
| Koşudan kayda | pytest eklentisi | `evidence.audit` ham dosyanın özetine bakar, çalışmanın hükmünü sayılardan yeniden çıkarır | Beklenen değerin kaynağı |
| Kayıttan iddiaya | `evidence.audit` | [Rust çekirdeği](../native/README.md) ortak vakalarda aynı desteği verir | Kapsamın anlatılmak isteneni anlattığı |

## Katmanlar

Her katman bir dizindir ve yalnızca altındakileri içe aktarır. Kural `tests/architecture/test_layers.py` ile denetlenir; aşağıdaki tablo o testteki tabloyla aynı olmak zorundadır.

```mermaid
flowchart TD
    cli --> commands
    commands --> servers
    commands --> slips
    slips --> reading
    servers --> reporting
    reporting --> chain
    reporting --> adapters
    reporting --> assurance
    chain --> reading
    chain --> memory
    assurance --> evidence
    assurance --> tracing
    adapters --> tracing
    evidence --> reading
    reading --> catalog
    reading --> theory
    reading --> rounding
    memory --> catalog
    tracing --> catalog
    catalog --> contracts
    catalog --> citations
    contracts --> core[_core]
    citations --> core
    theory --> core
    rounding --> core
```

| Katman | Doğrudan altında | İşi | Yapmadığı |
|---|---|---|---|
| `_core` | yok | Kanonik JSON, kimlikler, ayarlar, hatalar, dosyaya güvenli yazma | Standart kütüphane dışına çıkmaz |
| `citations` | `_core` | Kaynak bağlantıları, çevrimdışı denetim, `--online` ile DOI doğrulama | Kaynağı okumuş saymaz |
| `contracts` | `_core` | Yöntem sözleşmesi, üç değerli mantık | Bilinmeyeni uygun saymaz |
| `theory` | `_core` | Kuram dosyası, türetim, karşı örnek, yasalar, vektörler ve alanlar, Lean'e yazma ([ADR-0045](../decisions/ADR-0045-theories.md), [ADR-0054](../decisions/ADR-0054-vectors-and-fields.md)) | Varsayımın doğruluğuna karar vermez; formülü kod olarak çalıştırmaz |
| `rounding` | `_core` | İşlem listesinden yuvarlama hatasının sınırı ([ADR-0049](../decisions/ADR-0049-rounding-bounds.md)) | Kodu tanımaz; yalnızca işlem listesi alır |
| `catalog` | `contracts`, `citations` | Kaynağı durağan tarama, çağrı çizgesi, yöntem arama | Projeyi içe aktarmaz |
| `reading` | `catalog`, `theory`, `rounding` | İşlevi formül ve işlem listesi olarak okuma, başka formülle ya da kendi açıklamasındaki formülle karşılaştırma ([ADR-0050](../decisions/ADR-0050-reading-code.md), [ADR-0055](../decisions/ADR-0055-docstring-formulas.md), [ADR-0056](../decisions/ADR-0056-reading-in-part.md)) | Okuyamadığını tahmin etmez, adını ve nedenini söyler |
| `slips` | `reading` | Kodun kendisiyle çeliştiği yerler: değişmeyi unutulmuş ad, yer değiştirmiş argüman, tutmayan birim ([ADR-0057](../decisions/ADR-0057-slips.md)) | Hangi adın doğru olduğunu söylemez; yalnızca sorar |
| `memory` | `_core`, `catalog` | Araştırma notları, dizini, bağlam paketi | Kapanmamış bir boşluğu kapanmış göstermez |
| `evidence` | `catalog`, `reading` | İddia, kayıt, kapsam cebri, çalışma yargıçları, denetim, pytest eklentisi | Beklenen değeri koddan almaz; test koşturmaz |
| `tracing` | `catalog` | Açılan oturumda işlem çizgesi ve çıktının soyu | Kaydedilmeyen akışı tamam saymaz |
| `chain` | `reading`, `memory` | Kuram ile kodu bağlama; bütün kayıtların tek çizgesi ([ADR-0051](../decisions/ADR-0051-theory-code-chain.md)) | Kayıt değiştirmez |
| `adapters` | `tracing` | PROV, RO-Crate, `z3`, HTTP, pytest koşusu gibi dış dünyayla temas | Bağımlılığı çekirdeğe taşımaz |
| `assurance` | `evidence`, `tracing` | Ayrılmış ad; içinde kod yok | |
| `reporting` | `adapters`, `assurance`, `catalog`, `chain`, `memory`, `theory` | Metin, sayfa, resim, dışa aktarma | Hesap yapmaz, kanıt değiştirmez |
| `servers` | `reporting` | MCP ve LSP protokolleri ([ADR-0053](../decisions/ADR-0053-connections.md)) | Yeni bir şey hesaplamaz; dosya yazmaz |
| `commands` | `servers`, `reporting`, `adapters`, `assurance`, `catalog`, `chain`, `memory`, `reading`, `slips`, `theory`, `__init__` | Konu başına bir modül: ayrıştır, servisi çağır, yanıtı kur ([ADR-0048](../decisions/ADR-0048-commands-package.md)) | Hesap yapmaz |
| `cli` | `commands` | İstenen komutun modülünü yükler | Başka her şey |
| `experimental` | `_core`, `evidence`, `tracing`, `memory` | Sınır sertifikası, etki çözümlemesi, yeniden doğrulama planı; `python -m ykn.experimental` | Kararlılık sözü yok; hiçbir katman onu içe aktarmaz |

`resources` paket verisini taşır ve her katmandan okunur. `__init__` yalnızca üç dekoratörü dışa verir, `__main__` yalnızca `cli`'yi başlatır.

Taban kurulumun bağımlılığı yoktur. `_core`, `citations`, `contracts`, `catalog`, `theory`, `rounding`, `reading`, `slips`, `memory`, `evidence`, `tracing`, `chain` ve `experimental` yalnızca standart kütüphaneyi kullanır; bunu da aynı test denetler. `z3` gibi bir araç `adapters`'ta ve isteğe bağlı ekstradadır.

## Bir sorunun yolu

`ykn read period --is "T = 2*pi*sqrt(a^3/mu)"` yazıldığında:

1. `cli` komutun adını okur ve yalnızca `commands/reading.py` modülünü yükler.
2. Komut argümanları ayrıştırır, `[tool.ykn]` ayarlarını okur ve `catalog` ile işlevin yerini bulur.
3. `reading` kaynağı işlem işlem izler. Çağrılan proje işlevlerinin kaynağına da girer; hiçbirini çalıştırmaz.
4. İki formül önce sayılarla karşılaştırılır. Ayrılmıyorlarsa `theory` birini ötekinden türetmeye çalışır.
5. Komut bir `Reply` döndürür: çıkış kodu, JSON yükü, satırlar. `commands/shell.py` onu metin ya da `--json` olarak yazar.

Ajan aynı soruyu `ykn mcp` ile sorduğunda 1–5 aynen koşar; sunucu satırları komut satırı ve çıkış koduyla birlikte geri verir. Bu yüzden ajanın gördüğü ile insanın gördüğü ayrışmaz.

## Ne çalışır, nereye yazılır

| Komut | Projenin kodu | Ağ | Yazdığı |
|---|---|---|---|
| Aşağıda adı geçmeyen her komut | Çalışmaz | Yok | Yalnızca `--output` gibi bir seçenekle istenen dosya |
| `mcp`, `lsp` | Çalışmaz | Yok | Hiçbir şey |
| `start`, `init`, `theory new` | Çalışmaz | Yok | İddia, test, ayar, kuram dosyaları; koda dokunmaz |
| `catalog build`, `index build` | Çalışmaz | Yok | Kataloğu, not dizinini; ikisi de yeniden kurulabilir |
| `theory page`, `export` | Çalışmaz | Yok | Sayfayı, dışa aktarma paketini |
| `test`, `pytest --ykn-evidence` | İşaretli testler çalışır | Testin yaptığı kadar | `.science/evidence` |
| `evidence checkpoint`, `evidence revoke` | Çalışmaz | Yok | Kanıt günlüğüne bir kayıt ekler |
| `verification adequacy` | Testler, projenin geçici bir kopyasında | Testin yaptığı kadar | Kopya; iş bitince silinir |
| `refs verify --online` | Çalışmaz | Crossref ve DataCite | `--cache` ile verilen dizin |

Tabloyu bir test denetler: her komut örnek projenin bir kopyasında koşar, dosyalar önce ve sonra karşılaştırılır.

Okunan dosyaların tarama sonuçları kullanıcının önbellek dizininde tutulur; projenin içine yazılmaz, istenince silinebilir.

## Depodaki dizinler

```text
src/ykn/        dağıtılan tek Python paketi; katmanlar yukarıda
tests/          unit, integration, architecture, claims; fixtures küçük ve yapaydır
claims/         YKN'nin kendi işlevleri hakkındaki iddialar
examples/       orbits (ilk iddia), demo, theories, notes
native/         isteğe bağlı Rust çalışma alanı ve ykn-workspace paketi
formal/         Lean ispatları; Theories.lean üretilir, CI derler
schemas/        kayıtların JSON şemaları ve örnekleri
benchmarks/     tekrar koşulabilen ölçümler
tools/          belge denetleyicisi, kaynak arşivi; pakete girmez
docs/           İngilizce kılavuzlar
adoption/       Türkçe kılavuzlar ve Uncertis denemeleri
architecture/   bu belgeler
decisions/      kararlar (ADR)
standards/      depodan bağımsız kurallar (SSS)
provenance/     kanıt, katalog, iz ve dışa aktarma tasarımı
memory/         araştırma notlarının tasarımı
agents/         ajan becerisi ve iş akışı
research/       ilgili çalışmalar, deney protokolleri
sources/        kaynak listesi; dosyaların kendisi izlenmez
templates/      kopyalanacak iş akışları ve formlar
action.yml      GitHub eylemi
```

## Üretilen ve izlenen dosyalar

| Öğe | Git politikası |
|---|---|
| `*.egg-info/`, `*.dist-info/`, `__pycache__/`, `.venv/`, `build/`, `dist/` | Yok sayılır |
| `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `.hypothesis/` | Yok sayılır |
| `py.typed`, `pyproject.toml`, `LICENSE`, `CITATION.cff` | İzlenir; ilk ikisi ve lisans wheel'e girer |
| `schemas/*.json`, `src/ykn/resources/` | İzlenir; `resources` wheel'e girer |
| Yöntem sözleşmeleri, iddialar, kuramlar, notlar | İzlenir; yetkili kaynaktır |
| `.science/evidence/` | Bu depoda yok sayılır, her koşuda yeniden kurulur. Kayıtlarını paylaşan bir proje onu izler ([kanıt modeli](../provenance/04_evidence.md)) |
| `catalog.json` | İzlenmez; CI'da üretilir, sürümle dağıtılır ([ADR-0003](../decisions/ADR-0003-catalog-storage.md)) |
| `.science/cache/`, `.science/runs/` | Yok sayılır |

`.gitignore` bütün JSON ve BibTeX dosyalarını toptan dışlamaz: yetkili üstveri, şemalar, küçük test verisi ve kilitli araştırma protokolleri sürüm denetimindedir. Paketleme kuralları [SSS-PKG-001](../standards/04_release_security.md)–006 içindedir.

## Yeni bir parça eklemek

| Eklenen | Nereye | Ne gerekir |
|---|---|---|
| Komut | `commands/` altında bir modül, `cli.py`'deki listede adı | `Reply` döndürmesi; JSON zarfını deneyen test |
| Çalışma türü | `evidence/` altında bir yargıç, `order.py`'deki tabloda adı | Hükmün ham sayılardan yeniden hesaplanması; karar (ADR) |
| Türetim kuralı | `theory/proofs.py` | Denetleyicide karşılığı, bozulmuş türetimle test, varsa Lean karşılığı |
| Okunan işlev | `reading/library.py` ya da `reading/arrays.py` | Aynı işlevi NumPy ya da Python ile koşup karşılaştıran test |
| Ajan aracı | `servers/tools.py` | Yalnızca okuyan bir komut |
| Katman | Yukarıdaki tablo ve `test_layers.py` | Karar (ADR) |

Yeni bağımlılık ve katman değişikliği her zaman karar ister ([SSS-DOC-003](../standards/05_docs_governance.md)).

## Depo yönetişimi

- Standart ile paket aynı depoda, ayrı sürümlerle yaşar. Ayrı depolara bölme, ikisinin sürüm takvimleri gerçekten ayrıştığında yapılır.
- Kural kimlikleri ([kural dizini](../standards/00_rule_index.md)) politika raporlarında kullanılır.
- Şema, sözlük ve eklenti sürümleri ayrı kimlik taşır; geriye dönük okuma ve bilinmeyen alan davranışı [veri modelinde](03_data_model.md) tanımlıdır.
- YKN kullanan bir proje bu ağacı kopyalamaz; kendi `src/` dizininde kalır ve yalnızca sözleşme, iddia, kuram ve not dosyalarını ekler.
- Kütüphane bağımlılıkları uyumlu aralıklarla bildirilir. Kilit dosyası geliştirme ve deney ortamları içindir.

Eski belgelerdeki `scievidence` adı `ykn`'dir ([ADR-0007](../decisions/ADR-0007-product-scope.md)).

Kaynaklar: [PyPA src düzeni](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/), [PEP 561](https://peps.python.org/pep-0561/).
