# ADR-0014: Nicel kısıtlarda değişken kimliği

Durum: Önerildi ve bu dalda uygulandı (2026-12-13); depo sahibinin kabulü bekleniyor · Tarih: 2026-12-13 · Karar sahibi: depo sahibi

Bu karar [ADR-0013](ADR-0013-condition-solver.md)'ün iki cümlesinin yerine geçer: "Değişkenler gerçel sayıdır ve bir bileşimde adla eşleşir" ve "yalnızca tamsayılarda var olan çelişki bulunmaz". ADR-0013'ün öteki hükümleri (kısıt biçimi, isteğe bağlı z3, `unsat` bir inceleme adayıdır, `sat` kanıt değildir) aynen geçerlidir.

## Bağlam

13 Aralık 2026'daki dış değerlendirme (F0.1, F0.2) ADR-0013 uygulamasında iki açık buldu. İkisi de karşı örnekle yeniden üretildi:

1. **Ad eşitliği nicelik eşitliği sayılıyordu.** Bir yöntemde `n` problem boyutu (`n >= 10`), başka bir yöntemde örneklem sayısı (`n <= 5`) olabilir. Motor iki `n`'yi aynı nicelik sayıp çelişki (`unsat`) bildiriyordu. Ters yönde de iş görmüyordu: aynı niceliği `n` ve `k` diye adlandıran iki yöntem arasındaki gerçek çelişki bulunamıyordu.
2. **Aynı koşul kimliğinin ikinci tanımı atılıyordu.** `collect()` bir koşul kimliğini ilk gördüğü tanımla alıyordu. İki yöntem `A.valid_dimension`'ı biri `n >= 10`, öteki `n <= 5` diye tanımladığında ikinci tanım sessizce düşüyor, kısıtlar `sat` çıkıyor ve bütün koşullar `pass` iken genel durum da `pass` oluyordu.

Ayrıca değişkenler yalnızca gerçel sayı olduğu için tamsayı niceliklerdeki çelişki (`n > 3` ile `n < 4`) bulunamıyordu. Birim hiç kaydedilmiyordu.

## Karar

1. **Bildirilen değişken.** Bir koşul, kısıtlarındaki her değişkenin neyi gösterdiğini isteğe bağlı `variables` alanında bildirebilir:

   ```json
   "variables": {"n": {"quantity": "stats.sample_size", "unit": "1", "domain": "integer"}}
   ```

   - `quantity` zorunludur ve noktalı bir kimliktir.
   - `unit` isteğe bağlıdır; yazıldığı gibi karşılaştırılır, dönüştürülmez.
   - `domain` `real` (varsayılan) ya da `integer` olabilir.
   - Bildirilen ama koşulun hiçbir kısıtında geçmeyen değişken şema hatasıdır.

   `variables` bildiren sözleşmenin `schema_version` değeri `"1.2"` olmalıdır. `"1.0"` ve `"1.1"` sözleşmede bu alan reddedilir. Alanı olmayan sözleşmeler sürümlerini ve özetlerini korur.

2. **Kimlik nicelikten gelir.** Bildirilmiş bir değişkenin kimliği `quantity`'sidir:
   - farklı adlarla aynı niceliği bildiren iki koşul tek bir değişkeni kısıtlar;
   - aynı adla farklı nicelikler bildiren iki koşul iki ayrı değişkeni kısıtlar.

3. **Bildirilmemiş ad yalnızca olası çelişki verir.** Bildirilmemiş bir ad yalnızca kendi koşul kimliği içinde tek değişkendir (aynı kimliğin farklı tanımları dahil). Kısıtlar bu kesin okumada çelişmiyor ama bildirilmemiş adlar koşullar arasında tek nicelik sayılınca çelişiyorsa, yanıt `unknown` olur:
   - `possible_conflict` çelişen kısıtları listeler;
   - `note` hangi adların bildirilmesi gerektiğini söyler.

   Kesin `unsat`, yalnızca bildirilmiş kimliklerle bulunan çelişkidir.

4. **Uyuşmayan bildirim karşılaştırılmaz.** Aynı nicelik iki farklı birimle ya da hem `real` hem `integer` olarak bildirilmişse yanıt `unknown` olur ve `problems` bunu söyler.

5. **Tamsayı tanım kümesi.**
   - Tek değişkenli kararda `integer` bir değişkenin sınırları tamsayıya yuvarlanır: `n > 3` değeri `n >= 4` olur, `n < 4` değeri `n <= 3` olur.
   - z3 bu değişkenleri `Int` olarak kurar.

6. **Aynı kimlik, farklı tanım.**
   - Bir koşul kimliğinin her farklı tanımının kısıtları sayılır; hiçbiri atılmaz.
   - `method assumptions` satırı tanımlar tür, denetleyici, kısıt ya da değişken bakımından ayrıştığında `conflict: true` ve `differs_in` verir. Açıklama metnindeki farklılık sayılmaz.

7. **Genel durum.** `review_required` değeri şu durumlarda `true` olur ve genel durumu `pass` olmaktan çıkarır:
   - kesin çelişki;
   - olası çelişki;
   - karşılaştırılamayan bildirim;
   - tanım çatışması.

   Nicel kısıtlar karara bağlanamadığında (`unknown`, örneğin çözücü yokken çok değişkenli kısıt) da genel durum `pass` olamaz. Bu son durum inceleme istemez.

## Neden böyle

- Değişkenleri koşul başına tamamen ayırmak, ADR-0013'ün asıl kullanımını (iki yöntemin örneklem gereksinimlerinin çatışması) bildirim olmadan hiç bulamazdı. Bu da sessiz bir `sat` demektir.
- Adla birleştirmek ise yanlış çelişki üretiyordu.
- Ara çözüm hiçbir yönde sessiz kalmaz:
  - bildirilmemiş adlardan doğan çelişki incelemeye gider ama kesin sayılmaz;
  - kesin karar için nicelik bildirmek gerekir.

## Sınırlar

- Birim dönüşümü yapılmaz: `m` ile `km` aynı niceliğin iki birimi olarak bildirilirse yanıt `unknown`'dır.
- Koordinat sistemi ve referans çerçevesi değişken düzeyinde bildirilmez; portların `frame` alanı ayrıdır.
- Nicelik kimlikleri için ortak bir sözlük yoktur. İki proje aynı niceliğe farklı kimlik verirse iki değişken sayılır ve çelişki bulunmaz. Bu durum `shared_names` ile görünmez; bildirime güvenir.

## Kabul testi

- `tests/unit/test_constraints.py`:
  - `variables` gidiş-dönüşü ve şema 1.2;
  - 1.1'de ret;
  - hatalı bildirimler;
  - JSON şemasıyla uyum;
  - kimliğin nicelikten gelmesi;
  - tamsayı kararı.
- `tests/integration/test_constraint_reasoning.py`:
  - aynı nicelik iki adla verildiğinde `unsat`;
  - iki nicelik tek adla verildiğinde `sat`;
  - bildirilmemiş ortak adda olası çelişki;
  - aynı kimliğin iki tanımı;
  - tamsayı;
  - iki birim;
  - karara bağlanmamış kısıtın `pass`'i engellemesi;
  - CLI çıktısı.
