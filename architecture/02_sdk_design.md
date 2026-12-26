# SDK: public yüzey ve bileşen sözleşmeleri

## Temel karar

Üstveri bildirmek, kaynağı denetlemek, dizin kurmak, test koşturmak ve raporlamak ayrı işlemlerdir ve ayrı zamanlarda çalışır. Dekoratör yalnızca bildirir; geri kalan her şey CLI komutuyla ya da açık bir API çağrısıyla başlar. İzleme, kullanıcının açtığı bir oturumla çalışır ve varsayılan olarak kapalıdır.

```python
from scievidence import infrastructure, scientific_method, source
from scievidence.catalog import Catalog
from scievidence.evidence import EvidencePolicy
from scievidence.tracing import ScientificSession
```

Bu adlar öneridir; paket adı geçicidir ([ADR-0001](../decisions/ADR-0001-name-and-license.md)). Kök `__init__.py` yalnızca üç dekoratörü dışa aktarır; diğer sınıflar alan paketlerinin public yüzeyinden alınır.

## Bileşen sözleşmeleri

| Bileşen | Girdi | Çıktı | Yapmaması gereken |
|---|---|---|---|
| Atıf deposu | Yerel kaynak kayıtları | Kimlik ve konum | İçe aktarmada ağa çıkmak |
| Dekoratör | Sabit üstveri | Aynı çağrılabilir nesne | Hesap ya da doğrulama başlatmak |
| Statik tarayıcı | Kaynak ağacı | Bildirimler ve tanılar | Proje kodunu içe aktarmak |
| Katalog | Doğrulanmış kayıtlar | Süzülmüş, sürümlü yanıt | Kod ya da test sonucu üretmek |
| Koşul denetleyicisi | Veri ve iddialar | `pass`, `fail`, `unknown`, `not_applicable` | Sezgiyi güvence olarak sunmak |
| Kanıt deposu | Özetli dosyalar | Kapsamlı destek ve çelişki | Geçen testten fiziksel doğruluk çıkarmak |
| İz | Açık işlemler ve tutamaçlar | Koşu olay çizgesi | Kaydetmediği akışı eksiksiz saymak |
| Güvence | Çizge ve sınırlar | Kapsamlı sonuç durumu | Ampirik hatayı deterministik sınır yapmak |
| Raporlama | Salt okunur anlık görüntü | JSON, BibTeX, Markdown, RO-Crate | Kanıtı değiştirmek |

## Yapılandırma

Proje ayarları `pyproject.toml` içindedir; ayrı bir yapılandırma dosyası yoktur.

Pakette tablo adı `[tool.ykn]`dir (ADR-0007); `[tool.scievidence]` okunmaz, yalnızca uyarı verir. Bilinmeyen anahtar ve yanlış tür kullanım hatasıdır, bütün yollar proje dizinine görelidir ve dışına çıkamaz. YKN not deposu için `notes`, kod kataloğunun yolu için `catalog` anahtarını (P2; varsayılan `.science/catalog.json`), koşu dizini için `runs` anahtarını (P4; varsayılan `.science/runs`) ve konu sürümüne durağan çağrı kapanışını ekleyen `static-dependencies` mantıksal anahtarını (deneysel, varsayılan `false`; [kanıt modeli](../provenance/04_evidence.md)) ekler (`src/ykn/_core/config.py`). `accepted-common-causes` ve `withdrawn-assumptions` yol değil ad listesidir: ilki yöntem ile oracle'ın paylaştığı ve sahibin kabul ettiği bağımlılıkları, ikincisi artık dayanılmayan bağımlılık ve koşulları yazar ([ADR-0023](../decisions/ADR-0023-common-causes.md)). Bir ad iki listede birden bulunamaz. `compositions`, bileşen iddialarından bütünün iddiasını çıkaran belgelerin ([ADR-0029](../decisions/ADR-0029-composition.md)), `doubts` kayıtlı şüphelerin ([ADR-0030](../decisions/ADR-0030-assurance-case.md)) dosya kalıplarıdır. `theories`, kuram dosyalarını ya da onları içeren dizinleri adlandırır ([ADR-0045](../decisions/ADR-0045-theories.md)); `ykn check --offline` ve `ykn doctor` onları da denetler.

```toml
[tool.scievidence]
roots = ["src/uncertis"]              # taranacak kaynak kökleri
decorator-modules = ["_scimeta"]      # dekoratörlerin geldiği modül adları
sidecars = ["science/*.method.json"]  # M0 yan bildirimleri
references = ["bibliography/references.json"]
policy = "development"                # development | release
public-manifest = "api_snapshot.json"
```

## Kalıcılık

İlk fazlarda değişmez veri sınıfları, JSON dosyaları ve belirlenimci sıralama yeterlidir. Bellekteki `dict[str, MethodSpec]` bir görünümdür; yetkili biçim diskteki kanonik şemadır. Kanıt olayları yalnızca eklemeli bir günlükte tutulur; türetilmiş dizinler günlükten yeniden kurulur. Eşzamanlı yazımda dosya atomik yeniden adlandırmayla yerine konur; yarım yazılmış dosya okunmaz. P3 düzeni: `.science/evidence/events/EE-*.json` (olay başına bir dosya, adı içerikten türetilir), `.science/evidence/artifacts/<sha256>.<uzantı>` (ham çıktılar), `.science/evidence/checkpoints/CP-*.json` (hangi olayların bulunduğu, [ADR-0028](../decisions/ADR-0028-log-checkpoints.md)) ve türetilmiş `.science/evidence/index.json`; dizin silinirse ya da günlük özeti değişirse yeniden kurulur ([src/ykn/evidence/store.py](../src/ykn/evidence/store.py)). P4 düzeni: koşu başına bir `.science/runs/<run_id>.json` dosyası; şemaya ve çizge kurallarına uymayan koşu yazılmaz ve okunmaz, dizin Git'e girmez ([src/ykn/tracing/runs.py](../src/ykn/tracing/runs.py)).

Salt okunur SQLite modeli ve çizge veritabanı için karar ölçütü [provenance/03_registry.md](../provenance/03_registry.md) içindedir.

## Hatalar

Her hata sınıfı bir tanı kodu taşır ([veri modeli](03_data_model.md)).

| Sınıf | Kodlar | Ne zaman |
|---|---|---|
| `SchemaError` | `SE1xxx` | Kayıt biçimi geçersiz |
| `UnknownReference`, `ConflictingLinks` | `SE2xxx` | Atıf tutarsızlığı |
| `UnsupportedDeclaration`, `DuplicateMethodId`, `StaleCatalog` | `SE3xxx` | Tarama ve dizin |
| `EvidenceMismatch` | `SE4xxx` | Kanıt dosyası, sürüm ya da kapsam |
| `IncompleteTrace` | `SE5xxx` | İz |
| `InvalidCertificate` | `SE6xxx` | Nicel sınır |

Kullanıcı girdisi hataları `ValueError` ya da `TypeError`dan türer. İsteğe bağlı ekstra kurulu değilse bağdaştırıcı kurulum komutunu söyleyen bir hata verir; taban paketin içe aktarılması başarısız olmaz.

## CLI

```bash
scievidence catalog build --root . --output .science/catalog.json
scievidence catalog check
scievidence check --offline --policy development
scievidence method find --operation uq.covariance.propagate --limit 8 --json
scievidence method show example.uq.linear_covariance --detail conditions --json
scievidence refs verify --online --cache .science/cache
scievidence evidence audit --policy release --output audit.json
scievidence impact --changed changed.json --json   # P7'de: python -m ykn.experimental revalidate impact
```

Pakette `ykn check` bayraksız olarak not deposunu denetler (M1); `ykn check --offline` yapılandırılmış atıf ve not denetimlerini koşar ([atıf katmanı](../provenance/01_citations.md)). P4 ile `ykn trace show RUN --json` ve `ykn trace lineage RUN [OUTPUT] [--scope executed|output_lineage] --json` eklenmiştir; eksik izin soy raporu çıkış kodu `3` ile döner ([yürütme izi](../provenance/05_tracing.md)). P5 ile `ykn export --format ... --output DIZIN` (salt okunur dışa aktarma paketi, PROV ve RO-Crate eşlemesi `partial` etiketli; [birlikte çalışabilirlik](../provenance/08_interop.md)), `ykn method questions` ve `ykn workflow list|show|plan` eklenmiştir ([ajan için keşif](../agents/01_discovery.md)). P6.2'nin sertifika denetleyicisi (`ykn.experimental.certificate.check_certificate`) yalnızca Python API'si olarak vardır; tasarım belgeleri bir komut tanımlamadığı için CLI'a eklenmemiştir ve kararlılık sözü taşımaz ([nicel güvence](../provenance/06_quantitative.md)). Yukarıdaki `impact --changed` satırı P7'de `ykn` komutu olarak eklenmedi: `ykn impact <kimlik>` M1'den beri notun bağımlılarını verir ve kararlı CLI deneysel ad alanını içe aktaramaz. Etki çözümlemesi ve yeniden doğrulama planı deneysel modül komutudur: `python -m ykn.experimental revalidate impact --graph G.json --changed C.json [--certified]`, `revalidate plan ... --actions A.json [--strategy greedy|exact|full_suite] [--mandatory-full-suite]` ve `revalidate assess ... --outcomes O.json` (yalnızca `green` için çıkış 0; [yeniden doğrulama](../provenance/07_revalidation.md)).

Makine çıktısı standart çıktıya JSON, günlük standart hataya yazılır. Her yanıt `schema_version`, `catalog_digest`, `truncated`, `next_cursor` ve `warnings` alanlarını taşır. Çıkış kodları: `0` başarı, `1` politika ihlali, `2` kullanım ya da şema hatası, `3` işlem tamamlanamadı. Ağ kullanan komut bunu bayrağında taşır. Girdi JSON'u için boyut, derinlik, yol ve URL sınırları uygulanır ([SSS-SEC-004](../standards/04_release_security.md)).

Ajan bütünleştirmesi bu CLI ile başlar. `ykn mcp` ve `ykn lsp` onun üzerinde ince bağdaştırıcılardır: yanıtı komutlar verir, sunucular yalnızca protokolü konuşur ([ADR-0053](../decisions/ADR-0053-connections.md)).

## İki politika

| Denetim | `development` | `release` |
|---|---|---|
| Sınıflandırılmamış public simge | Uyarı | Hata |
| Tanımsız `reference_id`, yinelenen kimlik | Hata | Hata |
| Konumu olmayan bağlantı | Uyarı | Hata (`SE2003`) |
| `review: pending` | Kabul | Sürüm iddia kümesindeki yöntemde hata |
| Eksik ya da bayat gerekli kanıt | Uyarı | Hata |
| `self_declared` kanıt | Kabul | Gereksinimi karşılamaz |
| HMAC tasdiki doğrulanmayan `ci_attested` kanıt (`SE4012`) | Uyarı | Hata; kayıt `self_declared` sayılır |
| İnceleme belgesi olmayan ya da uyuşmayan `independently_reviewed` kanıt (`SE4013`) | Uyarı | Hata; kayıt `self_declared` sayılır |
| Doğrulama çalışması gerektirip koşu dosyasında çalışma verisi olmayan kayıt (`SE4015`, [ADR-0018](../decisions/ADR-0018-order-verification.md)) | Uyarı | Hata; kayıt sayılmaz |
| Geçen ama çalışma hükmü `conditional` olan kayıt: bağımsızlık ya da ilişki beyanı yok (`SE4016`, [ADR-0021](../decisions/ADR-0021-scoped-assurance.md)) | Uyarı | Hata; kayıt sayılmaz |
| Bağımsızlığını beyan etmeyen geçen `independent_numerical_test` kaydı: oracle ya da paylaşılan bağımlılık listesi yok (`SE4017`, [ADR-0023](../decisions/ADR-0023-common-causes.md)) | Uyarı | Hata; kayıt sayılmaz |
| Aralık beyan eden geçen `independent_numerical_test` kaydı (`SE4023`, [ADR-0033](../decisions/ADR-0033-tested-ranges.md)) | Uyarı; kayıt sayılmaz | Hata; kayıt sayılmaz |
| Tek bir paylaşılan bağımlılığa dayanan destek (`SE4018`, [ADR-0023](../decisions/ADR-0023-common-causes.md)) | Uyarı | Hata |
| Bir kontrol noktasının, koşu bildiriminin ya da beklenen başın listelediğini yitirmiş günlük (`SE4019`, [ADR-0028](../decisions/ADR-0028-log-checkpoints.md)) | Hata; hiçbir iddia `supported` olmaz | Hata; hiçbir iddia `supported` olmaz |
| Kaydı olmayan başarısız koşu (`SE4020`, [ADR-0028](../decisions/ADR-0028-log-checkpoints.md)) | Uyarı; iddiaya karşı sayılır | Hata; iddiaya karşı sayılır |
| Tutmayan bileşim (`SE4021`, [ADR-0029](../decisions/ADR-0029-composition.md)) | Uyarı | Hata |
| Açık şüphe (`SE4022`, [ADR-0030](../decisions/ADR-0030-assurance-case.md)) | Uyarı; iddia `supported` olmaz | Hata; iddia `supported` olmaz |
| Desteklenen iddianın bugünkü kodda hüküm vermemiş işaretli testi ya da bugünkü içeriğiyle hiç toplanmamış test dosyası (`SE4024`, [ADR-0037](../decisions/ADR-0037-run-manifest.md)) | Uyarı | Hata |
| Hangi durumlar için kurulduğunu söylemeyen iddia (`SE4025`, [ADR-0041](../decisions/ADR-0041-claims-name-their-cases.md)) | Uyarı; testle `supported` olmaz | Hata; testle `supported` olmaz |
| Koşulu `unknown` yöntem | Kabul | Kabul; `supported` sayılmaz |
| Kirli çalışma ağacı | Kabul | Hata |

## MVP'de bulunmayanlar

Dekoratör için metasınıf, çizge veritabanı, gömme sunucusu, dağıtık olay yolu, zorunlu LLM bağımlılığı, özel ORM ve web sunucusu MVP'de yoktur. Kanıt motoru yöntemleri kendiliğinden ispatlamaya çalışmaz. SDK'yı kurmayan kullanıcı, dışa aktarılmış statik kataloğu düz JSON olarak okuyabilir.
