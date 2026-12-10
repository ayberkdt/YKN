# Atıf katmanı: dekoratör ve bibliyografik izlenebilirlik

## Başlangıç noktası

v0.1 paketine göre Astrostuff/Kozmos'ta `_sources.py` içinde `@source(key, where, status, note)` ve `@infrastructure(reason)` dekoratörleri, bir kayıt defteri ve `tests/test_source_rule.py` kaynak kuralı testi bulunur. Bu betimleme v0.1'den aktarılmıştır; depo bu sürüm hazırlanırken okunmamıştır ve geçişten önce doğrulanmalıdır ([adoption/01_migration.md](../adoption/01_migration.md)).

O tasarımın üç sınırı bu katmanın gerekçesidir. Çalışma zamanı kayıt defteri yalnızca içe aktarılmış modülleri görür. Test dosyasının varlığı çalışmış bir doğrulama değildir. Bir yöntemin doğrudan kaynak listesi, belirli bir sonucun dayandığı kaynakların listesi değildir.

## Kayıtlar

`Reference` bir kaynağı tanımlar: kimlik, tür, başlık, yazarlar, yıl, baskı, tanımlayıcılar (DOI, arXiv, ISBN, URL), lisans ve bibliyografik denetim durumu. `CitationLink` bir yöntemi bir kaynağın belirli bir yerine bağlar: `reference_id`, konum (`locator`), ilişki (`relation`), inceleme durumu (`review`), inceleyenin bağımsızlığı ve isteğe bağlı `equation_id`. Alanlar ve enum değerleri [veri modelinde](../architecture/03_data_model.md), biçim [reference.schema.json](../schemas/reference.schema.json) ve [method.schema.json](../schemas/method.schema.json) içindedir.

Bir kaynağın birden çok denklemi, bir yöntemin birden çok bağlantısı olabilir. `reference_id` kararlıdır; insan dostu takma adlar ayrı tutulur. DOI karşılaştırması `https://doi.org/` öneki atılarak ve büyük-küçük harf ayrımı yapılmadan yapılır. Aynı eserin farklı baskıları ve düzeltme yazıları ayrı kayıtlardır ve kendiliğinden birleştirilmez. DOI'si olmayan kitap ya da standart geçerli bir kaynaktır. BibTeX anahtarının var olması DOI'nin doğru olduğunu göstermez.

### SSS-PRV-001: Her public simge sınıflandırılır

- MUST: Her public işlev, sınıf, metot ve özellik üç durumdan birindedir: bilimsel yöntem (`method_id` taşır), altyapı muafiyeti (gerekçesiyle) ya da başka bir yöntemin uygulaması (o yöntemin `implementations` listesinde).
- MUST: Sınıflandırılmamış public simge `SE3003` tanısıyla CI'ı durdurur.
- MUST: Matematik yapan iç yardımcı, `_` öneki taşısa da bir yöntemle ilişkilendirilir. Sabitler, başvuru tabloları ve dış çekirdekler açıkça kapsanır.
- MUST: Muafiyet gerekçesi boş olamaz; muafiyet listesi sahibiyle birlikte incelenir.

Takma ad yeni bir yöntem değildir; aynı `method_id`ye bağlanır.

### SSS-PRV-002: Kaynağın varlığı ile denklem eşlemesi ayrı tutulur

- MUST: Bibliyografik denetim (`bibliographic_check`) ile kaynak incelemesi (`review`) ayrı alanlardır. Birincisi kaydın dış kayıtla uyuştuğunu, ikincisi bir kişinin kaynağı okuyup eşlemeyi incelediğini söyler.
- MUST: Konum okunmadan denklem numarası ya da sayfa yazılmaz. Konumu `null` olan bağlantı yalnızca `pending` olabilir.
- MUST: `release` politikası konumu olmayan bağlantıyı `SE2003` ile reddeder; `development` politikası kabul eder.
- MUST: Eski kayıtlardaki "okundu" beyanı `equation_read` ve `reviewer_independence: self` olarak aktarılır; bağımsız incelemeye yükseltilmez.

## Dekoratör sözleşmesi

Dekoratör yalnızca üstveri iliştirir ve aldığı çağrılabilir nesnenin kendisini döndürür. Sarmalama, hesap, doğrulama, dosya yazımı ve ağ erişimi yapmaz. Böylece imza, iç gözlem, JIT, otomatik türev ve sıcak yol başarımı etkilenmez; bu, her hedef kütüphanede ayrıca sınanır.

```python
from ._scimeta import scientific_method, source


@scientific_method("example.uq.linear_covariance", operation="uq.covariance.propagate")
@source("REF-JCGM-100-2008", where=None, review="pending", relation="implements")
def propagate_covariance(jacobian, covariance):
    return jacobian @ covariance @ jacobian.T
```

Çalışan taslak `prototypes/scimeta_shim.py` dosyasıdır. Sınanmış davranışları:

| Davranış | Sonuç |
|---|---|
| Dekoratör uygulanmış işlev | Aynı nesne, aynı imza |
| `@source` yinelenir, sıra değişir | Üstveri aynı kalır |
| Aynı bağlantı iki kez | Etkisiz (idempotent) |
| Aynı kaynak ve konum, farklı durum | `ValueError` |
| İkinci `@scientific_method` | `ValueError` |
| Yöntem üzerinde `@infrastructure` | `ValueError` |
| Geçersiz `review` ya da `relation` | `ValueError` |
| Konumsuz, `pending` olmayan bağlantı | `ValueError` |
| Öznitelik taşıyamayan nesne (`len`) | `TypeError`, yan bildirim önerisiyle |

Henüz sınanmamış ve P1'de destek matrisine girecek durumlar: `staticmethod` ve `classmethod` ile sıralama, `property`, `functools.partial`, `async` işlev ve üreteç, `typing.overload`, çağrılabilir örnek, modülün yeniden yüklenmesi, çok iş parçacıklı içe aktarma. Desteklenmeyen her durum açık bir tanı üretir; dekoratör hiçbir durumda gizlice sarmalamaz.

Üstveri `_scimeta` adlı tek bir öznitelikte tutulur ve bu ad genişletme protokolünün parçasıdır. Çalışma zamanı kayıt defteri yalnızca yüklenmiş modülleri kapsar; yetkili envanter statik katalogdur ([03_registry.md](03_registry.md)). `metadata_of` bağımsız bir kopya döndürür, ama `_scimeta` özniteliğinin kendisi sıradan Python durumudur ve süreçteki her kod onu değiştirebilir. Çalışma zamanı üstverisi iç gözlem kolaylığıdır, kanıt değildir; hiçbir politika kararı ona dayanmaz.

Üç bütünleştirme kipi aynı kataloğu üretir: kodu değiştirmeyen yan bildirim (M0), projeye kopyalanan tek dosyalık shim (M1) ve SDK'ya çalışma zamanı bağımlılığı (M2). Seçim ölçütleri [ADR-0002](../decisions/ADR-0002-integration-modes.md) içindedir.

## Kaynak denetimi

Bibliyografya çözümleyicisi iki aşamada çalışır. Çevrimdışı aşama sözdizimini, anahtarları ve yinelenenleri denetler ve her zaman koşar. Çevrimiçi aşama yalnızca açık istekle koşar: DOI için Crossref ve DataCite, arXiv ve ISBN kataloglarına sorar; yanıtı alınma tarihiyle önbelleğe yazar.

| Gözlem | `bibliographic_check` |
|---|---|
| Başlık, yazar, yıl ve tanımlayıcı uyuşuyor | `confirmed` |
| Alanlardan biri uyuşmuyor | `conflict`; elle inceleme, otomatik düzeltme yok |
| Tanımlayıcı çözülmüyor | `unresolved` |
| Zaman aşımı, 403, 429 | `unavailable` |
| Hiç denenmedi | `unchecked` |

`unavailable` ile `unresolved` aynı şey değildir: birincisinde hizmet yanıt vermemiş, ikincisinde tanımlayıcı bulunamamıştır. Geri çekme ve düzeltme bilgisi varsa tarih ve kapsamıyla kaydedilir; kaynağın geri çekilmesi matematiksel sonucu kendiliğinden yanlışlamaz, desteği incelemeye açar.

İnceleme kaydı inceleyenin kimliğini ve rolünü, tarihi, kaynak baskısını, erişilen konumu ve eşleme notlarını içerir. Makalenin tam metni lisans izin vermedikçe saklanmaz. Kaynak metninin özeti yalnızca bayt özdeşliğini gösterir; yazarlığı ya da doğruluğu göstermez.

## Çıktılar

`refs list`, `refs verify`, `refs reverse`, `method show` komutları ile BibTeX ve CSL-JSON dışa aktarımı. Her kaynak listesi hangi kümeyi gösterdiğini belirtir (`declared`, `static_reachable`, `executed`, `output_lineage`; [05_tracing.md](05_tracing.md)). Atıf eksiksizliği iddiası yalnızca kapsamı tanımlanmış bir envanter için yapılır.

## P1 kabul testleri

Yukarıdaki tablodaki davranışlara ek olarak: tanımsız anahtar (`SE2001`), bozuk konum, yinelenen `method_id` (`SE3005`), yinelenen içe aktarma, takma ad, sınıf metodu, muafiyet kötüye kullanımı, çevrimdışı kipte ağ çağrısı olmaması, dış hizmet kesintisinde `unavailable` dönmesi.
