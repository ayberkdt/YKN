# ADR-0057: Kendisiyle çelişen kod hakkında soru sormak

Durum: Önerildi (2026-12-28; uygulandı) · Tarih: 2026-12-28 · Karar sahibi: depo sahibi

## Bağlam

Tarafsız ölçümde ([sonuçlar](../research/09_comparison_results.md)) başka projelerin geçmişinden, bağımsız bir okurun gerçek hata dediği 57 düzeltme toplandı. YKN bunların hiçbirini görmedi, çünkü hiçbirinin açıklamasında karşılaştırılacak bir formül yoktu. Formülü olmayan işlev için YKN'nin söyleyecek sözü yoktu.

Oysa bu 57 hatanın bir bölümü formül bilmeden de görülüyor:

```python
if x_coord.has_bounds() != x_coord.has_bounds():
{"std": stats["mean"], "mean": stats["std"]}
min(sensors[0][iz] - depth, sensors[0][iz] - depth)
```

Bunları kimse bilerek yazmaz. Bir satır kopyalanmış, bir ad değiştirilmemiştir. Kod çalıştığı için de kimse fark etmez.

## Kaynaklar ve okunma derecesi

Hepsi [literatür notunun](../research/04_literature_2026-12.md) on beşinci turunda. Kopyalanıp eksik değiştirilen adları aramak CP-Miner'dan (OSDI 2004), art arda gelen benzer satırlara bakmak "last line effect" çalışmasından, argümanın adını parametrenin adıyla karşılaştırmak Rice ve arkadaşlarından (OOPSLA 2017) ve SWAPD'den (arXiv 2009.09117) geliyor. İlk üçünün yalnızca arama özetleri görüldü, sonuncunun özet sayfası açıldı. Fikirlerin hiçbiri yeni değildir.

## Karar

1. **`ykn slips` kaynağı okur ve soru sorar.** Hiçbir şey çalıştırılmaz. Her bulgu bir yerdir, orada ne yazdığıdır ve neden sorulduğudur. Hangi adın doğru olduğunu yalnızca yazan bilir; YKN bir düzeltme önermez.

2. **On soru vardır.**

   | Kural | Sorduğu | Örnek |
   |---|---|---|
   | `same-twice` | Aynı şey iki yanda da duruyor | `p.x - p.x`, `a is None or b is None or a is None` |
   | `same-branch` | Koşulun hiçbir etkisi yok, her yol aynı şeyi yapıyor | `min if fn == "min" else min` |
   | `asked-twice` | Koşul daha önce soruldu, burada hep yanlış | `if t == 1: … elif t == 2: … elif t == 1:` |
   | `crossed` | Birbirinin yerine geçmeyen iki nicelik birbirinin değerini almış | `{"std": s["mean"], "mean": s["std"]}` |
   | `swapped` | İki argüman birbirinin parametresinde | `power(tsr, pitch)` ile `def power(pitch, tsr)` |
   | `left-over` | Kopyada bir ad değişmemiş | `rate1 = rxn1.k(T)`, `rate2 = rxn1.k(T)` |
   | `old-loop` | Biten bir döngünün değişkeni | ürünlerin döngüsünde `reactant` |
   | `half-plane` | `atan(y/x)` yarım düzlemi yitiriyor | `atan2` ikisini ayırırdı |
   | `two-units` | Bir toplamda iki ayrı birim | `microsecond + second * 60` |
   | `no-radians` | Derecenin sinüsü | `np.sin(lat_deg)` ya da açıklaması "in degrees" diyen `lat` |

3. **Adlar sözcüklerine ayrılır** (`ykn.slips.words`). `theta1` ile `theta0` aynı sözcüğün iki sayısıdır. İki satır aynı biçimdeyse ve aralarında tek sözcük değişmişse, değişmeyen bir yerde o sözcüğün durması sorulur. Bunun için değişmesi beklenen adın işlevde bulunması da gerekir: `rxn2` yoksa soru da yoktur. İki deyim ancak aynı değeri iki ayrı ada veriyorsa sorulur; değerlerde başka bir şey de değişmişse kalan çoğu zaman bilerek kalmıştır.

4. **Bilerek yazılan tanınır ve sorulmaz.** Birbirinin karşıtı olan sözcükler (min/max, giriş/çıkış, x/y), tersini alan işlevler (`inverse`, `transpose`, `adjoint`), dik çarpımlar, bir dikdörtgenin dört köşesi, sıfır ve birlerden dizi yapan `x - x` ve `x / x`, `x != x` ile sayı olmayanı aramak, bir birimin kendisine bölünmesi. Son `elif` ile `else` aynı şeyi yapıyorsa da sorulmaz: orada bilinen bir durum adıyla anılmış, yanına varsayılan yazılmıştır. Listenin tamamı kodda ve testlerdedir.

5. **Çağrılan işlev adından değil, kaynağından bulunur** (`ykn.slips.calls`). İçe aktarma, sınıf ve modül izlenir. Türü bilinmeyen bir nesnenin yöntemi ancak projede o addaki bütün yöntemler aynı şeyleri alıyorsa sorulur. Bir işlev aynı iki adı iki sırayla da veriyorsa ikisi de bilerektir.

6. **Birimi ad ya da açıklama söyler** (`ykn.slips.units`). `lat_deg`, `dt_ms` ya da açıklamadaki "in degrees". Yanında bir çarpan varsa sorulmaz; çarpanın doğru olup olmadığına bakılmaz.

7. **Yanıt kaynağa yazılır.** Bilerek yazılmış satırın sonuna `# ykn: meant` konur; o satır bir daha sorulmaz, kaç tane olduğu yazar. Çıkış kodu soru varsa 1'dir. Böylece komut CI'da durabilir.

8. **Testlere yalnızca adı verilirse bakılır.** Orada bir şeyi kendisiyle karşılaştırmak çoğu zaman bilerektir.

9. **Bulgu kanıt değildir.** Kanıt günlüğüne yazılmaz, `ykn check` onu kullanmaz. Hiçbir şey sorulmaması da sayıların doğru olduğunu göstermez; çıktının son satırı bunu söyler. Ajan için aynı soru `find_slips` aracıdır.

## Ne kadar güvenilir

Kurallar ilk ölçümün 268 paketine bakılarak yazıldı. Aşağıdaki sayılar o paketlerden gelir; başka paketlerde ne beklenmesi gerektiğini göstermez.

- **Geçmişteki hatalar.** Geri konan 2.758 düzeltmenin 12'sinde soru hatayla geliyor, düzeltmeyle gidiyor. Düzeltmeden sonra beliren yeni bir soru yok. Bağımsız okurun gerçek hata dediği 57'nin altısı bu on ikinin içinde; `ruff` o 57'nin üçünü görüyordu, `ykn docs` hiçbirini. Gerçek hataların onda dokuzu böyle görünmüyor.
- **Bugünkü paketler.** 12,4 milyon satırda 179 soru çıktı, yaklaşık 70 bin satırda bir. 268 paketin 184'ünde hiç soru yok. En çok soran kural `same-branch` (65), ardından `same-twice` (29) ve `left-over` (23).
- **Kaçı gerçekten yanlış?** Hiç görülmemiş 200 pakette ölçüldü ([ikinci ölçüm](../research/11_second_measurement_results.md), V-189). YKN'yi bilmeyen bir okura göre 100 sorunun 26'sında gerçek bir yanlış var, 40'ında sonucu bozmayan bir artık. Aynı dosyalardan rastgele 50 satırda yanlış yok. Aynı paketlerin geçmişindeki 59 gerçek hatanın ise yalnız biri soruluyor.
- **Ölçüm kuralları değiştirdi.** `crossed`'un on altı sorusunun hepsi boştu; artık yalnız ortalama ile standart sapma, enlem ile boylam gibi birbirinin yerine geçmeyen nicelikleri soruyor. `left-over`, `no-radians`, `same-twice` ve `two-units` da daraltıldı. Yukarıdaki sayılar bundan önceki kuralların sayılarıdır; yeni hâli başka paketlerde ölçülmedi. Geçmişteki 59 hatadan sorulan tek örnek de böylece gitti.

## Reddedilen seçenekler

- **Hüküm vermek ve düzeltme önermek.** `y = np.delete(x, I)` satırında `x`'in `y` olması gerektiği akla yakındır, ama kesin değildir. Kesin olan yalnızca sorudur.
- **Var olan bir denetleyiciye bırakmak.** ruff'ın hata arayan kuralları 57 gerçek hatanın üçünü gördü. Aynı alanda iyi araçlar var; YKN'nin eklediği, bilimsel kodun adlarına ve birimlerine bakmasıdır.
- **Öğrenen bir model.** Kesinliği belki daha yüksek olurdu. Bağımlılık getirirdi, her sürümde başka yanıt verirdi ve neden sorduğunu söyleyemezdi.
- **Her soruya bir puan.** Puanın neye göre verildiği ölçülmedi. Uydurulmuş bir sayı olurdu.

## Kapsam dışı ve açık kalanlar (`pending`)

- `ring1` ile `ring2` gibi yalnız numarası ayrılan argümanların yer değiştirmesi. Bilerek ters verilenlerden ayırt edilemedi.
- İki dosya arasındaki kopyalar.
- `from x import *` ile gelen adlar üzerinden yapılan çağrıların bir bölümü.
- Adı ve açıklaması İngilizce olmayan kod. Birim ve karşıt sözcükler İngilizcedir.
- Bağımsız inceleme.

## Geri alma

`src/ykn/slips` ve `src/ykn/commands/slips.py` ile ajandaki `find_slips` kaldırılır. Komut hiçbir kayda yazmaz; kaynaktaki `# ykn: meant` yorumlarının başka bir etkisi yoktur.
