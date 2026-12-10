<p align="center">
  <img src="assets/banner.svg" alt="YKN: You Know Nothing" width="100%">
</p>

# YKN

**You Know Nothing: neyi bildiğini, neye dayanarak bildiğini ve neyi henüz bilmediğini kaydeden aksiyomatik araştırma belleği.**

[![CI](https://github.com/ayberkdt/YKN/actions/workflows/ci.yml/badge.svg)](https://github.com/ayberkdt/YKN/actions/workflows/ci.yml)
[![Lisans: BSD-3-Clause](https://img.shields.io/badge/lisans-BSD--3--Clause-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)
![Durum: tasarım v0.2](https://img.shields.io/badge/durum-tasar%C4%B1m%20v0.2-orange.svg)

> **Durum.** Sürüm 0.2, 10 Aralık 2026; bellek katmanı 11 Aralık 2026'da eklendi ve yayımlanmamıştır. Bu depo önerilen bir tasarım, çalıştırılmış belirtim örnekleri ve uygulama talimatlarıdır. Çalışan bir ürün, yürütülmüş bir deney ya da yeni bir bilimsel sonucun ispatı değildir.

## Neden

Araştırmada zamanın büyük kısmı daha önce bulunmuş bir şeyi yeniden bulmaya gider: hangi kaynağın hangi ifadesi kullanılmıştı, bu işlev hangi sonuca dayanıyordu, bu yol daha önce denenip neden bırakılmıştı. YKN'nin başlangıç varsayımı adındadır: kaydedilmemiş ve dayanağı gösterilmemiş hiçbir şey bilinmiyor sayılır.

Yöntem Lean'den ödünç alınmıştır. Her not bir bildirimdir, dayandığı notları sürümüyle anar, dayanak çizgesi döngüsüzdür ve gösterilmemiş adım gizlenemez: üzerine kurulan her not onu taşır. Lean'den farkı da açıktır: YKN ispatı değil, notların **yapısını** denetler.

Depo üç katmandan oluşur ve hepsi [tek veri modelini](architecture/03_data_model.md) kullanır:

| Katman | Yanıtladığı soru | Yer |
|---|---|---|
| **Bellek** | Ne biliyoruz, neye dayanıyor, ne denendi? | [memory/](memory/01_axiomatic_notes.md) |
| **Kanıt** | Bu iddia hangi sürüm ve kapsamda destekleniyor? | [provenance/](provenance/04_evidence.md) |
| **Standart (SSS)** | Bilimsel Python kodu nasıl yazılır ve denetlenir? | [standards/](standards/00_rule_index.md) |

## Hızlı başlangıç

```powershell
git clone https://github.com/ayberkdt/YKN.git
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

Son iki komut depo kökünde koşulur. Üçüncü komut belirtim örneklerini sınar (130 test). Dördüncüsü belgelerin kendi içinde tutarlı olduğunu denetler ve yalnızca standart kütüphaneyi kullanır.

## Bir örnek

[prototypes/notes.py](prototypes/notes.py) not çekirdeğidir: bağımlılıksız, tek dosya. Bir sonuç neye dayandığını söyler; durumu saklanmaz, sorulduğunda türetilir.

```python
from notes import dependents, footprint, standing

store = [
    {"id": "example.stats.iid_sample", "kind": "axiom", "rev": 1, "basis": "assumption",
     "statement": "X_i are i.i.d. with mean mu and finite variance."},
    {"id": "example.stats.sample_mean", "kind": "definition", "rev": 1,
     "statement": "m = (X_1 + ... + X_n) / n."},
    {"id": "example.stats.mean_unbiased", "kind": "result", "rev": 1, "statement": "E[m] = mu.",
     "uses": ["example.stats.iid_sample@1", "example.stats.sample_mean@1"]},
]

standing(store, "example.stats.mean_unbiased")             # ('grounded', [])
footprint(store, "example.stats.mean_unbiased")["axioms"]  # ['example.stats.iid_sample@1']
dependents(store, "example.stats.iid_sample")              # ['example.stats.mean_unbiased']

store.append({**store[0], "rev": 2, "statement": "X_i are exchangeable."})  # yeni sürüm; eskisi durur
standing(store, "example.stats.mean_unbiased")
# ('stale', ['example.stats.mean_unbiased@1 pins example.stats.iid_sample@1; current is @2'])
```

`grounded`, dayanak zincirinin eksiksiz yazıldığını söyler; ifadenin doğru olduğunu söylemez. Bu örnek `prototypes/` dizininde Python 3.12.1 ile çalıştırılmıştır. Kurallar ve gerekçeleri [memory/01_axiomatic_notes.md](memory/01_axiomatic_notes.md) içindedir.

## Kendi çalışmanda kullanmak

Hiçbir katman belirli bir kütüphaneye ya da alana bağlı değildir.

1. **Not tutmaya başlamak.** [Kayıt alışkanlığı](memory/02_capture.md) ne zaman hangi notun yazılacağını ve ilk iki haftada faydanın nasıl ölçüleceğini anlatır. Altyapı bu ölçümden sonra kurulur.
2. **Kodu bağlamak.** Yöntemleri kimliği ve kaynağıyla işaretlemek için [üç bütünleştirme kipinden](decisions/ADR-0002-integration-modes.md) biri seçilir: yan dosya, kopyalanan tek dosyalık [shim](prototypes/scimeta_shim.py) ya da SDK bağımlılığı.
3. **Standardı uygulamak.** [Kural dizininden](standards/00_rule_index.md) deponuza uyan kuralları seçin; `pyproject.toml`, CI ve ilk testler [şablonlarda](templates/01_bootstrap.md) hazırdır.

Var olan bir kütüphaneyi geçirme yordamı [adoption/01_migration.md](adoption/01_migration.md) içindedir. Oradaki ve [vaka çalışmalarındaki](adoption/02_case_studies.md) Kozmos, Uncertis, RPL ve Toporlogy bölümleri yazarın kendi kütüphanelerine ait örneklerdir; kendi deponuz için okumanız gerekmez.

## Depoda ne var

| Tür | Yer | Durum |
|---|---|---|
| Normatif kurallar | `memory/`, `standards/`, `provenance/`, [AGENTS.md](AGENTS.md) | 65 kural, [dizinde](standards/00_rule_index.md) |
| Veri modeli ve şemalar | [architecture/03_data_model.md](architecture/03_data_model.md), `schemas/` | 5 şema, örnekleriyle doğrulanmış |
| Çalıştırılmış belirtim | `prototypes/` | 8 modül, 130 test; ürün değildir |
| Tutarlılık denetimi | `tools/check_blueprint.py` | Bağlantı, kural kimliği, enum ve JSON denetimi |
| Kararlar | `decisions/` | 9 ADR; lisans ve ad kabul edildi, diğerleri "Önerildi" |
| Plan | [ROADMAP.md](ROADMAP.md) | Bellek fazları M0–M3, SDK fazları P0–P8 |

```text
YKN/
├── memory/         aksiyomatik notlar, kayıt alışkanlığı, depo ve erişim
├── provenance/     atıf, sözleşme, katalog, kanıt, iz
├── standards/      SSS kuralları ve kural dizini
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

Neyin gerçekten çalıştırıldığı ya da kaynağından okunduğu, neyin doğrulanmadan aktarıldığı [VERIFICATION.md](VERIFICATION.md) içinde ayrılmıştır. Sürümler arası değişiklikler [CHANGELOG.md](CHANGELOG.md) içindedir.

## Okuma yolları

**Not tutmaya başlayacak kişi.** [Aksiyomatik notlar](memory/01_axiomatic_notes.md) → [kayıt alışkanlığı](memory/02_capture.md) → [prototypes/notes.py](prototypes/notes.py).

**Karar verecek kişi.** Bu dosya → [ROADMAP.md](ROADMAP.md) → [decisions/README.md](decisions/README.md) → [VERIFICATION.md](VERIFICATION.md).

**Uygulayacak kişi ya da ajan.** [AGENTS.md](AGENTS.md) içindeki görev tablosu hangi fazda hangi belgelerin okunacağını söyler.

**Standardı kendi deposuna uygulayacak kişi.** [Kural dizini](standards/00_rule_index.md) → `standards/` → [şablonlar](templates/01_bootstrap.md) → [geçiş](adoption/01_migration.md).

## Belgeler

<details>
<summary>Bütün belgelerin dizini (50 belge)</summary>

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
| [memory/01_axiomatic_notes.md](memory/01_axiomatic_notes.md) | Not türleri, altı bellek kuralı, türetilen durum |
| [memory/02_capture.md](memory/02_capture.md) | Ne zaman not yazılır, oturum, ilk ölçüm |
| [memory/03_store_and_retrieval.md](memory/03_store_and_retrieval.md) | Dosyalar ve dizin, kesin ve yaklaşık yol, bağlam paketi |
| [memory/04_deferred.md](memory/04_deferred.md) | Ertelenen teknikler ve açılma koşulları |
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
| [decisions/ADR-0007-product-scope.md](decisions/ADR-0007-product-scope.md) | Ürün adı (YKN) ve üç katman |
| [decisions/ADR-0008-notes-as-files.md](decisions/ADR-0008-notes-as-files.md) | Notlar dosyadır, dizin türevdir |
| [decisions/ADR-0009-python-first.md](decisions/ADR-0009-python-first.md) | Önce Python; yerel dil ölçümle |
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

- Bir sonucun neye dayandığı, bir değişikliğin neyi etkilediği ve bir yolun daha önce denenip denenmediği not okunarak yanıtlanır; yeniden keşfedilmez.
- Yeni yöntem, var olanı yinelemeden ve açık bir matematiksel sözleşmeyle eklenir.
- Kaynak kaydı, varsayım, kanıt ve uygulama sürümü otomatik denetlenir.
- Daha kısa yanıt süresi, daha az belirteç ve daha yüksek başarı yalnızca ölçümle iddia edilir.
- Bilinmeyen `unknown` kalır. Hiçbir puan, etiket, `grounded` durumu ya da biçimsel ispat tek başına fiziksel geçerlilik anlamına gelmez.
- Doğrulanmamış bir iddia sürüm özelliği olarak sunulmaz.

## Yol haritası

İlk adım yazılım değil ölçümdür: [M0](ROADMAP.md) iki hafta boyunca düz dosyalarla not tutmanın işe yarayıp yaramadığını sınar. Ardından not denetimi komutu (M1), dizin ve arama (M2), bağlam paketi (M3) gelir. SDK fazları P0–P8 bunlara bağlanır; birden çok faz tek commit'te birleştirilmez.

## Katkı

Hata bildirimi, kural önerisi ve düzeltmeler için [CONTRIBUTING.md](CONTRIBUTING.md) belgesine bakın. Güvenlik açıkları [SECURITY.md](SECURITY.md) içindeki yolla bildirilir.

## Atıf ve lisans

Atıf bilgisi [CITATION.cff](CITATION.cff) dosyasındadır; GitHub bunu deponun sağ sütununda "Cite this repository" olarak gösterir. Depo [BSD-3-Clause](LICENSE) lisansı altındadır.
