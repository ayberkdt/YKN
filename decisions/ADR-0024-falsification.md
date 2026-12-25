# ADR-0024: Yanlışlama koşucusu

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

YKN'de bir test yalnızca koştuğu noktaları gösterir. Bir aralık üzerindeki iddiayı bozan girdiyi arayan bir araç yoktu ve bulunan karşı örneğin yeri kayda giremiyordu: kapsam değerleri JSON tamsayısı olduğundan `x = 0,83`'te kalan bir test bu yeri yazamaz, kaydı "hedefte kalmış olabilir" düzeyinde kalırdı ([ADR-0022](ADR-0022-refuting-failures.md)).

"500 rastgele girdide geçti" diyen bir testin sayıları da denetlenemiyordu. Kalan girdileri atmak ya da girdileri elle seçmek kayıtta iz bırakmaz.

## Kaynak

Corso ve diğerleri, arXiv:2005.02979 ([literatür notu](../research/04_literature_2026-12.md), "Yedinci tur"):

- Bölüm 2.3, denklem 3 ve 5: karşı örnek aramak ile başarısızlık olasılığını kestirmek ayrı problemlerdir.
- Bölüm 3.2: özelliğin gürbüzlüğü negatifse özellik bozulmuştur.
- Bölüm 3.4.1, denklem 16–17: bağımsız örneklerle başarısızlık olasılığının sınırı; hiç başarısızlık yoksa `Pr[P ≥ p₀] ≤ 2·exp(−2N·p₀²)`.

Yönlendirilmiş arama yordamı ve tohumun türetilmesi YKN'nin tasarımıdır.

## Karar

1. **`falsify(margin, statement=, box=, trials=, max_failure_rate=, confidence=, directed=0, seed=None)`** (`ykn.evidence.pytest_plugin`). `margin(**girdi)` özelliğin bozulmaya ne kadar uzak olduğunu verir; negatif değer karşı örnektir. Kutunun her boyutu `[alt, üst]` (düzgün), `{"log": [alt, üst]}` ya da `{"integer": [alt, üst]}` olur. Arama iki evrelidir:
   - `trials` bağımsız rastgele girdi;
   - `directed` ek girdi, en küçük marjların çevresinde birim küpte pusula aramasıyla. Adım küçülünce arama sıradaki en düşük rastgele girdiden yeniden başlar.

   Bütçe sonuna kadar harcanır; karşı örnek bulunduysa en kötüsüyle `AssertionError` verilir.

2. **`falsification` çalışması** (`ykn.evidence.falsification`). Kayda girdiler değil marjlar girer. Girdi dizisi kutunun, tohumun ve o ana kadarki marjların belirlenimci bir fonksiyonudur; denetim diziyi yeniden üretir ve kayıtlı marjları ona verir. Bir marj eksik ya da fazlaysa dizi tutmaz ve çalışma `invalid` olur: `pass` diyen kayıt `SE4014` alır ve sayılmaz. Bu yüzden diziyi üreten kod kaydın biçiminin parçasıdır ve değişmez; `tests/unit/test_falsification.py` diziyi sabit değerlerle tutar. Başka bir arama yordamı ayrı bir çalışma türü olur.

3. **Hüküm.** Karşı örnek varsa `not_verified`. Yoksa rastgele evrenin tek yanlı Clopper–Pearson üst sınırı, `1 − (1 − güven)^(1/N)`, beyan edilen `max_failure_rate` değerini aşmıyorsa `verified`. Bu sınır kesindir ve denklem 17'deki Hoeffding sınırından dardır: `N = 100` ve %95 güvende 0,0295'e karşı 0,136. Yönlendirilmiş girdiler orana katılmaz, çünkü bağımsız çekilmemişlerdir.

4. **Tohum.** Oranın sınırı, tohum sonuçlara bakılmadan seçildiyse geçerlidir. `seed` verilmezse çalışma onu kendi tanımının (önerme, kutu, bütçe) özetinden türetir ve seçecek bir şey kalmaz. Testin seçtiği tohum hükmü `conditional` yapar (`SE4016`).

5. **Karşı örneğin yeri.** Kalan bir kaydın çalışması karşı örnek içeriyorsa denetim `refutes` sorusunu o noktalar için sorar; satır noktaları `failed_at` alanında taşır. Hedefin içindeki bir nokta iddiayı çürütür, hedefin dışındakiler iddiaya dokunmaz.

6. **Arama kapsama değildir.** Geçen bir arama, çizilen boyutlardan birini söyleyen hiçbir senaryoyu kapsamaz ve aralık iddiasına uygulanmaz. `verification coverage` aramaları `searches` alanında ayrı verir: girdi sayısı, kutudaki başarısızlık oranının üst sınırı, en küçük marj. Kapsamında liste hâlinde nokta yazan bir test bu boyutu `falsify` ile tararsa boyut kayıttan düşer; test o noktaları koşmamıştır.

7. Sonlu olmayan marj (artı sonsuz dışında) başarısızlıktır ve `null` olarak yazılır.

## Reddedilen seçenekler

- **Hypothesis:** girdileri bağımsız çekmez ve kendi sezgileriyle seçer; oran sınırı vermez ve denetim girdileri yeniden üretemez. Yeni bağımlılık da ister. Hypothesis ile yazılmış bir test `code_test` olarak kaydedilmeye devam eder.
- **Karşı örnek bulununca durmak:** kalan bütçe başarısızlığın ne kadar seyrek olduğunu gösterir; erken durmak deneme sayısını sonuca bağlardı.
- **Girdileri kayda yazmak:** kayıt büyürdü ve denetim yine de hangi girdilerin atıldığını bilemezdi.
- **Marjdan güven aralığı çıkarmak:** marjın dağılımı bilinmiyor; yalnızca işareti kullanılır.

## Kapsam dışı ve açık kalanlar (`pending`)

- Marjlar testin bildirdiği sayılardır. Denetim kodu koşturmadığı için onları yeniden hesaplamaz; bu, YKN'nin bütün çalışmalarında geçerlidir.
- Oran, kutudaki örnekleme dağılımına göredir, yöntemin gerçek kullanımındaki girdilere göre değil.
- Ayrık seçenek boyutları ve boyutlar arası kısıtlar.
- Dağılım ölçüleri (Corso ve diğerleri, denklem 18–23) aramaya eklenmedi. Noktaların kutuyu ne kadar sık örttüğü sorusunu [ADR-0035](ADR-0035-cover-study.md) eğim beyanıyla birlikte ele alır.

## Geri alma

`falsify` ve çalışma türü ekleme niteliğindedir. Silinirse var olan kayıtlar `invalid` çalışma taşır ve `SE4014` alır.

## Sonuçlar

- Yeni bağımlılık ve şema değişikliği yoktur. Rastgele sayılar standart kütüphanenin `random.Random` üretecinden gelir; Python 3.11–3.15'te aynı diziyi verdiği sınanır.
- Kanıt: `tests/unit/test_falsification.py` (girdilerin tohumdan ayrı bir kodla üretilmesi, düşürülen ve eklenen marjın yakalanması, yönlendirilmiş evrenin rastgele evrenin kaçırdığı `10⁻⁴` yarıçaplı bölgeyi bulması, boyutların dağılımı), `tests/integration/test_falsification_records.py` (kayıttan denetime; kalan girdisi gizlenmiş bir kaydın reddi).
