# ADR-0047: Aynı varsayımlardan başka ne çıkıyor, ne eksik

Durum: Önerildi (2026-12-25) · Tarih: 2026-12-25 · Karar sahibi: depo sahibi

## Bağlam

[ADR-0045](ADR-0045-theories.md) yazılmış bir sonucu denetler. Yeni bir sonuca götüren sorular başkadır:

- Bu varsayımlar, ölçebildiğim büyüklükler arasında başka hangi yasaları veriyor?
- Umduğum sonuç çıkmıyorsa ne eklemem gerekir?
- Zaman içinde ne sabit kalıyor?
- Bir sonuç, yazıldığından ne kadar daha geniş geçerli?

Araç bunlara yanıt üretirse iki tehlike doğar: türetimi olmayan bir formülü yasa diye sunmak ve bilinen bir şeye "yeni" demek.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "On ikinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Rosen, Sidman ve Theran, "Algebraic matroids in action", arXiv:1809.00865 | Yazar özeti ve arama özeti | Verilen büyüklükler arasındaki en küçük bağlı kümeler ve her birinin tek denklemi |
| Srivastava vd., AI-Noether, arXiv:2509.23004 | Makale, s. 1–15 ve 22–23 | Eksik varsayımı, hedef eklenince oluşan çözüm kümesinin parçalarında aramak |
| Recio ve Vélez, "Automatic Discovery of Theorems in Elementary Geometry", J. Automated Reasoning 23, 1999 | Aktarım | Çıkmayan bir teoreme eksik koşulu bulmak |
| Liu, Sturm, Bharadwaj, Silva ve Tegmark, "Discovering New Interpretable Conservation Laws as Sparse Invariants", arXiv:2305.19525 | Yazar özeti | Korunan büyüklüğü bilinen terimlerin bileşimi olarak aramak |
| Tsoukalas vd., "Learning Interestingness in Automated Mathematical Theory Formation", arXiv:2511.14778 | Başkasının özeti | Kendiliğinden üretilen sonuçların çoğunun sıradan olması |

## Karar

1. **`ykn theory laws` bir yasa listesi verir.** Kullanıcı büyüklükleri seçer (`--among`) ya da dosyada `measured = true` ile işaretler. Varsayımların birbirine bağladığı en küçük kümeler bulunur; her küme için tek bir denklem vardır. Kümeler ve denklemler, varsayımları sağlayan rastgele noktalardan bir asal sayıya göre kalanlarla okunur. **Listeye yalnızca türetimi denetlenmiş yasa girer.** Bağlı olduğu görülen ama denklemi ya da türetimi bulunamayan küme ayrı satırda "open" olarak durur.

2. **Her yasanın yanında üç bilgi vardır:** dosyada yazılı olup olmadığı, hangi varsayımlardan çıktığı ve büyüklüklerin birimsiz çarpımları. Varsayım listesi kısaltılır: çıkarıldığında türetimi bozmayan varsayım yazılmaz.

3. **`ykn theory missing` boşluğu kapatanları önerir.** Üç tür öneri vardır: dosyada olup kullanılmayan bir varsayım, sıfır olmaması gereken bir ifade (bir büyüklük ya da ikinci derece denklemin öteki kökünü eleyen koşul), kimsenin yazmadığı bir denklem. Denklem ancak dört koşulda önerilir: varsayımlar ve sonuç birlikte tuttuğunda o da tutuyor, varsayımlardan tek başına çıkmıyor, varsayımlara eklenince sonucu veriyor, varsayımlarla birlikte sağlayan sayılar var. Hangisinin doğada tuttuğunu komut söylemez ve bunu yazar.

4. **`ykn theory constant` korunan büyüklükleri bulur.** Seçilen yapı taşlarının belli bir dereceye kadar çarpımları denenir. Her biri türetimle gelir. Bu biçimde başka korunan büyüklük olmadığı kesinse söylenir, değilse nedeni yazılır. Bir anda tutan varsayım kullanılmaz. Logaritma gibi işlevler ancak adları verilince denenir; dosyada geçip denenmeyenler de yazılır.

5. **`ykn theory needs` sonucun gerçek sınırını verir.** [ADR-0045](ADR-0045-theories.md)'in 6. maddesindeki `Σ Kᵢ·δᵢ = 0` eşitliği, varsayımların hepsinden zayıf tek bir koşuldur. Jacobi sabiti örneğinde üç hareket denklemine düşen terim `x'·δ₁ + y'·δ₂ + z'·δ₃`'tür: hıza dik olan her ek kuvvet sabiti korur.

6. **"Yeni" denmez.** Çıktı "not stated in this file" ve "whether it is known in the literature is open" yazar; JSON'da `literature: "not searched"` durur. Literatür taraması kullanıcının işidir. Yazılı bir sanı (`conjecture` türünde not) türetildiğinde `ykn theory check` bunu söyler.

7. **Küçük terim atılmışsa yasalar yine kesindir.** Atma kuralı bu aramalarda kullanılmaz ve kullanılmadığı yazılır.

## Yayımlanmış sistemlerle deneme

`benchmarks/theory_noether.py`, AI-Noether'ın deposundaki on iki fizik sistemini okur (d033fd2, MIT). Dosyalar depoya alınmadı. İşaretler dosyalarda yok; fiziğin işaret vermediği birkaçı dışında bütün büyüklükler artı sayıldı.

| Soru | Yanıt |
|---|---|
| 14 hedef varsayımlardan çıkıyor mu? | 14'ü de çıkıyor; her biri 1 saniyenin altında |
| Gereken varsayımlar | Her hedef için tek yol var ve liste tam. Gereken 70 varsayımın her biri için, o olmayınca hedefi bozan sayılar bulundu |
| Gerekmeyenler | Hall etkisinde 2, foto-Hall etkisinde 1, esnek olmayan çarpışmada 7 varsayım; görelilik yasalarının üç hedefinde 3, 3 ve 5 |
| Gereken bir varsayım silinince `missing` ne öneriyor? | 70 durumun 63'ünde silinen denklemin kendisini, 5'inde öteki varsayımlar altında ona eşdeğer bir denklemi, 2'sinde boşluğu kapatan başka denklemleri |

Makale (s. 12–13) uzunluk kısalması için `A3`'ü de gerekli sayıyor. Hedef `A4` ve `A7`'den çıkıyor: `L₀² = t²(c² − v²)/4` ve `L·c = t(c² − v²)/2` birlikte `L²c² = L₀²(c² − v²)` verir.

Makaledeki geri bulma oranlarıyla (Tablo 1 ve 4) karşılaştırma yapılmadı. Orada her sistemin bütün varsayımları siliniyor ve "bulundu" ölçütü başka. YKN'de birden çok varsayımın birlikte silinmesi ve gürültülü hedef denenmedi.

## Reddedilen seçenekler

- **Türetimi olmayan yasayı da listelemek.** Rastgele noktalarda tutan bir denklem büyük olasılıkla doğrudur. Yine de "gösterildi" ile aynı listede durmamalı.
- **Çözüm kümesini tam olarak ayrıştırmak** (birincil ayrışım, Gröbner tabanlarıyla). AI-Noether böyle yapıyor ve Macaulay2'ye dayanıyor. Rastgele noktalar aynı soruyu bağımlılıksız ve hızlı yanıtlıyor; bulduğu her şey ayrıca türetildiği için rastlantı sonucu etkilemez.
- **Yasaları ilginçliğe göre sıralamak.** Ölçütü yok. Liste kısadır, çünkü yalnızca en küçük kümeler yazılır.
- **Dil modeline yeni yasa önertmek.** YKN'nin işi öneriyi üretmek değil sınamaktır. Bir ajan önerisini `ykn theory needs DOSYA "FORMÜL"` ile sınatabilir.
- **Literatürü kendiliğinden taramak.** Ağ ister ve "bulunamadı" sonucu "yeni" diye okunurdu.

## Kapsam dışı ve açık kalanlar (`pending`)

- **Hiçbir sonuca "yeni" denemez, çünkü hiçbiri literatürde aranmadı.** Örneklerin verdiği yasalar bilinen yasalardır: ikili yıldızın kütle fonksiyonu, enerji, açısal momentum, Laplace vektörü, Jacobi sabiti. [Uncertis denemesinde](../adoption/uncertis_theories.md) beş teoremin yazıldığından daha geniş geçerli olduğu görüldü; bu genişletmelerin bilinip bilinmediği de araştırılmadı.
- Yasalar en çok 8 büyüklük, 9. derece ve 10 terimle sınırlıdır. Eksik denklem en çok 5, hiç öneri yoksa 7 büyüklük içerir.
- `missing` tek bir denklem önerir. İki varsayım birden eksikse ikisini ayrı ayrı bulmaz.
- Gürültülü veriden yasa çıkarılmaz; bu, AI-Hilbert gibi araçların işidir.
- Önerilen denklemin anlamı kullanıcıya kalır. Aynı boşluk çoğu zaman birkaç denklemle kapanır.

## Geri alma

`ykn.theory.laws`, `ykn.theory.conserved`, `ykn.theory.samples` ve üç komut silinir. `samples` türetim aramasında da eleme için kullanılıyor; silinirse arama yavaşlar, yanıtı değişmez.

## Sonuçlar

- Kepler'in üçüncü yasasından kütle çekim varsayımı silindiğinde `missing` ilk denklem olarak Newton'un çekim yasasını öneriyor: `F1*a^2 = G*m1*m2`.
- Ay'la dönen çerçevede, hangi derece ve mertebeden olursa olsun çerçevede sabit duran her çekim alanı için korunan büyüklük söylenmeden bulunuyor: `x^2*w^2 + y^2*w^2 - x'^2 - y'^2 - z'^2 + 2*U`.
- Kanıt: `tests/unit/test_theory_laws.py`, `tests/unit/test_theory_needs.py`, V-166.
