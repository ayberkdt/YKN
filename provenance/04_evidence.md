# Kanıt modeli

Bir yöntemin "doğrulanmış" olduğu tek bir alanla söylenemez, çünkü farklı kanıt türleri farklı iddiaları destekler ve her kanıt belirli bir sürüm ve kapsam için geçerlidir. Bu belge iddiayı, kanıtı ve ikisi arasındaki türetilmiş ilişkiyi tanımlar. Tek bir güvenilirlik puanı üretilmez.

## Kayıtlar

`Claim` bir önermedir: `claim_id`, konu (yöntem, uygulama ya da çıktı), önerme metni, koşullar, hedef kapsam, kullanım amacı, ölçüt ve tolerans, kanıt gereksinimi. `Evidence` tek bir denetimin sonucudur: tür, sonuç, konu sürümü, kapsam, oracle, dosya adresi ve özeti, güven düzeyi, üreten, inceleyen, zaman. Biçim: [evidence.schema.json](../schemas/evidence.schema.json). `EvidenceEvent` kanıtın yaşam döngüsünü kaydeder: oluşturma, yerine geçme, iptal, itiraz; gerekçesi ve kaynağıyla. Olay günlüğü yalnızca eklemelidir; türetilmiş dizinler ondan yeniden kurulur.

Kanıt türleri: kaynağın varlığı, kaynak metni incelemesi, denklem-kod incelemesi, analitik türetim, biçimsel ispat, kod testi, bağımsız sayısal test, yakınsama çalışması, sertifikalı sayısal sınır, deneysel geçerleme, kıyaslama, veri lisansı incelemesi.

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
- MUST: Kanıt gereksinimi açık ve sürümlüdür: yaprak bir kanıt türüdür; `all_of` ve `any_of` iç içe kullanılabilir. İkisi de boş olamaz: boş bir `all_of` hiç kanıt olmadan karşılanmış sayılırdı. Şema ve `prototypes/claims.py` boş listeyi reddeder. Bir düğüm tek bir biçim taşır: `kind` ile `all_of` birlikte yazılırsa biri sessizce yok sayılırdı, bu yüzden birden çok anahtar hata verir.
- MUST: Uygulanabilir olumsuz kanıt, başka destek bulunsa da görünür kalır. Gereksinim karşılanıyor ve uygulanabilir bir `fail` varsa durum `review_required`dir; `supported` değildir.
- MUST: `pass`, `fail` ya da `inconclusive` sonuçlu kayıt konu sürümünü, dosya özetini, üreteni ve zamanı taşır; şema bunu zorlar.

```json
{"all_of": [{"kind": "independent_numerical_test"}, {"any_of": [{"kind": "formal_proof"}, {"kind": "analytic_derivation"}]}]}
```

Türetim tablosu [veri modelindedir](../architecture/03_data_model.md); çalışan karşılığı `prototypes/claims.py` dosyasıdır. Sınanmış sonuçlar: bayat bir `pass` gereksinimi karşılamaz ve nedeni `independent_numerical_test: pass/stale` olarak raporlanır; kapsam dışı bir `fail` desteği bozmaz; uygulanabilir bir `fail` desteği `review_required`e, destek yoksa `contradicted`e çevirir.

### SSS-PRV-006: Sürümü ya da kapsamı uymayan kanıt sayılmaz

- MUST: Kanıtın `subject_revision` değeri sorulan uygulama özetinden farklıysa kanıt `stale`dir. Eşdeğerlik ya da aktarım gerekçesi onaylanmadıkça sayılmaz.
- MUST: Kapsam içerme korumacıdır ve üç değerlidir: `true`, `false`, `unknown`. Yalnızca `true` kanıtı `applicable` yapar.
- MUST: Sınanmış noktalar sürekli bir aralığı kapsamaz. Aralık kapsamı yalnızca teorem ya da doğrulanmış kapsama (enclosure) kanıtından gelir.
- MUST: Bağımlılık değişikliği, etkisi gösterilene kadar kanıtı bayatlatır ([07_revalidation.md](07_revalidation.md)).

## Kapsam cebiri

Kapsam, boyut adından kısıta bir eşlemedir. Dört kısıt türü vardır.

| Kısıt | Anlam | Örnek |
|---|---|---|
| `{"any": true}` | Boyutun her değeri | Yönteme özgü olmayan bir teorem |
| `{"set": [...]}` | Kesin ayrık üyelik | `{"set": ["numpy"]}` |
| `{"interval": [a, b]}` | Kapalı aralık; teorem ya da kapsama kanıtıyla | `{"interval": [0, 1]}` |
| `{"points": [...]}` | Sınanmış noktalar | `{"points": [2, 3, 6]}` |

Biçimi bozuk kısıt hiçbir zaman genişletilmez; hata verir. `{"any": false}`, boş ya da liste olmayan `set` ve `points`, iki sayıdan oluşmayan `interval` reddedilir. Bir boyutu kısıtlamamak için boyut yazılmaz. Değerler dize ya da sonlu sayıdır: `NaN`, sonsuz, `bool` ve iç içe değer reddedilir, çünkü JSON ilk ikisini taşıyamaz ve Python'da `True == 1` olduğundan `bool` bir tamsayıyla eşleşirdi. Sayılar sayısal değerle karşılaştırılır (`1` ile `1.0` eşittir); dize ile sayı hiçbir zaman eşit değildir. Yarı sonsuz aralık bu taslakta ifade edilemez.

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
| `interval` | sayısal olmayan değerler | `unknown` |

Boyutların birleşimi: herhangi biri `false` ise sonuç `false`; hepsi `true` ise `true`; aksi hâlde `unknown`. Kanıtın söz etmediği bir boyut `unknown` üretir, çünkü sessizlik kapsama değildir. Bu tablo `prototypes/scope.py` içinde uygulanmış ve sınanmıştır. P3'te eklenecek kısıtlar: sürüm aralığı, birimli aralık ve iç içe kapsamlar.

## Biçimsel ispatın bağlanması

Lean kanıtı için şunlar kaydedilir: teoremin tam nitelikli adı, önerme metninin özeti, mathlib ve araç zinciri sürümü, içe aktarılan modüller, kullanılan aksiyomlar, derleme günlüğünün özeti ve `sorry` taramasının sonucu. Varsayım eşlemesi ve anlam köprüsü ayrıca yazılır: gerçel aritmetik ile kayan nokta, dizinleme, birimler.

`lake build` çıktısının temiz olması Python kodunu doğrulamaz. Sayısal bir sonucu teoreme bağlamanın sağlam yolu sertifikadır: uygulama bir sertifika üretir, ispatlanmış ya da bağımsız bir denetleyici sertifikayı doğrular ([06_quantitative.md](06_quantitative.md)). Yalnızca teorem adına atıf üstveridir, kanıt değildir. Biçimsel ispat projesi isteğe bağlıdır ve çalışma zamanında Lean bağımlılığı yoktur.

## Güven düzeyleri

| Düzey | Kaydı kim üretir | `release` politikasında |
|---|---|---|
| `self_declared` | Geliştirici ya da ajan, elle | Gereksinimi karşılamaz |
| `ci_attested` | CI koşucusu, ham çıktıdan | Otomatik kanıt türlerini karşılar |
| `independently_reviewed` | Üretenden ayrı inceleyici | İnceleme gerektiren türleri karşılar |

Kanıt dizini ham çıktıdan kurulur; elle düzenlenebilen bir `pass` dosyasından kurulmaz. Özet içerik özdeşliğini, imza kaynağı gösterir; ikisi de matematiksel doğruluğu göstermez. CI çıktıları ve günlükleri süreyle silinebilir; sürüm için gerekli kanıt kararlı adres ve özetle arşivlenir. Yerel saat inceleme tarihinin kanıtı değildir; zaman sıralaması yalnızca güvenilir bir zaman kaynağı varsa iddia edilir. Test verisindeki sahte kanıt açıkça sentetik olarak işaretlenir. Sahte kanıt tehdidi [tehdit modelinde](../architecture/04_threat_model.md) ele alınır.

## P3 kabul testleri

Şu durumların her biri ayrı bir tanı üretir: eksik kanıt (`SE4005`), başarısız test (`SE4004`), bayat kanıt (`SE4002`), kapsam dışı kanıt (`SE4003`), değiştirilmiş dosya (`SE4001`), uyuşmayan oracle sürümü, iptal edilmiş ispat, geçersiz birim, bilinmeyen inceleyici, olumlu ve olumsuz kanıt çatışması. Rapor, bir iddianın neden desteklenmediğini ve hangi kanıtın gerektiğini söyler. Bu test takımı kanıt ayrıştırmasını ve çizge mantığını doğrular; bilimsel yöntemlerin kendisini doğrulamaz.
