# Kanıtın geçersizleşmesi ve yeniden doğrulama

Kanıt bir sürüm ve kapsam için üretilir; kaynak, kod, bağımlılık ya da veri değişince bir kısmı geçerliliğini yitirir. Bu belge değişikliğin hangi iddia ve sonuçları etkilediğini korumacı biçimde bulmayı ve eksilen kanıtı en düşük maliyetle yeniden üretmeyi planlamayı tanımlar. Planlama kısmı araştırma kapsamındadır (P7).

## Değişiklik olayları

| Olay | Varsayılan etki |
|---|---|
| Uygulama kodu değişti | O uygulamaya ait kanıt `stale`; aktarım gerekçesi onaylanırsa geri kazanılır |
| Bağımlılık ya da arka uç sürümü değişti | Yöntem kaynağı değişmese de sayısal kanıt `stale` |
| Kaynak düzeltildi ya da geri çekildi | Bağlı iddialar `review_required`; matematiksel yanlışlık anlamına gelmez |
| Denklem düzeltildi | Denklem-kod incelemesi geçersiz; bağlı iddialar `review_required` |
| Veri kümesi ya da kalibrasyon değişti | O veriye dayanan geçerleme kanıtı `stale` |
| İspatın varsayımı değişti | İspat kanıtı yeni önerme için geçersiz |
| Kanıt dosyası bozuldu | Kayıt sayılmaz (`SE4001`) |
| Politika sürümü değişti | Bütün iddialar yeni politikayla yeniden değerlendirilir |

Her olay eski ve yeni sürümü, türü, etkilenen kapsamı ve gerekçeyi taşır.

## Korumacı etki algoritması

1. Etkilenen varlıktan iddialara, uygulamalara, koşulara ve çıktılara giden ters kenarlar kurulur. Bilinmeyen ya da dinamik bağımlılık daha geniş geçersiz kılmaya yol açar.
2. Erişilebilen aday sonuçlar toplanır. Bir aday yalnızca kapsam ayrıklığı ya da bağımlılığın ilgisizliği gerekçelendirilirse elenir. Gözlenen çizge tek başına yetmez: değişiklik dallanmayı değiştirebilir.
3. İddiaların kanıt gereksinimleri yeni uygulanabilirlik altında yeniden değerlendirilir. Çelişen bulgular korunur. Bağımsız bir alternatif kanıt iddiayı destekli tutabilir; nedeni kaydedilir.
4. Nicel sınırı olan değişiklikte yeni QoI sınırı yalnızca geçerli yeni sertifikayla hesaplanır. Sınır yoksa etki `unknown`dur, sıfır değildir.
5. Her sonuç için durum ve gerekçe üretilir: `unaffected`, `supported`, `stale_evidence`, `review_required`, `unsupported`, `violated`, `unknown`. Eski sonuç tarihsel kayıt olarak kalır; üzerine yazılmaz.

Yeşil durum, bir iddianın belirli bir politika ve kapsam altındaki durumudur; gelecekteki bütün kullanımları kapsamaz. Kod değiştikten sonra eski iz yalnızca eski koşunun soyunu verir; yeni koşu yeni iz ister. Aday kümesi üst yaklaşıklık olabilir: gereksiz yeniden koşu, kaçırılmış bir etkiden daha az zararlıdır.

## Örnek

Yerçekimi düzeltmesi `M` yöntemini değiştirir. Son konum ve yayılmış kovaryans `M`ye bağlıdır; bağımsız bir modelden hesaplanan başlangıç enerjisi bağlı değildir. İlk ikisi `stale_evidence` olur. Üçüncüsü yalnızca çizge eksiksizse ve girdisi ile kaynağı bağımsızsa `unaffected` sayılır.

Eski geçerleme `M`ye dayanıyorsa ve yeni `M2` için bağımsız kanıt varsa, iddianın aktarımı açık bir eşdeğerlik kapsamı ister; kendiliğinden olmaz. İvmedeki değişimin sayısal sınırı QoI etkisine ancak geçerli bir dinamik duyarlılık ya da kapsama kanıtıyla çevrilir; kaynak düzeltmesinin kendisi büyüklük taşımaz.

## Yeniden doğrulama planı

Gereksinim kümesi `R`, eylem kümesi `J` (test takımı, bağımsız inceleme, yeni sertifikalı sınır), tahmini maliyetler `c_j` ve kapsama matrisi `A_rj` verilsin. `A_rj = 1`, `j` eyleminin `r` gereksinimi için kanıt üretebileceğini gösterir; geçeceğini göstermez.

$$\min \sum_j c_j z_j \quad \text{öyle ki} \quad \sum_j A_{rj} z_j \ge 1 \;\; \forall r \in R, \qquad z_j \le z_k \;\; (j,\ k\text{'yi gerektirir}), \qquad z_j \in \{0,1\}.$$

`any_of` gereksinimleri Boole kısıtlarıyla yazılır. Maliyet CPU süresi, duvar saati ve insan emeğini içerir; ortak birime çevrilemeyen ölçütler ayrı raporlanır. `B_Q ≤ τ_Q` gibi bir hedef kısıtı yalnızca geçerli sertifikalı sınır varsa eklenir: test koşturmak bir sınırı daraltmaz.

Plan bir adaydır. Yalnızca yetkilendirilmiş eylemler koşar, sonuçlar geldikten sonra kanıt yeniden değerlendirilir; bir eylem başarısız olursa plan yeniden kurulur ya da durum `unknown` raporlanır. Küme örtme problemi genel hâlinde NP-zordur; taban çizgisi açgözlü seçimdir, küçük örnekler tamsayılı programlamayla kesin çözülür. Bağımlılık çizgesinin eksiksizliği bilinmiyorsa tam takım ya da elle inceleme gerekir. Sürüm için zorunlu tam testler hiçbir planla atlanamaz ([SSS-REL-003](../standards/04_release_security.md)).

## P7 kabul ölçütleri

Etkilenen iddiaları bilinen, eklenmiş hatalardan oluşan bir veri kümesi kurulur; hatalar kod, kaynak, veri, şema, ortam, dal ve birim türlerini kapsar ve zararsız değişiklikler de içerir. Ölçütler: kesinlik ve duyarlılık, kaçırılan kritik ihlal sayısı, gereksiz yeniden koşu, CPU ve duvar saati, insan maliyeti, sonuç düzeyinde tolerans uyumu.

Sertifikalı profilde "yeniden hesaplama gerekmez" kararının yanlış negatifi kabul edilmez. Taban çizgileri: zorunlu tam takım, statik ters bağımlılık, dinamik ize dayalı seçim. Tam yeniden koşu da bilimsel bir kusuru kaçırabildiğinden gerçek etiketler test takımından bağımsız üretilir. Olumsuz sonuçlar ve çözümsüz örnekler raporlanır. Özgünlük, biçimsel anlambilim ve karşılaştırmalı kanıta bağlıdır; gerileme testi seçimi ve güvence vakası literatürüyle karşılaştırma [research/01_related_work.md](../research/01_related_work.md) içindeki tarama protokolüne göre yapılır.
