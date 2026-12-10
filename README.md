# Scientific Software Blueprint

**Bilimsel Python kodu için kimlikli bir kural seti ve her yöntemin kaynağını, varsayımını ve kanıtını sorgulanabilir kılan bir SDK tasarımı.**

[![CI](https://github.com/ayberkdt/Software-Blueprint/actions/workflows/ci.yml/badge.svg)](https://github.com/ayberkdt/Software-Blueprint/actions/workflows/ci.yml)
[![Lisans: BSD-3-Clause](https://img.shields.io/badge/lisans-BSD--3--Clause-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)
![Durum: tasarım v0.2](https://img.shields.io/badge/durum-tasar%C4%B1m%20v0.2-orange.svg)

> **Durum.** Sürüm 0.2, 10 Aralık 2026. Bu depo önerilen bir tasarım, çalıştırılmış belirtim örnekleri ve uygulama talimatlarıdır. Çalışan bir SDK, yürütülmüş bir deney ya da yeni bir bilimsel sonucun ispatı değildir.

## Neden

Bir bilimsel işlev yalnızca bir sayı üretmemelidir. Hangi matematiksel işlemi yaptığı, hangi varsayımlara dayandığı, hangi yayının hangi denklemiyle ilişkili olduğu, nasıl doğrulandığı ve hangi sürümde hangi kapsamda güvenilir olduğu okunabilmeli ve programla sorgulanabilmelidir.

Depo iki ayrı ürün tanımlar:

1. **Scientific Software Standard (SSS).** Herhangi bir bilimsel Python deposuna uygulanabilen 59 kimlikli kural: kod ve API, sayısal matematik, test ve V&V, paketleme ve güvenlik, belgeleme, izlenebilirlik, ajan çalışması.
2. **Scientific Evidence SDK** (geçici içe aktarma adı `scievidence`). Üstveri dekoratörleri, statik katalog, yöntem sözleşmeleri, kanıt kayıtları, yürütme izi ve raporlama.

Standardı benimsemek SDK'ya çalışma zamanı bağımlılığı gerektirmez; bunun nasıl sağlandığı [ADR-0002](decisions/ADR-0002-integration-modes.md) içindedir.

## Hızlı başlangıç

```powershell
git clone https://github.com/ayberkdt/Software-Blueprint.git
```

```powershell
python -m pip install -r requirements-dev.txt
```

```powershell
python -m pytest prototypes -q
```

```powershell
python tools/check_blueprint.py
```

Son iki komut depo kökünde koşulur. Üçüncü komut belirtim örneklerini sınar (35 test). Dördüncüsü belgelerin kendi içinde tutarlı olduğunu denetler ve yalnızca standart kütüphaneyi kullanır.

## Bir örnek

[prototypes/scimeta_shim.py](prototypes/scimeta_shim.py) tek dosyalık, bağımlılıksız bir dekoratör katmanıdır. Bir yöntemi kimliği ve kaynağıyla işaretler; işlevi sarmaz, aynı nesneyi geri verir.

```python
from scimeta_shim import metadata_of, scientific_method, source


@scientific_method("example.uq.linear_covariance", operation="uq.covariance.propagate")
@source("REF-JCGM-100-2008", where=None, review="pending")
def linear_variance(jacobian, variances):
    """Bağımsız girdiler için doğrusal varyans yayılımı."""
    return sum(j * j * v for j, v in zip(jacobian, variances, strict=True))


linear_variance([2.0, 3.0], [0.25, 1.0])   # 10.0
metadata_of(linear_variance)["sources"]
# (('REF-JCGM-100-2008', None, 'pending', 'implements', ''),)
```

Kaynağın denklemi okunmadığı için konum `None` ve inceleme durumu `pending` kalır; konumu olmayan bir bağlantıyı `equation_read` diye işaretlemek hata verir. Bu örnek `prototypes/` dizininde Python 3.12.1 ile çalıştırılmıştır.

## Kendi deponda kullanmak

Standart belirli bir kütüphaneye bağlı değildir. Üç adımda başlanır:

1. [Kural dizininden](standards/00_rule_index.md) deponuza uyan kuralları seçin; **MUST** düzeyindekiler çekirdektir.
2. [Başlangıç şablonlarından](templates/01_bootstrap.md) `pyproject.toml`, CI ve ilk testleri alın.
3. Yöntemleri işaretlemek için [üç bütünleştirme kipinden](decisions/ADR-0002-integration-modes.md) birini seçin: yan dosya (M0), kopyalanan tek dosyalık shim (M1) ya da SDK bağımlılığı (M2).

Var olan bir kütüphaneyi geçirmek için sekiz adımlı yordam [adoption/01_migration.md](adoption/01_migration.md) içindedir. Aynı belgedeki ve [vaka çalışmalarındaki](adoption/02_case_studies.md) Kozmos, Uncertis, RPL ve Toporlogy bölümleri yazarın kendi kütüphanelerine ait örneklerdir; kendi deponuz için okumanız gerekmez.

## Depoda ne var

| Tür | Yer | Durum |
|---|---|---|
| Normatif kurallar | `standards/`, `provenance/`, [AGENTS.md](AGENTS.md) | 59 kural, [dizinde](standards/00_rule_index.md) |
| Veri modeli ve şemalar | [architecture/03_data_model.md](architecture/03_data_model.md), `schemas/` | 4 şema, örnekleriyle doğrulanmış |
| Çalıştırılmış belirtim | `prototypes/` | 7 modül, 35 test; SDK değildir |
| Tutarlılık denetimi | `tools/check_blueprint.py` | Bağlantı, kural kimliği, enum ve JSON denetimi |
| Kararlar | `decisions/` | 6 ADR; lisans kabul edildi, diğerleri "Önerildi" |
| Plan | [ROADMAP.md](ROADMAP.md) | 9 faz, iş paketleri, kapılar, durdurma ölçütleri |

```text
Software-Blueprint/
├── standards/      SSS kuralları ve kural dizini
├── provenance/     atıf, sözleşme, katalog, kanıt, iz
├── architecture/   depo düzeni, SDK tasarımı, veri modeli, tehdit modeli
├── decisions/      mimari karar kayıtları (ADR)
├── agents/         ajan için keşif ve iş akışı
├── research/       ilgili çalışmalar, deney protokolü, yayın planı
├── adoption/       geçiş yordamı ve vakalar
├── templates/      pyproject, CI, kayıt ve istem şablonları
├── schemas/        JSON şemaları ve örnek kayıtlar
├── prototypes/     çalıştırılmış belirtim ve testleri
└── tools/          tutarlılık denetleyicisi
```

Neyin gerçekten çalıştırıldığı ya da kaynağından okunduğu, neyin v0.1'den doğrulanmadan aktarıldığı [VERIFICATION.md](VERIFICATION.md) içinde ayrılmıştır. Sürümler arası değişiklikler [CHANGELOG.md](CHANGELOG.md) içindedir.

## Okuma yolları

**Standardı kendi deposuna uygulayacak kişi.** [Kural dizini](standards/00_rule_index.md) → `standards/` → [şablonlar](templates/01_bootstrap.md) → [geçiş](adoption/01_migration.md).

**Karar verecek kişi.** Bu dosya → [ROADMAP.md](ROADMAP.md) → [decisions/README.md](decisions/README.md) → [VERIFICATION.md](VERIFICATION.md).

**Uygulayacak kişi ya da ajan.** [AGENTS.md](AGENTS.md) içindeki görev tablosu hangi fazda hangi belgelerin okunacağını söyler.

**Araştırmacı.** [İlgili çalışmalar](research/01_related_work.md) → [deney protokolü](research/02_experiments.md) → [yayın stratejisi](research/03_paper.md).

## Belgeler

<details>
<summary>Bütün belgelerin dizini (43 belge)</summary>

| Belge | İçerik |
|---|---|
| [AGENTS.md](AGENTS.md) | Ajan kuralları, görev–belge eşlemesi, durdurma koşulları |
| [ROADMAP.md](ROADMAP.md) | Fazlar, iş paketleri, kapılar, durdurma ölçütleri, riskler |
| [GLOSSARY.md](GLOSSARY.md) | Terimler ve İngilizce karşılıkları |
| [CHANGELOG.md](CHANGELOG.md) | Sürümler arası değişiklikler |
| [VERIFICATION.md](VERIFICATION.md) | Doğrulama defteri |
| [REFERENCES.md](REFERENCES.md) | Kaynaklar ve denetim durumları |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Katkı rehberi |
| [SECURITY.md](SECURITY.md) | Güvenlik açığı bildirimi |
| [architecture/01_repository.md](architecture/01_repository.md) | Depo düzeni, bağımlılık katmanları |
| [architecture/02_sdk_design.md](architecture/02_sdk_design.md) | Bileşen sözleşmeleri, CLI, politikalar |
| [architecture/03_data_model.md](architecture/03_data_model.md) | Kimlikler, enum değerleri, durum makineleri, tanı kodları |
| [architecture/04_threat_model.md](architecture/04_threat_model.md) | Varlıklar, güven sınırları, tehditler ve önlemler |
| [decisions/README.md](decisions/README.md) | ADR dizini |
| [decisions/ADR-0001-name-and-license.md](decisions/ADR-0001-name-and-license.md) | Paket adı ve lisans |
| [decisions/ADR-0002-integration-modes.md](decisions/ADR-0002-integration-modes.md) | Üç bütünleştirme kipi |
| [decisions/ADR-0003-catalog-storage.md](decisions/ADR-0003-catalog-storage.md) | Kataloğun saklanması |
| [decisions/ADR-0004-canonical-json.md](decisions/ADR-0004-canonical-json.md) | Kanonik JSON profili |
| [decisions/ADR-0005-python-support.md](decisions/ADR-0005-python-support.md) | Python destek matrisi |
| [decisions/ADR-0006-build-backend.md](decisions/ADR-0006-build-backend.md) | Derleme arka ucu |
| [standards/00_rule_index.md](standards/00_rule_index.md) | Bütün SSS kuralları |
| [standards/01_python.md](standards/01_python.md) | Kod ve API |
| [standards/02_numerics.md](standards/02_numerics.md) | Sayısal matematik |
| [standards/03_testing_vv.md](standards/03_testing_vv.md) | Test, doğrulama, geçerleme |
| [standards/04_release_security.md](standards/04_release_security.md) | Paketleme, CI, sürüm, güvenlik |
| [standards/05_docs_governance.md](standards/05_docs_governance.md) | Belgeleme, ADR, veri, yönetişim |
| [provenance/01_citations.md](provenance/01_citations.md) | Dekoratör ve atıf katmanı |
| [provenance/02_contracts.md](provenance/02_contracts.md) | Yöntem sözleşmesi, üç değerli mantık |
| [provenance/03_registry.md](provenance/03_registry.md) | Statik tarama, katalog, sorgu |
| [provenance/04_evidence.md](provenance/04_evidence.md) | İddia, kanıt, kapsam cebiri |
| [provenance/05_tracing.md](provenance/05_tracing.md) | Çıktıya özgü soy |
| [provenance/06_quantitative.md](provenance/06_quantitative.md) | Sertifikalı hata sınırı (araştırma) |
| [provenance/07_revalidation.md](provenance/07_revalidation.md) | Geçersizleşme ve yeniden doğrulama (araştırma) |
| [provenance/08_interop.md](provenance/08_interop.md) | PROV, RO-Crate, CFF, rapor |
| [agents/01_discovery.md](agents/01_discovery.md) | Ajan için yöntem keşfi |
| [agents/02_workflow.md](agents/02_workflow.md) | Roller, görev döngüsü, izinler |
| [research/01_related_work.md](research/01_related_work.md) | İlgili çalışmalar, hipotezler, tarama protokolü |
| [research/02_experiments.md](research/02_experiments.md) | E1–E5 deneyleri |
| [research/03_paper.md](research/03_paper.md) | Makale hedefleri ve iddia kaydı |
| [adoption/01_migration.md](adoption/01_migration.md) | Kütüphanelere geçiş adımları |
| [adoption/02_case_studies.md](adoption/02_case_studies.md) | Dört bilimsel vaka |
| [templates/01_bootstrap.md](templates/01_bootstrap.md) | `pyproject.toml`, CI, ilk testler |
| [templates/02_records.md](templates/02_records.md) | ADR, RFC, PR ve teslim şablonları |
| [templates/03_agent_prompts.md](templates/03_agent_prompts.md) | Altı ajan istemi |

</details>

## Normatif sözcükler

**MUST** zorunludur. **SHOULD** güçlü öneridir; sapma bir ADR ile gerekçelendirilir. **MAY** isteğe bağlıdır. Önerilen API ve komutlar uygulama hedefidir; `prototypes/` dışındaki kod örnekleri çalıştırılmamış tasarım örnekleridir.

## Başarı ölçütleri

- Yeni yöntem, var olanı yinelemeden ve açık bir matematiksel sözleşmeyle eklenir.
- Public API iç uygulamadan ayrılır; wheel ve sdist temiz ortamda doğrulanır.
- Kaynak kaydı, varsayım, kanıt ve uygulama sürümü otomatik denetlenir.
- Ajan deponun tamamını okumadan ilgili yöntemleri bulur. Daha az belirteç ve daha yüksek başarı yalnızca denetimli deneyle iddia edilir.
- Bilinmeyen `unknown` kalır. Hiçbir puan, etiket ya da biçimsel ispat tek başına fiziksel geçerlilik anlamına gelmez.
- Doğrulanmamış bir iddia sürüm özelliği olarak sunulmaz.

## Yol haritası

SDK henüz yazılmamıştır. Uygulama [ROADMAP.md](ROADMAP.md) içindeki P0–P8 fazlarını izler; P0 için paket adı, Python matrisi ve derleme arka ucu kararları ([decisions/README.md](decisions/README.md)) beklenmektedir. İlk PR yalnızca iskeleti, CI'ı ve kabul edilmiş ADR'leri içerir; birden çok faz tek commit'te birleştirilmez.

## Katkı

Hata bildirimi, kural önerisi ve düzeltmeler için [CONTRIBUTING.md](CONTRIBUTING.md) belgesine bakın. Güvenlik açıkları [SECURITY.md](SECURITY.md) içindeki yolla bildirilir.

## Atıf ve lisans

Atıf bilgisi [CITATION.cff](CITATION.cff) dosyasındadır; GitHub bunu deponun sağ sütununda "Cite this repository" olarak gösterir. Depo [BSD-3-Clause](LICENSE) lisansı altındadır.
