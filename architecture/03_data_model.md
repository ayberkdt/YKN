# Veri modeli: kimlikler, kayıtlar, durumlar

Paketteki bütün kimlik biçimleri, enum değerleri ve durum geçişleri bu belgede tanımlanır. Başka bir belge burada olmayan bir değer kullanıyorsa hata o belgededir. Aşağıdaki makine tarafından okunur blok `schemas/` ve `src/ykn/` ile `tools/check_blueprint.py` tarafından karşılaştırılır (`check` ve `match` enumları `src/ykn/contracts/logic.py` ile).

## Kimlik dilbilgisi

| Kimlik | Biçim | Örnek |
|---|---|---|
| `method_id` | `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,5}$` | `example.uq.linear_covariance` |
| `operation` | `method_id` ile aynı biçim, sözlükten seçilir | `uq.covariance.propagate` |
| `reference_id` | `^REF-[A-Z0-9]+(-[A-Z0-9]+)*$` | `REF-JCGM-100-2008` |
| koşul kimliği | `^[AC]\.[a-z][a-z0-9_]*$` | `C.covariance_psd`, `A.finite_second_moments` |
| `claim_id` | `<method_id>#<ad>` | `example.uq.linear_covariance#linear_identity` |
| `evidence_id` | `^EV-[0-9a-f]{16}$`, içerikten türetilir | `EV-3f9a0c1d2b4e5f60` |
| özet (digest) | `^sha256:[0-9a-f]{64}$` | — |
| kural kimliği | `^SSS-[A-Z]{3}-[0-9]{3}$` | `SSS-PRV-004` |
| tanı kodu | `^SE[1-6][0-9]{3}$` | `SE3002` |

`method_id`nin ilk parçası ad alanıdır ve sahibini gösterir (`uncertis`, `kozmos`); `example` ad alanı yalnızca belgelerde ve test verisinde kullanılır. `C.` öneki çalıştırılabilir ön koşulu, `A.` öneki çalıştırılamayan varsayımı (analitik, ampirik, kullanım amacı) gösterir. `evidence_id`, kaydın `evidence_id` dışındaki alanlarının kanonik baytlarının SHA-256 özetinin ilk 16 onaltılık hanesidir; aynı kanıt iki kez kaydedilirse aynı kimliği alır. İsteğe bağlı `attestation` bloğu da bu alanlara dahildir; bloğun HMAC kodu ise `evidence_id` ve `attestation` dışındaki bütün alanları ve dosya özetini kapsar ([kanıt modeli](../provenance/04_evidence.md#güven-düzeyleri)).

Bir yöntemin üç ayrı kimlik katmanı vardır. `method_id` kavramsal matematiksel işlemi adlandırır ve dosya taşınınca değişmez. Uygulama kimliği `method_id`, arka uç, içe aktarma simgesi ve kaynak özetinden oluşur; kod değişince değişir. Çalıştırma kimlikleri (koşu, işlem olayı, çıktı kapısı) her koşuda yeniden üretilir. `revision`, sözleşmenin anlamı değiştiğinde artan bir tamsayıdır; yazım düzeltmesi `revision`ı artırmaz.

## Enum değerleri

```json
{
  "review": ["pending", "locator_checked", "equation_read", "mapping_reviewed", "disputed"],
  "reviewer_independence": ["self", "independent"],
  "relation": ["implements", "approximates", "adapts", "uses_constants", "background"],
  "condition_kind": ["executable", "analytic", "empirical", "intended_use"],
  "check": ["pass", "fail", "unknown", "not_applicable"],
  "match": ["compatible", "conditional", "incompatible"],
  "evidence_kind": ["reference_existence", "source_text_review", "equation_to_code_review", "analytic_derivation", "formal_proof", "code_test", "independent_numerical_test", "convergence_study", "certified_numeric_bound", "experimental_validation", "benchmark", "data_license_review"],
  "outcome": ["pass", "fail", "inconclusive", "not_run", "unavailable"],
  "applicability": ["applicable", "partial", "stale", "out_of_scope", "unknown"],
  "support": ["supported", "unsupported", "contradicted", "review_required"],
  "trust": ["self_declared", "ci_attested", "independently_reviewed"],
  "lifecycle": ["experimental", "stable", "deprecated"],
  "bibliographic_check": ["unchecked", "confirmed", "conflict", "unresolved", "unavailable"],
  "lineage_scope": ["declared", "static_reachable", "executed", "output_lineage"],
  "estimate_kind": ["deterministic_certified", "probabilistic", "empirical", "heuristic"],
  "impact": ["unaffected", "supported", "stale_evidence", "review_required", "unsupported", "violated", "unknown"],
  "extraction": ["extracted", "unsupported", "unclassified", "error"],
  "note_kind": ["axiom", "definition", "result", "method", "observation", "conjecture", "attempt", "decision", "question"],
  "basis": ["source", "assumption", "measurement"],
  "standing": ["grounded", "incomplete", "stale"],
  "bundle_scope": ["complete", "partial"],
  "bundle_role": ["target", "basis", "attempt", "observation", "question", "dependent", "candidate"],
  "assessment": ["automatic", "user", "expert_review"],
  "workflow_step": ["operation", "conversion", "assessment"],
  "plan_status": ["ready", "needs_assessment", "blocked"],
  "privacy_profile": ["public", "private"],
  "conformance": ["validated", "partial"],
  "certificate_status": ["certified", "heuristic", "unknown", "rejected"],
  "change_kind": ["code_changed", "contract_changed", "dependency_changed", "reference_corrected", "reference_retracted", "equation_corrected", "data_changed", "assumption_changed", "evidence_corrupted", "evidence_revoked", "note_revised", "policy_changed"],
  "dependency_node": ["reference", "equation", "assumption", "dataset", "dependency", "method", "implementation", "evidence", "claim", "output", "note"],
  "plan_strategy": ["greedy", "exact", "full_suite"],
  "revalidation_verdict": ["green", "red", "unknown"]
}
```

## Üç ayrı eksen, tek "doğrulandı" alanı yok

Bir kanıt kaydı üç bağımsız soruyu yanıtlar ve yanıtlar ayrı alanlarda tutulur.

| Eksen | Soru | Kim belirler |
|---|---|---|
| `outcome` | Denetim çalıştı mı, ne sonuç verdi? | Kaydı üreten koşu ya da inceleme |
| `applicability` | Bu kanıt, sorulan sürüm ve kapsam için geçerli mi? | Sorgu anında hesaplanır, saklanmaz |
| `support` | İddianın kanıt gereksinimi karşılanıyor mu? | Sorgu anında türetilir, saklanmaz |

Hiçbir şema `verified` gibi bir alan içermez; `method.schema.json` ek alanları reddeder. `support` her zaman türetilir:

| Gereksinim hedefin her parçasında `pass` kayıtlarıyla karşılanıyor | Hedefte `fail` var | `support` |
|---|---|---|
| evet | hayır | `supported` |
| evet | evet ya da belki | `review_required` |
| hayır | evet | `contradicted` |
| hayır | hayır ya da belki | `unsupported` |

`applicability` şu sırayla hesaplanır: kanıtın `subject_revision` değeri sorulan uygulama özetinden farklıysa `stale`; değilse kapsam içerme sonucu `true` ise `applicable`, `false` ise `out_of_scope`, `unknown` ise `unknown`. Hedefin bütününü değil, en az bir parçasını kesin olarak tutan geçen kayıt `partial` olur; iddia, her parçası kendi kayıtlarıyla gösterilince desteklenir ([ADR-0032](../decisions/ADR-0032-joined-support.md)). Kalan kayıtta (`fail`) içerme yerine başarısızlığın hedefin içinde olup olmadığı sorulur (`refutes`, [ADR-0022](../decisions/ADR-0022-refuting-failures.md)): tek bir noktada kalan test aralığı içermez ama aralık üzerindeki iddiayı çürütür. Kapsam içerme kuralları [provenance/04_evidence.md](../provenance/04_evidence.md) belgesindedir; çalışan karşılığı `src/ykn/evidence/scope.py` ve `src/ykn/evidence/support.py` dosyalarıdır (P3'te prototiplerden taşındı). Bir kaydın ya da sorulan yöntemin sürümü bilinmiyorsa (`null`) sonuç `unknown`dır, hiçbir zaman `applicable` değildir.

## Olgunluk tek bir merdiven değildir

v0.1'deki tek sıralı `maturity` alanı kaldırılmıştır, çünkü kaynak incelemesi, kod doğrulaması ve fiziksel geçerleme birbirinden bağımsız ilerler. Bir yöntemin durumu dört ayrı bilgiden okunur:

- `lifecycle`: API kararlılığı (`experimental`, `stable`, `deprecated`). Elle yazılan tek alandır.
- Kaynak incelemesi: atıf bağlantılarının `review` ve `reviewer_independence` değerleri.
- Doğrulama: `code_test`, `independent_numerical_test`, `formal_proof` gibi kanıt türlerine dayanan iddiaların `support` değeri.
- Geçerleme: `experimental_validation` kanıtına dayanan iddiaların `support` değeri, kullanım amacı kapsamıyla birlikte.

## Kaynak incelemesi durum makinesi

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> locator_checked: konum kaynakta bulundu
    locator_checked --> equation_read: denklem okundu
    equation_read --> mapping_reviewed: denklem-kod eşlemesi incelendi
    pending --> disputed
    locator_checked --> disputed
    equation_read --> disputed
    mapping_reviewed --> disputed
    disputed --> pending: inceleme olayıyla
```

`locator` alanı `null` iken durum yalnızca `pending` olabilir; şema ve `ykn.source` (`src/ykn/citations/scimeta.py`) bunu zorlar. Kaynağın baskısı ya da konumu değişirse durum `pending`e döner. `mapping_reviewed` durumuna `reviewer_independence: self` ile ulaşılabilir, ancak `release` politikası bu durumu bağımsız inceleme saymaz. Eski Kozmos kayıtlarındaki `read` değeri `equation_read` ve `self` olarak aktarılır.

## Tanı kodları ve çıkış kodları

| Kod | Anlam |
|---|---|
| `SE1001` | Kayıt şemaya uymuyor |
| `SE1002` | Yinelenen JSON anahtarı, sonlu olmayan sayı, Python'un basamak sınırını aşan tamsayı ya da eşsiz vekil (lone surrogate) kod noktası |
| `SE1003` | Boyut, derinlik ya da yol sınırı aşıldı; sembolik bağ, Windows junction, UTF-8 olmayan dosya adı ya da kök dışına çözülen yol |
| `SE1004` | Not deposunda notlar arası kural bozuk: tanımsız ya da kaydı olmayan sürüme dayanak, yinelenen sürüm, denemeye dayanan türetilmiş not, döngü |
| `SE2001` | Tanımsız `reference_id` |
| `SE2002` | Aynı kaynak ve konum için çelişen bağlantı |
| `SE2003` | `release` politikasında konumu olmayan bağlantı |
| `SE2004` | Bibliyografik kayıt dış kayıtla çelişiyor |
| `SE2005` | Yinelenen kaynak kaydı: aynı `reference_id` ya da takma ad özdeş içerikle birden çok kez tanımlı |
| `SE2006` | Çelişen kaynak kayıtları: aynı `reference_id` ya da takma ad farklı içerikle, ya da aynı DOI, arXiv ya da ISBN farklı kimliklerle tanımlı |
| `SE2007` | `release` politikasında, sürüm iddia kümesindeki bir yöntemde incelemesi `pending` olan bağlantı |
| `SE3001` | Kaynak dosya ayrıştırılamadı |
| `SE3002` | Dekoratör bağımsız değişkeni sabit değil; çıkarılamadı |
| `SE3003` | Sınıflandırılmamış public simge |
| `SE3004` | Kaynak dosya boyut sınırını aşıyor |
| `SE3005` | Yinelenen `method_id` |
| `SE3006` | Katalog özeti çalışma ağacıyla uyuşmuyor |
| `SE4001` | Kanıt dosyasının özeti kayıtla uyuşmuyor |
| `SE4002` | Gerekli kanıt eski (`stale`) |
| `SE4003` | Gerekli kanıt kapsam dışı |
| `SE4004` | İddia uygulanabilir bir `fail` ile çelişiyor |
| `SE4005` | Gerekli kanıt yok |
| `SE4006` | Kanıtın oracle sürümü iddianın adlandırdığı oracle sürümüyle uyuşmuyor |
| `SE4007` | Gerekli kanıt iptal edilmiş |
| `SE4008` | Kapsam kısıtında geçersiz birim |
| `SE4009` | Bilinmeyen inceleyici: yapılandırılmış bağımsız inceleyici değil ya da kaydı üretenle aynı |
| `SE4010` | Olumlu ve olumsuz kanıt çatışıyor (uygulanabilir `fail` ya da açık itiraz) |
| `SE4011` | `release` politikasında çalışma ağacı temiz değil ya da temiz olduğu bilinmiyor |
| `SE4012` | `ci_attested` kaydın HMAC tasdiki denetleyicinin anahtarıyla doğrulanmıyor; kayıt `self_declared` sayılır |
| `SE4013` | `independently_reviewed` kaydın inceleme belgesi yok ya da uyuşmuyor (inceleyen, iddia, tür, sonuç ya da sürüm farklı); kayıt `self_declared` sayılır |
| `SE4014` | `pass` diyen kaydın doğrulama çalışması bunu göstermiyor: yeniden hesaplanan mertebe, GCI ya da kapsama doğrulanmadı, ya da çalışma kaydın türüne ve oracle'ına uymuyor; kayıt sayılmaz ([ADR-0018](../decisions/ADR-0018-order-verification.md)) |
| `SE4015` | Doğrulama çalışması gereken kayıtta (`convergence_study` ya da `manufactured_universe` oracle'ı) koşu dosyasında çalışma verisi yok; `release` altında kayıt sayılmaz |
| `SE4016` | Geçen kaydın çalışma hükmü `conditional`: sayıların gösteremediği bir varsayım (hataların bağımsızlığı, NEES örneklerinin bağımsız koşulardan gelmesi) beyan edilmemiş; `release` altında kayıt sayılmaz ([ADR-0021](../decisions/ADR-0021-scoped-assurance.md)) |
| `SE4017` | Geçen `independent_numerical_test` kaydı bağımsızlığını beyan etmiyor: oracle yok ya da oracle'ın sınanan kodla ne paylaştığı yazılmamış; `release` altında kayıt sayılmaz ([ADR-0023](../decisions/ADR-0023-common-causes.md)) |
| `SE4018` | İddianın desteği, sınanan kod ile oracle'ın paylaştığı tek bir bağımlılığa dayanıyor: oradaki bir hatayı sayılan hiçbir kayıt göstermezdi ([ADR-0023](../decisions/ADR-0023-common-causes.md)) |
| `SE4019` | Kanıt günlüğünde, bir kontrol noktasının ya da koşu bildiriminin listelediği ya da okurun beklediği bir şey artık yok: silinmiş veya değiştirilmiş; bulgu varken hiçbir iddia `supported` olmaz ([ADR-0028](../decisions/ADR-0028-log-checkpoints.md), [ADR-0037](../decisions/ADR-0037-run-manifest.md)) |
| `SE4020` | Başarısız bir koşunun dosyası var, onu adlandıran kayıt yok; koşu başarısız kayıt sayılır ([ADR-0028](../decisions/ADR-0028-log-checkpoints.md)) |
| `SE4021` | Bir bileşim belgesi tutmuyor: bileşen iddiasının gösterildiği yerin dışında kullanılmış, bütünün sınırı garantilerden çıkmıyor, bir garanti sağlanamıyor ya da bir bileşen iddiası `supported` değil ([ADR-0029](../decisions/ADR-0029-composition.md)) |
| `SE4022` | Bir iddia ya da bileşim hakkında kayıtlı bir şüphe açık, ya da onu yanıtlayan kanıt artık sayılmadığı için yeniden açık; iddia `supported` olmaz ([ADR-0030](../decisions/ADR-0030-assurance-case.md)) |
| `SE4023` | Geçen `independent_numerical_test` kaydı bir aralık beyan ediyor. Test yalnızca koştuğu değerleri kapsar ve hangilerini koştuğu yazılmamıştır; kayıt iki politikada da sayılmaz ([ADR-0033](../decisions/ADR-0033-tested-ranges.md)) |
| `SE4024` | Desteklenen bir iddiaya işaretli bir test bugünkü kodda hüküm vermemiş (atlanmış, dışarıda bırakılmış, hiç kaydedilmemiş ya da koşu ondan önce bitmiş) veya işaretli test taşıyabilecek bir dosyayı hiçbir koşu bugünkü içeriğiyle bütünüyle toplamamış; destek durumu değişmez ([ADR-0037](../decisions/ADR-0037-run-manifest.md)) |
| `SE4025` | İddia hangi durumlar için kurulduğunu söylemiyor; durum adlandıran hiçbir test, sınır ya da ölçüm onu desteklemez ([ADR-0041](../decisions/ADR-0041-claims-name-their-cases.md)) |
| `SE5001` | İz eksik; soy kümesi alt sınır değil üst sınır olarak raporlandı |
| `SE5002` | Değer tutamacı başka bir oturuma ait |
| `SE6001` | Sertifika aritmetiği ya da yapısı geçersiz |
| `SE6002` | Sınır hesaplanamadı (sınırsız ya da bilinmiyor) |
| `SE6003` | Bilinmeyen sertifika şema sürümü ya da denetleyici sürümü |
| `SE6004` | Beyan edilen sınır yeniden hesaplanan sınırdan küçük |
| `SE6005` | Beyan edilen sınır yanlış yöne yuvarlanmış |
| `SE6006` | Sertifikada ikili kayan noktalı sayı |
| `SE6007` | Negatif yerel sınır, girdi hatası ya da Lipschitz sabiti |
| `SE6008` | Eksik çizge: sarkan ebeveyn, Lipschitz kenarı olmayan girdi, yerel sınırı olmayan düğüm ya da düğümü olmayan sınır |
| `SE6009` | Sertifika çizgesinde döngü |
| `SE6010` | Birim ya da norm uyuşmazlığı |
| `SE6011` | Yerel sınırın ya da sabitin uygulanabilir kanıtı yok (eksik, bayat, kapsam dışı, `pass` değil ya da deterministik sınırı destekleyemeyen tür) |
| `SE6012` | Tanım kümesi ya da dal kapsaması gösterilmedi |
| `SE6013` | Çizge özeti sertifika çizgesiyle uyuşmuyor |
| `SE6014` | Deterministik sertifikada izin verilmeyen tahmin türü ya da birleştirme kuralı |
| `SE6015` | Yinelemenin ya da denetleyicinin biçimsel ispatı kurulmamış |
| `SE6016` | Hata normu, yinelemenin gerektirdiği üçgen eşitsizliğini sağladığı bilinen normlardan biri değil |

CLI çıkış kodları: `0` başarı, `1` politika ihlali, `2` kullanım ya da şema hatası, `3` işlem tamamlanamadı (ağ yok, iz eksik, kaynak erişilemedi). Sorgu başarılıysa içinde `unknown` satırlar olsa bile çıkış kodu `0`dır; `unknown` bulgusunun ihlal sayılıp sayılmayacağını politika belirler.

## Kayıtlar arası ilişkiler

```mermaid
erDiagram
    REFERENCE ||--o{ CITATION_LINK : "kaynak gösterilir"
    METHOD ||--o{ CITATION_LINK : "taşır"
    METHOD ||--|{ IMPLEMENTATION : "uygulanır"
    METHOD ||--o{ CONDITION : "gerektirir"
    METHOD ||--o{ CLAIM : "ileri sürer"
    CLAIM ||--o{ EVIDENCE : "desteklenir ya da çürütülür"
    IMPLEMENTATION ||--o{ EVIDENCE : "konu sürümü"
    RUN ||--|{ OPERATION : "içerir"
    OPERATION }o--|| IMPLEMENTATION : "çalıştırır"
    OPERATION ||--o{ VALUE : "üretir"
```

Şemalar: [method](../schemas/method.schema.json), [evidence](../schemas/evidence.schema.json), [reference](../schemas/reference.schema.json), [find_response](../schemas/find_response.schema.json). Not katmanının şemaları [note](../schemas/note.schema.json) ve bağlam paketi yanıtı [bundle](../schemas/bundle.schema.json) dosyalarıdır; `bundle_scope` ve `bundle_role` enumları bu şemayla karşılaştırılır. Dört şema ve örnekleri `tests/unit/test_schema_examples.py` içinde `jsonschema` ile sınanır (P6.2'ye kadar `prototypes/test_prototypes.py` içindeydi, ilk koşu 4.22.0 ile; [VERIFICATION.md](../VERIFICATION.md)). `Claim` kaydının şeması P3'te [claim](../schemas/claim.schema.json) olarak yazılmıştır. `Run`, `Operation` ve `Value` kayıtları P4'te [trace_run](../schemas/trace_run.schema.json) ve [trace_event](../schemas/trace_event.schema.json) şemalarıyla, soy raporu [lineage_report](../schemas/lineage_report.schema.json) şemasıyla tanımlanmıştır; `lineage_scope` enumu bu şemayla karşılaştırılır. P6.2'nin deneysel sertifika biçimi [bound_certificate](../schemas/bound_certificate.schema.json), denetleyici raporu [certificate_report](../schemas/certificate_report.schema.json) şemasıdır; `certificate_status` enumu rapor şemasıyla karşılaştırılır. P7'nin deneysel şemaları değişiklik olayları [change_events](../schemas/change_events.schema.json), bağımlılık çizgesi [revalidation_graph](../schemas/revalidation_graph.schema.json), etki raporu [impact_report](../schemas/impact_report.schema.json), eylem listesi [revalidation_actions](../schemas/revalidation_actions.schema.json) ve plan [revalidation_plan](../schemas/revalidation_plan.schema.json) (çıktı sonuçları ve G7 değerlendirmesi `$defs` içinde) dosyalarıdır; `impact`, `change_kind`, `dependency_node`, `plan_strategy` ve `revalidation_verdict` enumları bu şemalarla karşılaştırılır. Bu şemalar `ykn.experimental` gibi kararlılık sözü taşımaz.

## Şema evrimi

Kayıt şeması (`schema_version`), paket sürümü ve yöntem `revision`ı birbirinden bağımsız ilerler. Okuyucu tanımadığı bir `schema_version` ya da enum değeriyle karşılaşınca kaydı reddeder; sessizce `pass` saymaz. Uzantı alanları `x_` önekiyle eklenir ve özet hesabına girer. Şema göçü saf ve idempotent bir işlevdir, kaybedilen alanları raporlar ve eski kaydı silmez; önceki sürümlerin sabit örnekleri test verisi olarak saklanır.
