# Görülmemiş paketlerde ikinci ölçüm

Durum: koşuldu, [sonuçlar](11_second_measurement_results.md). Kural 28 Aralık 2026'da, paketlerin listesi çekilmeden önce yazıldı. Bu belgede sonuç yoktur. Kuralda sonradan bir şey değişirse ne değiştiği ve neden değiştiği sona eklenir.

## Neden ikinci kez

[İlk ölçüm](09_comparison_results.md) YKN'nin iki kusurunu ve bir zayıflığını gösterdi: okuyamadığı işlev hakkında "farklı" diyordu, tek bir işlev bütün işi durdurabiliyordu, formüllerin ancak %7'sini karşılaştırabiliyordu. O günden beri YKN değişti. Okuyamadığını adıyla bırakıp gerisini okuyor ([ADR-0056](../decisions/ADR-0056-reading-in-part.md)). Formülü olmayan kodda, kodun kendisiyle çeliştiği yerleri soruyor ([ADR-0057](../decisions/ADR-0057-slips.md)).

Bu değişiklikler ilk ölçümün 268 paketine bakıla bakıla yapıldı. O paketlerde bugün çıkan sayı bu yüzden bir şey göstermez. Aynı sorular, hiç bakılmamış paketlere sorulmalıdır.

## Sorular

1. `ykn docs`, açıklamasında formül olan işlevlerin kaçta kaçını karşılaştırabiliyor? Aynı paketlerde ilk ölçümün sürümü kaçını karşılaştırıyor?
2. "Farklı" dediklerinin kaçı gerçekten farklı, "aynı" dediklerinin kaçı gerçekten aynı?
3. `ykn slips` kaç satırda bir soru soruyor? Sorularının kaçı gerçek bir yanlışa işaret ediyor?
4. İnsanların geçmişte bulup düzelttiği hataların kaçını `ykn docs` ya da `ykn slips` görürdü? Kaçını `ruff` görüyor?

## Kim neyi belirliyor

[İlk kuraldaki](07_real_errors_protocol.md#kim-neyi-belirliyor) ayrım geçerlidir. Paketleri GitHub'ın yıldız sıralaması ve kura, geçmişteki hataları paketlerin geliştiricileri seçer. Bir yanıtın doğru olup olmadığına YKN'yi bilmeyen okurlar karar verir.

YKN `50c5ae9` sürümünde donduruldu; sonuçlar yazılana kadar kodu değişmez. Karşılaştırılan eski sürüm, ilk ölçümdeki `4071efb`'dir.

## Paketler

Konular ilk ölçümdeki elli konudur. Bu kez her konuda en çok yıldız alan on beş Python deposu değil, ondan sonra gelen on beşi istenir (`frame.py --page 2`). İlk listede adı geçen 644 deponun hiçbiri girmez; alınmış ya da elenmiş olması fark etmez. 50'den az yıldızı olan ve 300 MB'tan büyük depolar yine dışarıda kalır.

Kalanlardan 200'ü kurayla çekilir (tohum 20270101). Kalan 200'den azsa hepsi alınır. Geçmişinde uygun bir düzeltme bulunmayan paket bu kez elenmez: bugünkü hâli yine ölçülür (`collect.py --trees`).

Hiçbir paketin kodu çalıştırılmaz ve hiçbiri kurulmaz.

## Ne ölçülüyor

| Soru | Betik | Paket başına en çok |
|---|---|---|
| 1 | `today.py run`, iki sürümle; `today.py compare` | 30 dakika |
| 2 | `today.py packet`, tohum 20270102: en çok 60 "farklı" ve 60 "aynı" | |
| 3 | `questions.py run` ve `packet`, tohum 20270103: en çok 100 soru ve onların yarısı kadar başka satır | 15 dakika |
| 4 | `history.py`; `packet.py --sample 200`, tohum 20270104 | yanıt başına 1 dakika |

Hepsi [`benchmarks/real_errors/`](../benchmarks/real_errors) içindedir. Süresinde bitmeyen paket sayılmaz, adıyla yazılır.

`ruff`'un hangi kurallarının sorulduğu betiklerde yazılıdır: ilk ölçümdeki hata aileleri (F, E9, PLE, PLW, B) ve üçüncü soruda bunlara ek olarak `ykn slips` ile aynı şeyi soran kurallar (PLR0124, RUF034, SIM114, PLR1714, SIM101, SIM220–223). Sürüm 0.17.8'dir.

## Okurlar

Üç metin, YKN'yi bilmeyen üç ayrı ajana verilir. Arkada bir program olduğu, onun ne dediği ve satırların neden seçildiği söylenmez.

- **Açıklamadaki eşitlikler:** kod bu eşitliği hesaplıyor mu? `Y`, `N`, `U`; ilk ölçümdeki metin.
- **İşaretli satırlar:** satır, yazanın demek istediği şey mi? `M` önemi olan bir yanlış, `L` sonucu bozmayan bir artık, `F` olması gerektiği gibi, `U` anlaşılmıyor. Aralarına aynı dosyalardan rastgele satırlar karışır. Okur onlara da "yanlış" diyorsa ölçüsü bozuktur; o pay da yazılır.
- **Geçmişteki düzeltmeler:** yanlış bir hesap mı düzeltilmiş? `A`, `B`, `C`; ilk ölçümdeki metin.

Harfler sonradan değişmez ve asıl sonuç onlardan hesaplanır. Okur ile YKN'nin ayrıldığı her madde sonra tek tek hesaplanır; kimin haklı çıktığı ayrıca yazılır. Bu ikinci hesabı YKN'yi yazan ajan yapar, bağımsız değildir.

## Rapor edilecekler

- Karşılaştırılabilen işlevlerin payı, iki sürümle, aynı işlevler üzerinde; farkın %95 aralığı paketler yeniden örneklenerek.
- "Farklı" ve "aynı" yanıtlarında okurun YKN ile aynı sonuca vardığı pay.
- Soru sayısı, bakılan dosya ve satır sayısı; soruların `M`, `L`, `F`, `U` payları, kural kural; rastgele satırlarda aynı paylar; `M` ve `L` alanların kaçında `ruff`'un da bir sözü olduğu.
- Okurun `A` dediği düzeltmelerde `ykn docs`, `ykn slips` ve `ruff`'un payı.
- Bitmeyen, okunamayan ya da hata veren her şey.

Paylar kesin (Clopper–Pearson) %95 aralığıyla yazılır. Sonuç beklenenden kötü çıkarsa da bu belge ve ham veri yayımlanır.

## Neyi göstermez

- Bir ajanın ya da insanın YKN ile daha iyi iş çıkarıp çıkarmadığını. O karşılaştırma [izin bekliyor](07_real_errors_protocol.md#değişiklikler).
- Kendi iddiasını, formülünü ve testini yazan bir projede YKN'nin ne kazandırdığını.
- Daha az yıldızlı ya da kapalı kodu. Sıra 16–30, sıra 1–15'ten daha küçük projeler demektir; iki ölçümün payları bu yüzden doğrudan yan yana konmaz, karşılaştırma aynı paketlerde iki sürümle yapılır.
- Okurların yanılmadığını. Üçü de YKN'yi yazan ajanla aynı model ailesindendir.

## Değişiklikler

**28 Aralık 2026, paketler toplandıktan sonra, hiçbir ölçüm sonucu görülmeden.** Kural değişmedi, bir betik düzeltildi. geomstats'ın bir commit iletisinde denetim karakteri vardı ve `edits.py` geçmişi orada yanlış bölüp duruyordu. Betik düzeltildi, geomstats yeniden toplandı.

Liste kuraldan sonra çekildi: 283 depo uygundu, 200'ü kurayla alındı. Listenin SHA-256 özeti `9c01df1413316555015dd5e959e909c5beac88364d3ebda2d18062641f13c583`. Geçmişlerinde 1.329 aday düzeltme bulundu, 517'si bugünkü sürüme geri konabildi.

**28 Aralık 2026, sonuçlar toplandıktan sonra.** Kural değişmedi. Pay aralığını hesaplayan `shares.py` binden çok işlevde taşma hatası veriyordu; hesap logaritmayla yapılacak biçimde düzeltildi ve SciPy ile karşılaştırıldı.
