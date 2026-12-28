# SDK: dışarıya açık yüzey

Bir projenin YKN'den gördüğü her şey buradadır: Python'dan çağrılanlar, komutlar, yanıtın biçimi, ayarlar ve iki politika. İçerideki parçalar [mimaride](01_repository.md) anlatılır.

## Temel karar

Üstveri bildirmek, kaynağı denetlemek, dizin kurmak, test koşturmak ve raporlamak ayrı işlemlerdir ve ayrı zamanlarda çalışır. Dekoratör yalnızca bildirir; geri kalan her şey bir komutla ya da açık bir çağrıyla başlar. İzleme, kullanıcının açtığı bir oturumla çalışır ve varsayılan olarak kapalıdır. `import ykn` ağa çıkmaz, dosya yazmaz, depo taramaz.

## Python'dan

| Nereden | Ne | Ne işe yarar |
|---|---|---|
| `ykn` | `source`, `scientific_method`, `infrastructure` | İşleve üstveri yazar ve aynı işlevi geri verir. Kök paketin dışa verdiği başka bir şey yoktur |
| `ykn.evidence.pytest_plugin` | `observe`, `observe_scenario`, `observe_study` ve `observe_order` gibi yakınları, `cover`, `falsify`, `prove_formula` | İşaretli testin içinde: ne koşuldu, hangi sayılar çıktı, ne ispatlandı ([kanıt](../provenance/04_evidence.md)) |
| `ykn.tracing` | `ScientificSession` | Bir koşuyu izler ([yürütme izi](../provenance/05_tracing.md)) |
| `ykn.theory` | `load`, `derive`, `frontier`, `corrections` | Kuramı programdan sormak için; önerilmiş kararlara dayanır, değişebilir |
| `ykn.experimental` | Sınır sertifikası, etki, plan | Kararlılık sözü yok |

Paketi çalışma zamanında istemeyen proje `ykn`'yi yalnızca geliştirme ortamına kurar: sözleşmeler ve iddialar kodun yanındaki dosyalarda durabilir ([atıf katmanı](../provenance/01_citations.md)).

## Komutlar

| Komut | Yanıtladığı soru |
|---|---|
| `ykn start`, `ykn test` | İlk iddiam nasıl olur? Ne gösterildi, ne eksik? ([ilk adımlar](../adoption/00_first_steps.md)) |
| `ykn graph` | Kodda ne neye dayanıyor? |
| `ykn read` | Bu işlev hangi formülü hesaplıyor, makaledeki mi? ([okuma](../adoption/05_reading_code.md)) |
| `ykn docs` | İşlevler, açıklamalarındaki formülü mü hesaplıyor? ([okuma](../adoption/05_reading_code.md#açıklamadaki-formülü-tutuyor-mu)) |
| `ykn slips` | Kod nerede kendisiyle çelişiyor? ([okuma](../adoption/05_reading_code.md#formül-yoksa)) |
| `ykn theory` | Sonuç hangi varsayımlardan çıkıyor, kod onu mu hesaplıyor? ([kuramlar](../adoption/03_theories.md)) |
| `ykn why`, `ykn impact` | Bu neye dayanıyor? Bir varsayım düşerse ne düşer? |
| `ykn verification` | Kapsamın hangi parçası gösterildi? Söyleyebilir miyim? Karşısında ne var? |
| `ykn evidence` | Kayıtlar iddiaları destekliyor mu? Günlükten bir şey silindi mi? |
| `ykn catalog`, `ykn method`, `ykn scan` | Hangi yöntemler var, neyi varsayıyorlar? ([ajan için keşif](../agents/01_discovery.md)) |
| `ykn refs` | Kaynaklar gerçek mi? Ağa çıkan tek komut, o da `--online` ile |
| `ykn show`, `ykn search`, `ykn index`, `ykn bundle`, `ykn memory` | Notlarda ne var? `memory` isteğe bağlı Rust paketini ister ([bellek](../memory/03_store_and_retrieval.md)) |
| `ykn trace` | Bu çıktı hangi çağrılardan geçti? |
| `ykn workflow` | Bu iş hangi adımlardan oluşur? Hiçbirini koşturmaz |
| `ykn export` | Okuyucuya verilecek paket ([birlikte çalışabilirlik](../provenance/08_interop.md)) |
| `ykn init`, `ykn check`, `ykn doctor` | Ayarlar kurulu mu, dosyalarda yanlış var mı? |
| `ykn mcp`, `ykn lsp` | Aynı yanıtlar ajana ve düzenleyiciye ([bağlantılar](../adoption/04_connections.md)) |

Hangi komutun projenin kodunu çalıştırdığı ve nereye yazdığı [mimarideki tablodadır](01_repository.md#ne-çalışır-nereye-yazılır).

## Yanıt

Her komut metin yazar; `--json` ile aynı yanıtı veri olarak verir. JSON standart çıktıya, günlük ve uyarılar standart hataya gider. JSON yanıtı `schema_version`, `truncated`, `next_cursor` ve `warnings` alanlarını, katalogdan yanıtlayan komutlar ayrıca `catalog_digest` alanını taşır.

| Çıkış kodu | Anlamı |
|---|---|
| `0` | Başarı. Satırlarında `unknown` olan bir sorgu da başarıdır |
| `1` | Politika ihlali: gösterilmeyen iddia, farklı çıkan formül, çıkmayan sonuç |
| `2` | Yanlış kullanım ya da biçimi bozuk kayıt |
| `3` | İşlem tamamlanamadı: okunamayan kaynak, eksik iz, karar verilemeyen karşılaştırma |

Girdi dosyalarının boyutu, derinliği ve yolu sınırlıdır ([SSS-SEC-004](../standards/04_release_security.md)). Projeden gelen metindeki denetim karakterleri uçbirime kaçışlı yazılır ([tehdit modeli](04_threat_model.md)).

## Ayarlar

Hepsi `pyproject.toml` içindeki `[tool.ykn]` tablosundadır; ayrı bir dosya yoktur. Hiçbiri zorunlu değildir. Bilinmeyen anahtar ve yanlış tür hatadır, böylece bir yazım yanlışı denetimi sessizce kapatmaz. Yollar proje dizinine görelidir ve dışına çıkamaz.

| Anahtar | Tür | Anlamı |
|---|---|---|
| `roots` | liste | Taranacak kaynak kökleri |
| `sidecars` | liste | Sözleşme dosyaları, `claims/*.method.json` gibi |
| `claims` | liste | Ayrı iddia dosyaları, `*.claims.json` |
| `theories` | liste | Kuram dosyaları ya da dizinleri ([ADR-0045](../decisions/ADR-0045-theories.md)) |
| `references` | liste | Kaynak kayıtları |
| `notes` | metin | Not deposunun dizini |
| `evidence` | metin | Kanıt günlüğü; varsayılan `.science/evidence` |
| `catalog` | metin | Katalog dosyası; varsayılan `.science/catalog.json` |
| `runs` | metin | İzlenen koşular; varsayılan `.science/runs` |
| `policy` | metin | `development` (varsayılan) ya da `release` |
| `static-dependencies` | mantıksal | Yöntemin sürümüne çağırdığı proje kodunu da katar; `ykn start` açar |
| `compositions` | liste | Bileşim belgeleri ([ADR-0029](../decisions/ADR-0029-composition.md)) |
| `doubts` | liste | Kayıtlı şüpheler ([ADR-0030](../decisions/ADR-0030-assurance-case.md)) |
| `reviewers` | liste | Bağımsız inceleyenlerin adları |
| `accepted-common-causes` | liste | Sahibin kabul ettiği ortak bağımlılıklar ([ADR-0023](../decisions/ADR-0023-common-causes.md)) |
| `withdrawn-assumptions` | liste | Artık dayanılmayan bağımlılıklar ve koşullar; bir ad iki listede birden bulunamaz |
| `decorator-modules` | liste | Dekoratörlerin geldiği modüller; varsayılan `_scimeta` |
| `public-manifest` | metin | Dışarıya açık simgelerin listesi |

```toml
[tool.ykn]
roots = ["src"]
sidecars = ["claims/*.method.json"]
theories = ["theories"]
static-dependencies = true
```

## Kalıcılık

Yetkili olan her zaman diskteki metin dosyasıdır; dizinler ondan yeniden kurulur. Dosya geçici adla yazılıp yerine taşınır, böylece yarım dosya okunmaz.

| Yer | İçinde |
|---|---|
| `.science/evidence/events/EE-*.json` | Olay başına bir dosya; adı içeriğinden türer. Yalnızca eklenir |
| `.science/evidence/artifacts/` | Koşuların ham dosyaları, adları özetleri |
| `.science/evidence/runs/RUN-*.json` | Her koşuda işaretli testlerin ne olduğu ([ADR-0037](../decisions/ADR-0037-run-manifest.md)) |
| `.science/evidence/checkpoints/CP-*.json` | Hangi olayların bulunduğu ([ADR-0028](../decisions/ADR-0028-log-checkpoints.md)) |
| `.science/evidence/index.json` | Türetilmiş dizin; silinirse yeniden kurulur |
| `.science/runs/<run_id>.json` | İzlenen koşular; çizge kurallarına uymayan yazılmaz ve okunmaz |

Salt okunur SQLite modeli ve çizge veritabanı için karar ölçütü [katalog tasarımındadır](../provenance/03_registry.md).

## Hatalar

Her hata bir tanı kodu taşır ([veri modeli](03_data_model.md)).

| Kodlar | Konu | Python sınıfı |
|---|---|---|
| `SE1xxx` | Kaydın biçimi geçersiz | `SchemaError` |
| `SE2xxx` | Atıf tutarsız | `UnknownReference`, `ConflictingLinks` |
| `SE3xxx` | Tarama ve katalog | `UnsupportedDeclaration`, `DuplicateMethodId`, `StaleCatalog` |
| `SE4xxx` | Kanıt: dosya, sürüm, kapsam, çalışma, günlük | `EvidenceMismatch` |
| `SE5xxx` | Yürütme izi | `IncompleteTrace` |
| `SE6xxx` | Sınır sertifikası | `InvalidCertificate` |

Kullanıcı girdisi hataları `ValueError` ya da `TypeError`'dan türer. İsteğe bağlı bir ekstra kurulu değilse ileti kurulum komutunu söyler; taban paketin içe aktarılması başarısız olmaz.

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

## Bulunmayanlar

Web sunucusu, uzak depolama, zorunlu bir dil modeli, gömme sunucusu, çizge veritabanı ve özel sorgu dili yoktur. YKN'nin sakladığı her şey düz metindir; paketi kurmayan biri de kayıtları okuyabilir.
