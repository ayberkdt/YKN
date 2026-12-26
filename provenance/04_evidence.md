# Kanıt modeli

Bir yöntemin "doğrulanmış" olduğu tek bir alanla söylenemez, çünkü farklı kanıt türleri farklı iddiaları destekler ve her kanıt belirli bir sürüm ve kapsam için geçerlidir. Bu belge iddiayı, kanıtı ve ikisi arasındaki türetilmiş ilişkiyi tanımlar. Tek bir güvenilirlik puanı üretilmez.

## Kayıtlar

`Claim` bir önermedir: `claim_id`, konu (yöntem, uygulama ya da çıktı), önerme metni, koşullar, hedef kapsam, kullanım amacı, ölçüt ve tolerans, kanıt gereksinimi. `Evidence` tek bir denetimin sonucudur: tür, sonuç, konu sürümü, kapsam, oracle, dosya adresi ve özeti, güven düzeyi, üreten, inceleyen, zaman. Biçimler: [claim.schema.json](../schemas/claim.schema.json), [evidence.schema.json](../schemas/evidence.schema.json). `EvidenceEvent` kanıtın yaşam döngüsünü kaydeder: oluşturma, yerine geçme, iptal, itiraz; gerekçesi ve kaynağıyla ([evidence_event.schema.json](../schemas/evidence_event.schema.json)). Olay günlüğü yalnızca eklemelidir; türetilmiş dizinler ondan yeniden kurulur. `evidence_id` ve `event_id` kaydın kanonik JSON özetinden türetilir ([ADR-0004](../decisions/ADR-0004-canonical-json.md)); adı içeriğine uymayan kayıt sayılmaz. Çalışan karşılığı `src/ykn/evidence/records.py` ve `src/ykn/evidence/store.py` dosyalarıdır.

Kanıt türleri: kaynağın varlığı, kaynak metni incelemesi, denklem-kod incelemesi, analitik türetim, biçimsel ispat, kod testi, bağımsız sayısal test, yakınsama çalışması, sertifikalı sayısal sınır, deneysel geçerleme, kıyaslama, veri lisansı incelemesi.

## İspatın iddiayla eşleşmesi

SDK'da olumlu `formal_proof` kaydının dosyası, iki politikada da
`schema="ykn-formal-review/1"` ve `decision="aligned"` içeren bir JSON
incelemesi olmalıdır. `claim_digest`, tam `Claim.to_dict()` değerinin
kanonik özetidir. `subject_revision` kanıtla eşleşmelidir.
`reviewer` projede yetkili, üretenden farklı ve kanıttaki inceleyenle
aynı olmalıdır. Güven düzeyi `independently_reviewed` olmalıdır.

İnceleyen `theorem`, `assumptions`, `variables`, `units`, `frame`,
`domain` ve `conclusion` alanlarına teorem ile bilimsel iddia arasındaki
karşılıkları metin olarak yazar. Uygulanmayan boyutun gerekçesini belirtir.
`proof_uri` proje içindeki ispat dosyasını, `proof_digest` baytlarının
SHA-256 özetini gösterir. Eksik eşleme, değiştirilmiş önerme veya değişmiş
ispat `alignment_required` ile dışlanır. Olumsuz sonuçlar korunur.

Bu kayıt, inceleme beyanı ve dosya bütünlüğü sağlar. SDK insan kimliğini
imzayla doğrulamaz ve fiziksel karşılıkları kendisi ispatlamaz.
[Rust denetimi](../native/README.md) kayıtlı soyut hedef için ayrıca
Lean'in tür denetiminden geçen bir eşleme ister. Bir yöntem incelemesi
kendiliğinden Rust hedefine dönüşmez.

## Bir örnek üzerinden üç iddia

Doğrusal kovaryans dönüşümü yöntemi üç ayrı iddia taşıyabilir.

| İddia | Önerme | Destekleyen kanıt | Kapsam |
|---|---|---|---|
| C1 | Gerçel `A` ve sonlu kovaryans `P` için `Cov(AX) = A P Aᵀ` | Analitik türetim ya da biçimsel ispat | Matematiksel; uygulamadan bağımsız |
| C2 | `float64` uygulama bağımsız referansla belirtilen toleransta uyuşur | Bağımsız sayısal test ve denklem-kod incelemesi | Sınanan noktalar, arka uç, `dtype` |
| C3 | Doğrusal olmayan modelin birinci mertebe yaklaşıklığı çalışma bölgesinde yeterlidir | Sertifikalı sınır ya da ampirik karşılaştırma | Belirli model ve bölge |

C1, uygulama bağı kurulmadan C2'yi vermez; C2, C3 hakkında bir şey söylemez.

### SSS-PRV-005: Destek durumu türetilir, elle yazılmaz

- MUST: Hiçbir kayıt `verified` ya da eşdeğeri bir alan taşımaz. `support` sorgu anında, kanıt gereksinimi ile uygulanabilir kanıtlardan hesaplanır.
- MUST: Kanıt gereksinimi açık ve sürümlüdür: yaprak bir kanıt türüdür; `all_of` ve `any_of` iç içe kullanılabilir. İkisi de boş olamaz: boş bir `all_of` hiç kanıt olmadan karşılanmış sayılırdı. Şema ve `ykn.evidence.support` boş listeyi reddeder. Bir düğüm tek bir biçim taşır: `kind` ile `all_of` birlikte yazılırsa biri sessizce yok sayılırdı, bu yüzden birden çok anahtar hata verir.
- MUST: Uygulanabilir olumsuz kanıt, başka destek bulunsa da görünür kalır. Gereksinim karşılanıyor ve uygulanabilir bir `fail` varsa durum `review_required`dir; `supported` değildir.
- MUST: Başarısızlık, kaydın hedefi örtüp örtmediğine göre değil, hedefin içinde olup olmadığına göre sayılır ([ADR-0022](../decisions/ADR-0022-refuting-failures.md)). Hedefte kalmış olabilecek ama yeri bilinmeyen bir `fail` iddiayı `supported` bırakmaz.
- MUST: Hedefin tamamını tutan kayıt yoksa hedef, kayıtların tuttuğu parçalara bölünür; her parça gereksinimi kendi kayıtlarıyla karşılıyorsa iddia desteklenir ([ADR-0032](../decisions/ADR-0032-joined-support.md)). Bir kayıt bir parçayı bütün boyutlarda birden tutar ya da tutmaz; sınanmamış bir kombinasyon birleşimle sınanmış sayılmaz.
- MUST: Kaydı, ham dosyası ya da testi kaybolan başarısızlık sayılmaya devam eder ([ADR-0028](../decisions/ADR-0028-log-checkpoints.md)). Bir başarısızlık yalnızca aynı test aynı durumlarda geçtiğinde, kod değiştiğinde ya da kayıt gerekçesiyle geri çekildiğinde kapanır. Günlüğün eksik olduğu biliniyorsa hiçbir iddia `supported` olmaz.
- MUST: Destek, dayandığı varsayımlarla birlikte raporlanır: oracle'ın sınanan kodla paylaştığı bağımlılıklar ve yöntemin koşulları (`rests_on`, [ADR-0023](../decisions/ADR-0023-common-causes.md)). `[tool.ykn] withdrawn-assumptions` içinde adı geçen bir varsayıma dayanan geçen kayıt sayılmaz.
- MUST: `pass`, `fail` ya da `inconclusive` sonuçlu kayıt konu sürümünü, dosya özetini, üreteni ve zamanı taşır; şema bunu zorlar.

```json
{"all_of": [{"kind": "independent_numerical_test"}, {"any_of": [{"kind": "formal_proof"}, {"kind": "analytic_derivation"}]}]}
```

Türetim tablosu [veri modelindedir](../architecture/03_data_model.md); çalışan karşılığı `src/ykn/evidence/support.py` dosyasıdır (P3'te `prototypes/claims.py` dosyasından taşındı). Sınanmış sonuçlar: bayat bir `pass` gereksinimi karşılamaz ve nedeni `independent_numerical_test: pass/stale` olarak raporlanır; hedefin dışında kalan bir `fail` desteği bozmaz; yeri bilinmeyen bir `fail` desteği `review_required`e çevirir; uygulanabilir bir `fail` desteği `review_required`e, destek yoksa `contradicted`e çevirir. Açık itirazı (`disputed` olayı) olan uygulanabilir bir `pass` gereksinimi karşılamaya katılır, ama iddiayı `review_required` yapar.

### SSS-PRV-006: Sürümü ya da kapsamı uymayan kanıt sayılmaz

- MUST: Kanıtın `subject_revision` değeri sorulan uygulama özetinden farklıysa kanıt `stale`dir. Eşdeğerlik ya da aktarım gerekçesi onaylanmadıkça sayılmaz.
- MUST: Kapsam içerme korumacıdır ve üç değerlidir: `true`, `false`, `unknown`. Yalnızca `true` kanıtı `applicable` yapar; hedefin bir kısmını kesin olarak tutan geçen kayıt `partial` olur ve yalnızca o kısım için sayılır. Kural geçen kayıt içindir; kalan kayıtta `refutes` yanıtı kullanılır (aşağıda).
- MUST: İddia hangi durumlar için kurulduğunu söyler ([ADR-0041](../decisions/ADR-0041-claims-name-their-cases.md)). Kapsamı olmayan iddiayı durum adlandıran hiçbir kayıt desteklemez (`SE4025`); ispat, türetim ve inceleme destekler, kalan her kayıt çürütür.
- MUST: Sınanmış noktalar sürekli bir aralığı kapsamaz. Aralık kapsamı yalnızca teorem ya da doğrulanmış kapsama (enclosure) kanıtından gelir.
- MUST: `code_test` ve `benchmark` kaydı yalnızca koştuğu değerleri kapsar: kapsamında `interval` ya da `quantity` bulunamaz. [evidence.schema.json](../schemas/evidence.schema.json), `ykn.evidence.records` doğrulayıcısı ve `ykn_claim` işareti böyle bir kaydı reddeder; noktalar `points` ya da `set` ile yazılır.
- MUST: `independent_numerical_test` de yalnızca koştuğu değerleri kapsar ([ADR-0033](../decisions/ADR-0033-tested-ranges.md)). Yeni kayıt aralık yazamaz. Eski günlükteki böyle bir kayıt okunur ama geçmişse sayılmaz (`SE4023`); kalmışsa sayılır, çünkü başarısızlık aralığın içindedir.
- MUST: Kaynaktan aralığa geçen `formula` çalışması ([ADR-0052](../decisions/ADR-0052-formula-study.md)) hangi formülün hangi kutuda ve hangi hatayla gösterildiğini yazar ve `certified_numeric_bound` olarak kaydedilir. Kaydın kapsamı kutuyu aşamaz ve sınırlanan her girdiyi adlandırır. Denetim ispatı kaynaktan yeniden yapar; kabul edilen varsayımlar iddianın varsayımları arasında listelenir. Formülün nereden alındığını yazmak yazarın işidir.
- MUST: Noktalardan aralığa geçen `cover` çalışması ([ADR-0035](../decisions/ADR-0035-cover-study.md)) eğim sınırının nereden geldiğini yazar ve `certified_numeric_bound` olarak kaydedilir. Kaydın kapsamı çalışmanın kutusunu aşamaz. Denetim örtüyü yeniden hesaplar; eğimin doğruluğu yazarın beyanıdır ve dayanağı iddianın varsayımları arasında listelenir.
- SHOULD: Geçen `convergence_study` ve `experimental_validation` kayıtlarındaki aralık yazarın yargısıdır: koşulan durumların arası gösterilmemiştir. Denetim bu kayıtları notlarda adlarıyla listeler.
- MUST: Bağımlılık değişikliği, etkisi gösterilene kadar kanıtı bayatlatır ([07_revalidation.md](07_revalidation.md)).
- MUST: Bir test koşusundan gelen kaydın sürümü testin kendisini de kapsar. pytest eklentisi işaretli testin modül dosyasının proje göreli yolunu ve toplama anındaki SHA-256 özetini koşu dosyasına yazar; denetim dosyanın bugünkü özeti farklıysa ya da dosya okunamıyorsa geçen kaydı `stale` sayar (`SE4002`). Kod aynıyken kalan bir kaydı testin değişmesi bayatlatmaz; aynı testin bugünkü dosyasından, kalan durumları kapsayarak geçmesi bayatlatır. Beklenen değeri düzeltilen bir parametrik durumun pytest adı da değişir; aynı işlevin, kalan koşunun dosyasında bulunmayan yeni durumu aynı test sayılır. Yöntemin `subject_revision` değeri değişmez: bir yöntemin birçok testi olabilir ve ilgisiz bir testin düzenlenmesi kaydı bayatlatmamalıdır.
- MUST: Kayıt, testin gerçekten koştuğu kodun kaydıdır. Test projenin kurulu bir kopyasını içe aktarmışsa ve kopyanın kodu kaynaktan farklıysa pytest eklentisi kayıt yazmaz, iki dosyayı da adlandırır (`ykn.evidence.loaded`). Yorum ve satır sonu farkı sayılmaz. Karşılaştırılan modüller sürümün kapsadıklarıdır: uygulamanınki, `static-dependencies` açıkken çağırdıklarınınki de. Kodu başka bir süreçte koşan test bu denetimin dışında kalır.
- SHOULD (deneysel): Uygulamanın çağırdığı proje kodu da sürüme girer. `[tool.ykn]` içinde `static-dependencies = true` yazıldığında konu sürümü, her uygulama simgesinin durağan çağrı kapanışını da içerir (`ykn.catalog.calls`). Kapanış, katalog derlemesinin okuduğu kaynak köklerinden `ast` ile kurulur; proje kodu içe aktarılmaz ve çalıştırılmaz. Doğrudan adlar, mutlak ve göreli içe aktarmalar, takma adlar, proje modülünün öznitelikleri, aynı sınıftaki `self.`/`cls.` yöntemleri, taban sınıflar, kurucular, modül düzeyindeki değerler ve dekoratörler izlenir. Her üyenin düzenlenmiş AST özeti sürüme girer; biçim ve yorum düzenlemesi sürümü değiştirmez, belge dizesi değiştirir. Çözülemeyen çağrı "bağımlılık yok" sayılmaz: parametre ya da yerel ad üzerinden çağrı (geri çağrı), örnek özniteliği, hesaplanan `getattr`, `eval`, bilinmeyen ad ve okunamayan modül gerekçesiyle kaydedilir. Gerekçeler özete girmez, böylece sürüm belirlenimci kalır; denetim eksik kapanışları notlarda listeler. Türü bilinmeyen bir nesnede çağrılan yöntem, o adı taşıyan en çok 8 proje yöntemine kesin olmayan üye olarak bağlanır; daha çoksa çözülemez sayılır. İş üye ve derinlik sınırıyla bağlıdır; sınıra takılan kapanış `truncated` olur. `x_dependency_files` çalışmaya devam eder ve ikisi birlikte sürüme girer. Anahtar varsayılan olarak kapalıdır, çünkü açmak her konu sürümünü değiştirir ve önceki bütün kanıtı `stale` yapar. pytest eklentisi, denetim ve yeniden doğrulama çizgesi aynı dizini (`ykn.evidence.subject.static_index`) kullanır. Uncertis üzerindeki ölçüm: [uncertis_trace.md](../adoption/uncertis_trace.md).

## Kapsam cebiri

Kapsam, boyut adından kısıta bir eşlemedir. Altı kısıt türü vardır.

| Kısıt | Anlam | Örnek |
|---|---|---|
| `{"any": true}` | Boyutun her değeri | Yönteme özgü olmayan bir teorem |
| `{"set": [...]}` | Kesin ayrık üyelik | `{"set": ["numpy"]}` |
| `{"interval": [a, b]}` | Kapalı aralık; teorem ya da kapsama kanıtıyla | `{"interval": [0, 1]}` |
| `{"points": [...]}` | Sınanmış noktalar | `{"points": [2, 3, 6]}` |
| `{"version_range": [a, b]}` | Sürüm aralığı `a <= v < b`; `b` `null` olabilir | `{"version_range": ["1.24", "3"]}` |
| `{"quantity": {"interval": [a, b], "unit": u}}` | `u` biriminde kapalı aralık | `{"quantity": {"interval": [9, 10], "unit": "m/s^2"}}` |

Biçimi bozuk kısıt hiçbir zaman genişletilmez; hata verir. `{"any": false}`, boş ya da liste olmayan `set` ve `points`, iki sayıdan oluşmayan `interval` reddedilir. Bir boyutu kısıtlamamak için boyut yazılmaz. Değerler dize ya da sonlu sayıdır: `NaN`, sonsuz, `bool` ve iç içe değer reddedilir, çünkü JSON ilk ikisini taşıyamaz ve Python'da `True == 1` olduğundan `bool` bir tamsayıyla eşleşirdi. Sayılar sayısal değerle karşılaştırılır (`1` ile `1.0` eşittir); metin ile sayı hiçbir zaman eşit değildir. Yarı sonsuz sayısal aralık ifade edilemez.

Kanonik JSON kayan nokta taşımaz ([ADR-0004](../decisions/ADR-0004-canonical-json.md)). Tamsayı olmayan sayı bu yüzden noktası ya da üssü olan bir dizgedir: `"0.1"`, `"1.5e-7"` ([ADR-0042](../decisions/ADR-0042-decimals-in-scopes.md)). Yazar iddiada, işarette ve `observe` çağrısında `0.1` yazar; kayıt `"0.1"` tutar ve onda bir olarak karşılaştırır. Bu dizge `points` içinde ve aralık uçlarında sayıdır, `set` içinde metindir: `"1.1"` ile `"1.10"` iki ayrı sürüm olabilir.

Sürüm, noktayla ayrılmış ondalık tamsayılardır (`1.2.0`); sayısal karşılaştırılır ve sondaki sıfırlar yok sayılır (`1.2 == 1.2.0`). Ön sürüm, son sürüm ve yerel sürüm ifade edilemez; böyle yazılmış bir sınır reddedilir, istekte böyle bir değer `unknown` verir. Boş sürüm aralığı reddedilir. Birim küçük bir dilbilgisine uyar (sembol, isteğe bağlı `^` ve tamsayı üs, `.`, `*` ya da `/` ile birleşir; boyutsuz için `1`); uymayan birim `SE4008` hatasıdır. Birimler yazıldığı gibi karşılaştırılır; dönüşüm denenmez.

`contains(kanıt, istek)` her boyut için ayrı hesaplanır.

| Kanıt | İstek | Sonuç |
|---|---|---|
| boyut yok | herhangi | `unknown` |
| `any` | herhangi ya da yok | `true` |
| `any` değil | boyut yok | `unknown` |
| `any` değil | `any` | `false` |
| `interval` | içinde kalan `interval` | `true` |
| `interval` | taşan `interval` | `false` |
| `points` ya da `set` | alt küme | `true` |
| `points` ya da `set` | alt küme değil | `false` |
| `points` ya da `set` | tek noktaya inmeyen `interval` | `false` |
| `interval` | metin, `set` içindeki ondalık dizge de | `unknown` |
| `version_range` | içinde kalan `version_range`, ya da aralıktaki sürümler | `true` |
| `version_range` | taşan aralık ya da aralık dışı bir sürüm | `false` |
| `points` ya da `set` | `version_range` | `false` |
| `interval` ile `version_range` | birbirine karşı | `unknown` |
| `quantity` | aynı birimde içinde kalan `quantity` | `true` |
| `quantity` | aynı birimde taşan `quantity` | `false` |
| `quantity` | başka birim ya da birimsiz kısıt | `unknown` |

Boyutların birleşimi: herhangi biri `false` ise sonuç `false`; hepsi `true` ise `true`; aksi hâlde `unknown`. Kanıtın söz etmediği bir boyut `unknown` üretir, çünkü sessizlik kapsama değildir. Bu tablo `src/ykn/_core/scope.py` içinde uygulanmış ve `tests/unit/test_scope.py` ile `tests/unit/test_decimals.py` ile sınanmıştır (P3'te `prototypes/scope.py` dosyasından taşındı). Sürüm aralığı ve birimli aralık P3'te eklendi; iç içe kapsamlar eklenmedi ve açık iştir.

`refutes(hedef, kayıt)` kalan bir kaydın hedefe göre yerini verir. Kayıt, koştuğu durumlardan en az birinin bozulduğunu söyler, hangisinin bozulduğunu söylemez.

| Koşul | Sonuç |
|---|---|
| Kaydın koştuğu her durum hedefin içinde, ya da `contains(kayıt, hedef)` `true` | `true` |
| Kaydın kapsamı ile hedefin ortak durumu yok | `false` |
| Kısmi örtüşme; hedefin bir boyutu kayıtta yok, başka birimde ya da başka türde; `set` içindeki metin hedefteki bir sayıyı yazıyor | `unknown` |

Hedefin yazmadığı boyut her değeri tutar. Kural `src/ykn/evidence/regions.py` içinde uygulanmış ve `tests/unit/test_refutation.py` ile sınanmıştır.

## Biçimsel ispatın bağlanması

Lean kanıtı için şunlar kaydedilir: teoremin tam nitelikli adı, önerme metninin özeti, mathlib ve araç zinciri sürümü, içe aktarılan modüller, kullanılan aksiyomlar, derleme günlüğünün özeti ve `sorry` taramasının sonucu. Varsayım eşlemesi ve anlam köprüsü ayrıca yazılır: gerçel aritmetik ile kayan nokta, dizinleme, birimler.

`lake build` çıktısının temiz olması Python kodunu doğrulamaz. Sayısal bir sonucu teoreme bağlamanın sağlam yolu sertifikadır: uygulama bir sertifika üretir, ispatlanmış ya da bağımsız bir denetleyici sertifikayı doğrular ([06_quantitative.md](06_quantitative.md)). Yalnızca teorem adına atıf üstveridir, kanıt değildir. Biçimsel ispat projesi isteğe bağlıdır ve çalışma zamanında Lean bağımlılığı yoktur.

## Güven düzeyleri

| Düzey | Kaydı kim üretir | `release` politikasında |
|---|---|---|
| `self_declared` | Geliştirici ya da ajan, elle; CI dışında ya da tasdik anahtarı olmadan çalışan pytest eklentisi | Gereksinimi karşılamaz |
| `ci_attested` | CI'da tasdik anahtarıyla çalışan pytest eklentisi, ham çıktıdan | HMAC tasdiki denetçinin anahtarıyla doğrulanırsa otomatik kanıt türlerini karşılar |
| `independently_reviewed` | Üretenden ayrı inceleyici | İnceleme belgesi kayıtla uyuşuyorsa inceleme gerektiren türleri karşılar |

Güven düzeyi destekleyen kayıtta aranır. Kalan bir kayıt düzeyine bakılmadan iddiaya karşı sayılır ([ADR-0022](../decisions/ADR-0022-refuting-failures.md)); `release`, `development`ın işaretlediği bir başarısızlığı kabul etmez.

Kanıt dizini ham çıktıdan kurulur; elle düzenlenebilen bir `pass` dosyasından kurulmaz. Özet içerik özdeşliğini, HMAC kodu kaydın anahtarı tutan bir süreçten geldiğini gösterir; ikisi de matematiksel doğruluğu göstermez. CI çıktıları ve günlükleri süreyle silinebilir; sürüm için gerekli kanıt kararlı adres ve özetle arşivlenir. Yerel saat inceleme tarihinin kanıtı değildir; zaman sıralaması yalnızca güvenilir bir zaman kaynağı varsa iddia edilir. Test verisindeki sahte kanıt açıkça sentetik olarak işaretlenir. Sahte kanıt tehdidi [tehdit modelinde](../architecture/04_threat_model.md) ele alınır.

### CI tasdiki

`ci_attested` bir beyan değil, doğrulanabilir bir tasdiktir. pytest eklentisi kaydı yalnızca `CI` ortam değişkeni doğruyken ve `YKN_ATTESTATION_KEY` en az 32 baytlık (UTF-8) bir anahtar taşırken `ci_attested` yazar; isteğe bağlı `YKN_ATTESTATION_KEY_ID` anahtarı adlandırır. Kayda `attestation` bloğu eklenir: `{"scheme": "hmac-sha256", "key_id": ..., "mac": "sha256:<64 hex>"}`. Kod, `ykn-evidence-attestation/1` satırıyla başlayan bir iletinin HMAC-SHA256 değeridir; ileti `scheme`, `key_id`, `artifact_digest` ve `evidence_id` ile `attestation` dışındaki bütün kayıt alanlarından oluşan nesnenin kanonik baytlarıdır. `evidence_id` ise `attestation` dahil öbür bütün alanlardan türetilir. Anahtar yoksa ya da koşu CI'da değilse kayıt `self_declared` olur ve terminal özeti nedenini yazar. Çalışan karşılığı `src/ykn/evidence/attestation.py` dosyasıdır.

`ykn evidence audit` anahtarı aynı ortam değişkenlerinden okur. `ci_attested` diyen bir kayıt iki politikada da eklentinin yazdığı bir koşu dosyasını (`ykn-pytest-artifact/1`) göstermelidir: dosya iddia, tür, sonuç, konu sürümü, kapsam, oracle, zaman, aşama sonuçları ve test dosyası bakımından kayıtla uyuşmalıdır; uyuşmazsa ya da başka bir içerik taşıyorsa `SE4001` verilir. Kod denetçinin anahtarıyla doğrulanmazsa (blok yok, denetçinin anahtarı yok, kod ya da `key_id` tutmuyor) kayıt `self_declared` sayılır ve `SE4012` verilir: `development` politikasında uyarı, `release` politikasında hata. `YKN_ATTESTATION_KEY_ID` verilmişse kayıttaki `key_id` onunla aynı olmalıdır.

Yerel çalışma alanındaki (`native/`) kanıt kayıtları aynı anahtarla, ama ayrı bir şemayla tasdiklenir. `release` politikasında çekirdek geçen her uygulanabilir kanıtı `unverified_trust` sayar; yalnızca çağıranın `trusted` listesine yazdığı anahtarlar `applicable` olur. Oracle'ının sınanan kodla ne paylaştığını söylemeyen bağımsız test `undeclared_dependencies` olur ve sayılmaz (`SE4017`'nin karşılığı). Çekirdek ve Rust hizmeti güveni kendileri doğrulamaz (yeni Rust bağımlılığı gerekmez). Doğrulamayı `ykn_workspace.Workspace.explain` yapar: `meta` içinde `"trust": "ci_attested"` ve `attestation` bloğu (`hmac-sha256`, `key_id`, `mac`) arar, kodu `YKN_ATTESTATION_KEY` ile `ykn_workspace.attest.verify_evidence` üzerinden denetler ve yalnızca doğrulananları `trusted` olarak gönderir. İleti `ykn-native-evidence-attestation/1` satırıyla başlar ve `scheme`, `key_id`, `artifact_digest` ile `attestation` dışındaki bütün `meta` alanlarının kanonik baytlarından oluşur; alan adı yukarıdaki kayıt şemasından farklı olduğu için bir kod öbür biçimde doğrulanmaz. Anahtar yoksa, kısaysa, `key_id` ya da kod tutmuyorsa ya da `trust` `ci_attested` değilse kanıt `unverified_trust` kalır ve çıktıdaki `trust_reason` nedenini yazar. Rust komut satırı `trusted` göndermez; yerel kanıtın `release` güveni anahtarı tutan Python API'sini ister. `ask` ve `resume` tasdik doğrulamaz, `unverified_trust` yanıtını korur. Kod, kanıtın hangi kayda yazıldığını bağlamaz; `meta` ve koşu dosyası özeti aynı iki kayıt aynı kodu paylaşır. Sınırlar Python şemasındakilerle aynıdır: anahtarı tutan her kayıt imzalayabilir ve kod testin doğruluğunu söylemez. Test: `native/tests/test_attestation.py`.

HMAC'in korumadıkları:

- Anahtar paylaşılan bir sırdır, imza değildir: doğrulayabilen herkes imzalayabilir. Anahtarı ele geçiren (sızmış CI sırrı, sırra erişen geliştirici, sırrı okuyabilen başka bir dal ya da çatal işi) istediği kaydı imzalar.
- Kötü niyetli ya da ele geçirilmiş bir CI işi koştuğu her şeyi imzalar; hiçbir şey sınamayan bir test de imzalı bir `pass` üretir.
- Kod testin ya da yöntemin doğruluğu hakkında bir şey söylemez; yalnızca kaydın bu alanlarla ve bu dosya özetiyle, anahtarı tutan bir süreç tarafından yazıldığını gösterir.
- Anahtar döndürme ve iptal yapılandırma işidir (`key_id`); SDK anahtar saklamaz, dağıtmaz ve anahtarın gizliliğini denetlemez.

### Bağımsız inceleme

`independently_reviewed` kaydın dosyası, inceleyenin yazdığı bir JSON inceleme belgesidir; kayıt belgeyi adres ve SHA-256 özetiyle gösterir. Belge `schema="ykn-review/1"`, `claim_id`, `kind` (incelenen kanıt türü, kayıttakiyle aynı), `reviewer` ve `verdict` (kaydın sonucu: `pass`, `fail` ya da `inconclusive`) alanlarını taşır ve neyin incelendiğini söyler: kaydın `subject_revision` değerini, günlükte aynı iddia ve aynı konu sürümü için bulunan bir kaydın `evidence_id` değerini ya da ikisini. Kayıt kendi dosyasının özetini taşıdığından belge kaydın kendi `evidence_id` değerini adlandıramaz. Biçimsel ispatın inceleme belgesi `ykn-formal-review/1`dir (yukarıda, "İspatın iddiayla eşleşmesi").

Kaydın `reviewer` değeri `[tool.ykn] reviewers` listesinde olmalı, üretenden (`producer`) farklı olmalı ve belgedeki inceleyenle aynı olmalıdır. Liste dışı ya da üretenle aynı inceleyen `SE4009`, eksik ya da uyuşmayan belge `SE4013` verir; iki durumda da kayıt `self_declared` sayılır ve tanı `development` politikasında uyarı, `release` politikasında hatadır.

Belge imzalanmaz. Denetim, belgeyi adı geçen inceleyenin yazdığını doğrulamaz: üreten, inceleyenin adını taşıyan bir belgeyi kendisi de yazabilir. Bu kural sahte incelemeyi engellemez; onu açık, sürüme ve özete bağlı bir iddia hâline getirir. Kimliğin doğrulanması depo erişim denetiminin ve kod incelemesinin işidir.

## P3 kabul testleri

Şu durumların her biri ayrı bir tanı üretir: eksik kanıt (`SE4005`), başarısız test (`SE4004`), bayat kanıt (`SE4002`), kapsam dışı kanıt (`SE4003`), değiştirilmiş dosya (`SE4001`), uyuşmayan oracle sürümü (`SE4006`), iptal edilmiş ispat (`SE4007`), geçersiz birim (`SE4008`), bilinmeyen inceleyici (`SE4009`), olumlu ve olumsuz kanıt çatışması (`SE4010`), doğrulanmayan CI tasdiki (`SE4012`), inceleme belgesi olmayan ya da uyuşmayan bağımsız inceleme (`SE4013`), verisi geçme hükmünü göstermeyen doğrulama çalışması (`SE4014`), verisi olmayan doğrulama çalışması (`SE4015`; ikisi [ADR-0018](../decisions/ADR-0018-order-verification.md)), hükmü beyan edilmemiş bir varsayıma bağlı (`conditional`) çalışma (`SE4016`, [ADR-0021](../decisions/ADR-0021-scoped-assurance.md)), oracle bağımsızlığını beyan etmeyen bağımsız test (`SE4017`), aralık beyan eden bağımsız test (`SE4023`, [ADR-0033](../decisions/ADR-0033-tested-ranges.md)), tek bir paylaşılan bağımlılığa dayanan destek (`SE4018`; ikisi [ADR-0023](../decisions/ADR-0023-common-causes.md)), bir kontrol noktasının listelediğini yitirmiş günlük (`SE4019`), kaydı olmayan başarısız koşu (`SE4020`; ikisi [ADR-0028](../decisions/ADR-0028-log-checkpoints.md)), tutmayan bileşim (`SE4021`, [ADR-0029](../decisions/ADR-0029-composition.md)), açık şüphe (`SE4022`, [ADR-0030](../decisions/ADR-0030-assurance-case.md)) ve hangi durumlar için kurulduğunu söylemeyen iddia (`SE4025`, [ADR-0041](../decisions/ADR-0041-claims-name-their-cases.md)). `SE4013`'e kadar her biri `tests/unit/test_evidence_audit.py` içinde, `SE4014`, `SE4015` ve `SE4016` `tests/integration/test_verification_studies.py` içinde ayrı bir testle sınanır; elle yazılmış sahte kayıtlar `tests/integration/test_evidence_forgery.py` içinde uçtan uca sınanır. Hem kod özeti hem sözleşme `revision` değişikliği kanıtı `stale` yapar; bir test dosyasının varlığı kanıt sayılmaz, yalnızca günlükteki kayıtlar, geçen kayıtlardan da yalnızca dosya özeti tutanlar sayılır. Rapor, bir iddianın neden desteklenmediğini ve hangi kanıtın gerektiğini söyler. Bu test takımı kanıt ayrıştırmasını ve çizge mantığını doğrular; bilimsel yöntemlerin kendisini doğrulamaz.

## Kanıtın üretimi ve denetimi (P3)

pytest eklentisi (`-p ykn.evidence.pytest_plugin` ya da kurulu pakette `pytest11` giriş noktası `ykn.evidence.pytest_plugin`) `ykn_claim` işaretiyle bir testi bir iddiaya ve kapsama bağlar. `--ykn-evidence` verildiğinde her işaretli test için gerçek koşunun ham çıktısı (her aşamanın sonucu, iddia, kapsam, konu sürümü, test dosyasının yolu ve özeti, commit, çalışma ağacı durumu, ortam) içerik adresli bir dosyaya yazılır; kanıt kaydı bu dosyayı adres ve SHA-256 özetiyle gösterir. Kayıt ile ham dosya uyuşmazsa (örneğin başarısız bir koşunun üstüne yazılmış `pass`) denetim `SE4001` verir. İşaretteki `scope`, testin koştuğunu *söylediği* değerlerdir. Test koştuğu değeri `from ykn.evidence.pytest_plugin import observe; observe("n", n)` ile bildirebilir. Bildirilen bir `points` ya da `set` boyutu kayıtta gözlenen beyan değerlerine daraltılır; hiçbiri gözlenmediyse boyut düşer ve kayıt o boyut için `unknown` olur. Beyan edilmeyen gözlem kapsamı genişletmez, yalnızca ham dosyadaki `scope_check` alanında raporlanır (ADR-0015). `observe` boyutları tek tek bildirdiği için hangi değerlerin birlikte koştuğunu söyleyemez. Bu yüzden birden çok değer alan iki gözlenmiş boyut kayıttan düşer (`unpaired`); kayıt bütün kombinasyonları kapsıyormuş gibi görünmez. Bir arada koşan değerler `observe_scenario(dimension=3, sigma=1)` ile bildirilir. Bildirilen kombinasyonlar değerlerinin bütün kombinasyonlarıysa tek kayıt yazılır, değilse her kombinasyona ayrı kayıt yazılır. Böylece döngülü bir test, parametrik testle aynı kapsamı kaydeder. Kayıt yalnızca CI'da ve tasdik anahtarıyla `ci_attested` olur ve HMAC ile tasdiklenir ([CI tasdiki](#ci-tasdiki)); aksi hâlde `self_declared` olur. Elle yazılan kayıt her zaman `self_declared` olur ve `attestation` bloğu atılır.

`ykn evidence audit --policy development|release --output audit.json` iddiaları (yöntem sözleşmelerindeki `required_claims` ve `[tool.ykn] claims` dosyaları) günlükteki kanıta karşı değerlendirir ve [SDK tasarımındaki](../architecture/02_sdk_design.md) iki politika tablosunu uygular. Sözleşmedeki `required_claims` kapsam taşımaz; boş kapsamlı bir iddiaya kapsamı kısıtlı kanıt `unknown` olur, çünkü kanıtın kısıtladığını iddia kısıtlamamıştır. Hedef kapsam bir iddia dosyasıyla verilir; iddia dosyası gereksinimi değiştiremez. `release` politikasında çalışma ağacı `.git` dizini okunarak denetlenir (süreç başlatılmaz); temiz değilse ya da temiz olduğu bilinmiyorsa `SE4011` verilir.

`ykn evidence checkpoint`, günlükteki olayları bir kontrol noktasında listeler ve günlüğün başını yazar ([ADR-0028](../decisions/ADR-0028-log-checkpoints.md)). Dosya Git'e kanıtla birlikte girer. Baş, kanıt dizininin dışında saklanır ve denetime geri verilir:

```bash
ykn evidence checkpoint                             # head sha256:...
ykn evidence audit --policy release --expect-head sha256:...
```

Her kayıtlı koşu sonunda bir bildirim yazar ([ADR-0037](../decisions/ADR-0037-run-manifest.md)): `runs/RUN-<16 hex>.json`. Bildirim işaretli her testin ne olduğunu ve hangi test dosyalarının bütünüyle toplandığını söyler. Desteklenen bir iddianın bugünkü kodda hüküm vermemiş bir testi varsa denetim `SE4024` verir: test atlanmış, `-k` ile dışarıda kalmış, dosyasıyla birlikte üzerinden geçilmiş ya da yazılıp hiç kaydedilmemiş olabilir. Bildirim hiçbir iddiayı desteklemez.

Baş makalede, sürüm notunda ya da CI değişkeninde durabilir. Çekme isteğinde hedef dalın başları kullanılabilir: hedef dalın temiz bir kopyasında `ykn evidence audit --json` çıktısının `log.heads` alanı, birleştirilecek dalın denetimine `--expect-head` ile verilir. Hazır GitHub Actions işleri [şablonda](../templates/04_evidence_ci.md) durur. Bir olayın silinmesi gerçekten gerekiyorsa (örneğin içine gizli bilgi yazıldıysa) kontrol noktaları da silinip yeniden başlanır; eski baş artık bulunmaz ve bu, başı saklayan herkese görünür.

Bir iddianın eksik kanıtı için testin iskeletini `ykn verification compile [--claim ID] [--output DOSYA]` yazar ([ADR-0031](../decisions/ADR-0031-test-skeletons.md)). İskelet uygulamayı çağırır, işareti ve kapsamı doldurur; oracle, beklenen değer ve tolerans yerinde `...` durur. İşaretinde `...` kalan test atlanır ve kaydı yazılmaz. Listelenen değerler tek testin içindeki döngüde koşar ve bir kayıt verir. Aynı değerleri `parametrize` ile koşan testler durum başına kayıt yazar; hiçbir durum açıkta kalmıyorsa iddia onlarla da desteklenir ([ADR-0032](../decisions/ADR-0032-joined-support.md)).

Bir hesap zincirinin sonucu hakkındaki cümle, parçaların iddialarından bir bileşim belgesiyle çıkarılır ([ADR-0029](../decisions/ADR-0029-composition.md)). `ykn verification compositions` her bileşenin yalnızca iddiasının gösterildiği yerde kullanıldığını, bütünün sınırının garantilerin toplamından çıktığını ve hiçbir garantinin izin verilen bir girdide sağlanamaz olmadığını kesin aritmetikle denetler. Belge kanıt değildir: bütünün iddiasını `supported` yapmaz, bileşen iddialarından biri desteğini yitirdiğinde `SE4021` verir.

Bütün testler geçerken iddianın neden yine de yanlış olabileceğini söyleyen bir itiraz, `[tool.ykn] doubts` ile gösterilen bir dosyaya şüphe olarak yazılır ([ADR-0030](../decisions/ADR-0030-assurance-case.md)). Açık şüphesi olan iddia `supported` olmaz (`SE4022`). Yalnızca bazı durumlarla ilgili bir şüphe bunu `scope` alanında söyler; öteki durumlarda gösterilene güvenilebilir. Şüphe, onu yanıtlayan kayıtlar sayıldığı sürece kapalı kalır ya da bir kişi onu gerekçesiyle kalan risk olarak bırakır. `ykn verification case` rapordan okunabilir bir güvence vakası üretir: ne iddia ediliyor, nerede, neye dayanıyor, neyi varsayıyor ve karşısında ne var. `--output DOSYA.html` bunu tarayıcıda okunan bir ağaç olarak yazar: iddia bir cümledir, dayandıkları ona *because*, *but* ve *as long as* gibi bağlaçlarla asılır, eksik kanıt bir boşluk olarak görünür.

Yanlış yazılmış ya da kaldırılmış bir testin başarısız kaydı `ykn evidence revoke EV-ID --reason METİN` ile geri çekilir. Hiçbir dosya silinmez; denetim geri çekilen başarısızlığı gerekçesiyle notlarda listeler.
