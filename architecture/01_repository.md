# Depo düzeni ve bağımlılık mimarisi

## Hedef düzen

```text
scientific-software-blueprint/
├── README.md  AGENTS.md  ROADMAP.md  GLOSSARY.md  CHANGELOG.md
├── pyproject.toml  LICENSE  CITATION.cff
├── CONTRIBUTING.md  SECURITY.md
├── .gitignore  .gitattributes  .pre-commit-config.yaml
├── .github/workflows/         # CI, belge, sürüm
├── standards/                 # depodan bağımsız normatif kurallar (SSS)
├── decisions/                 # ADR'ler
├── src/scievidence/           # dağıtılan tek Python paketi
│   ├── __init__.py  py.typed
│   ├── _core/                 # değişmez kayıtlar, kimlikler, hatalar, kanonik JSON
│   ├── citations/             # kaynak bağlantıları, çevrimdışı denetim
│   ├── contracts/             # anlamsal kapılar, koşullar, üç değerli mantık
│   ├── catalog/               # statik tarayıcı, dizin, sorgu
│   ├── evidence/              # kanıt kayıtları, kapsam, politika
│   ├── tracing/               # isteğe bağlı oturum ve işlem çizgesi
│   ├── assurance/             # nicel sınır, etki, yeniden doğrulama (deneysel)
│   ├── experimental/          # deneysel ad alanı; kararlılık sözü yok (P6.2 sınır, P7 etki ve plan)
│   ├── adapters/              # PROV, RO-Crate, DueCredit, proje bağdaştırıcıları
│   ├── theory/                # varsayım, türetim, karşı örnek (ADR-0045)
│   ├── reporting/             # dışa aktarma ve denetim raporu
│   ├── resources/             # şemalar, işlem sözlüğü
│   ├── commands/              # konu başına bir modül: ayrıştır, servisi çağır, yanıtı kur (ADR-0048)
│   └── cli.py                 # istenen komutun modülünü seçer
├── tests/
│   ├── unit/  integration/  properties/  reference/  regression/
│   ├── architecture/          # içe aktarma kuralları ve API sınırı
│   ├── packaging/             # temiz kurulum
│   └── fixtures/              # küçük, lisanslı ya da sentetik veri
├── schemas/                   # sürümlü JSON şemaları ve örnekleri
├── formal/                    # Lean ispatları (isteğe bağlı)
├── benchmarks/
├── docs/                      # öğretici, nasıl yapılır, başvuru, açıklama
├── research/                  # protokol, ilgili çalışmalar, deney çıktıları
├── bibliography/              # proje ve yöntem kaynakları
└── tools/                     # geliştirme betikleri; pakete girmez
```

Bu ağaç hedeftir. Bir dizin, içine konacak ilk dosya yazılana kadar oluşturulmaz. Bu pakette şu an var olanlar belgeler, `schemas/`, `tools/`, `src/ykn/` (P0 iskeleti `_core` ve `cli.py`; M1–M3 not katmanı `memory`; P1 `citations` ve `adapters`; P2 `contracts` ve `catalog`; P3 `evidence`; P4 `tracing`; P5 `reporting`, `resources` ve `adapters` altında PROV ve RO-Crate eşlemesi; P6.2 ve P7 `experimental`; kuramlar `theory`) ve `tests/` dizinleridir. Kodda içe aktarma ve dağıtım adı `ykn`dır ([ADR-0007](../decisions/ADR-0007-product-scope.md)); bu belgedeki `scievidence` adı o karar kesinleşene kadar korunmuştur. Eski `prototypes/` dizini `src/ykn/` altındaki karşılıklarına taşınarak silinmiştir: `canon.py` P0'da, `logic3.py` ve `scan.py` P2'de, `scope.py` ve `claims.py` P3'te, `bounds.py` P6.2'de `src/ykn/experimental/bounds.py` olarak taşınmış ve dizin P6.2'de kaldırılmıştır. Nicel sınır ve sertifika denetleyicisi (P6.2) ile etki çözümlemesi ve yeniden doğrulama planı (P7), ROADMAP'in istediği gibi `assurance` yerine kararlılık sözü vermeyen `experimental` ad alanındadır; `assurance` henüz yazılmamıştır. Bilimsel alan paketleri (örneğin Uncertis) bu ağacı kopyalamaz; kendi `src/` ağaçlarında yalnızca üstveri taşırlar.

## Üretilen ve izlenen dosyalar

| Öğe | Git politikası |
|---|---|
| `*.egg-info/`, `*.dist-info/`, `__pycache__/`, `.venv/`, `build/`, `dist/` | Yok sayılır |
| `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `.hypothesis/` | Yok sayılır |
| `py.typed`, `pyproject.toml`, `LICENSE`, `CITATION.cff` | İzlenir; ilk ikisi ve lisans wheel'e girer |
| `schemas/*.json`, `resources/` | İzlenir; wheel'e girer |
| Yan bildirim dosyaları (M0) | İzlenir; yetkili kaynaktır |
| `catalog.json` | İzlenmez; CI'da üretilir, sürümle dağıtılır ([ADR-0003](../decisions/ADR-0003-catalog-storage.md)) |
| `.science/cache/`, `.science/runs/` | Yok sayılır |
| Sürüm kanıt arşivi | Depo dışında, kararlı adres ve özetle |

`.gitignore` bütün JSON ve BibTeX dosyalarını toptan dışlamaz: yetkili üstveri, şemalar, küçük test verisi ve kilitli araştırma protokolleri sürüm denetimindedir. Paketleme kuralları [SSS-PKG-001](../standards/04_release_security.md)–006 içindedir.

## Bağımlılık katmanları

```mermaid
flowchart TD
    CLI[cli] --> CM[commands]
    CM --> RE[reporting]
    RE --> AD[adapters]
    RE --> AS[assurance]
    RE --> CA[catalog]
    RE --> TH[theory]
    AD --> TR[tracing]
    AS --> EV[evidence]
    AS --> TR
    EV --> CA
    TR --> CA
    CA --> CO[contracts]
    CA --> CI[citations]
    CO --> K[_core]
    CI --> K
    TH --> K
```

Bir katman yalnızca altındakileri içe aktarır.

| Katman | Sorumluluğu | Yapmadığı |
|---|---|---|
| `_core` | Kayıtlar, kimlikler, hatalar, kanonik JSON | Standart kütüphane dışına bağımlılık |
| `citations`, `contracts` | Bağlantı ve koşul kayıtları, mantık | Birbirini içe aktarma; ağ |
| `catalog` | Tarama, dizin, sorgu | Proje kodunu çalıştırma; ağ |
| `evidence` | Kapsam, türetilmiş destek, politika; pytest eklentisi yalnızca koşunun sonucunu kaydeder | Test koşturma |
| `tracing` | Oturum ve işlem çizgesi | Matematik |
| `theory` | Kuram dosyası, türetimin aranması ve denetimi, karşı örnek, yasalar ([ADR-0045](../decisions/ADR-0045-theories.md)) | Varsayımın doğruluğuna karar verme; `_core` dışında bir katmanı içe aktarma; formülü kod olarak çalıştırma |
| `assurance` | Sınır, etki, plan | Zorunlu çalışma zamanı bağımlılığı olma |
| `experimental` | Kararlılık sözü olmayan deneysel kod; P6.2 sınır üreticisi ve bağımsız sertifika denetleyicisi; P7 değişiklik olayları, bağımlılık çizgesi, korumacı etki çözümlemesi, yeniden doğrulama planı, eklenmiş hata değerlendirmesi ve `python -m ykn.experimental revalidate` | `_core`, `evidence`, `tracing` ve `memory` katmanlarını içe aktarabilir (`bounds` ve `certificate` yalnızca `_core`u); hiçbir katman, `cli` de, onu içe aktarmaz; standart kütüphane dışına bağımlılık |
| `adapters` | Üçüncü taraf biçim ve kütüphaneler | Bağımlılığı çekirdeğe sızdırma |
| `reporting` | Rapor, sayfa, resim, dışa aktarma | Hesap ya da kanıt değişikliği |
| `commands` | Bir komutun ayrıştırıcısı ve yanıtı; `shell` yanıtı yazar ve çıkış kodunu verir ([ADR-0048](../decisions/ADR-0048-commands-package.md)) | Hesap; `_core` ve servislerin yapacağı iş |
| `cli` | İstenen komutun modülünü seçmek | Başka her şey |

`_core`, `citations`, `contracts`, `catalog`, `evidence` ve `theory` yalnızca standart kütüphaneyi kullanır; bu, tabandaki kurulumun bağımlılıksız kalmasını sağlar. `jsonschema` gibi doğrulayıcılar geliştirme bağımlılığıdır: çalışma zamanı doğrulaması elle yazılmış denetimlerle yapılır ve şemayla tutarlılığı testle korunur. Sayısal bağımlılık yalnızca `assurance` ve bağdaştırıcılarda, isteğe bağlı ekstra olarak bulunur.

Katman kuralları statik olarak denetlenir ([SSS-PKG-005](../standards/04_release_security.md)). Alanlar arası ortak tipler `_core`a taşınır; iş mantığı taşınmaz.

## Depo yönetişimi

- Standart ile SDK aynı depoda, ayrı sürümlerle yaşar. Ayrı depolara bölme, ikisinin sürüm takvimleri gerçekten ayrıştığında yapılır; her bileşene baştan ayrı depo açmak bakım maliyetidir.
- Kural kimlikleri ([kural dizini](../standards/00_rule_index.md)) politika raporlarında kullanılır.
- Şema, sözlük ve eklenti sürümleri ayrı kimlik taşır; geriye dönük okuma ve bilinmeyen alan davranışı [veri modelinde](03_data_model.md) tanımlıdır.
- Kütüphane bağımlılıkları uyumlu aralıklarla bildirilir. Kilit dosyası geliştirme ve deney ortamları içindir; kütüphanenin kullanıcılarına sürüm sabitlemesi dayatılmaz.

Kaynaklar: [PyPA src düzeni](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/), [PEP 561](https://peps.python.org/pep-0561/).
