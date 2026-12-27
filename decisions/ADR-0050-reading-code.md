# ADR-0050: Kodu formül olarak okumak

Durum: Önerildi (2026-12-26; uygulandı) · Tarih: 2026-12-26 · Karar sahibi: depo sahibi

## Bağlam

YKN'nin zincirinde bir halka eksikti. Kuram dosyası bir formülün hangi varsayımlardan çıktığını gösteriyor, kanıt günlüğü bir işlevin sınandığı noktalarda doğru sonuç verdiğini söylüyor. "Bu işlev gerçekten o formülü mü hesaplıyor?" sorusunu ise kimse sormuyordu; yanıtı makaleyi ve kodu yan yana okuyan kişiye kalıyordu.

Bu okuma çoğu zaman yapılmıyor ya da gözden kaçırıyor. SciCoQA 635 makale–kod uyuşmazlığı topladı; 92'si gerçek depolardan. Sınanan dil modellerinin en iyileri gerçek uyuşmazlıkların yalnızca %46,7'sini buldu.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "On üçüncü tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Baumgärtner ve Gurevych, "SciCoQA", arXiv:2601.12910, ACL 2026 | Özet; arama sonucunda | Sorunun varlığı ve ölçüsü |
| scikit-verify 0.4.1, PyPI | Yalnızca tanıtım sayfası; kaynak kodu indirilmedi | En yakın araç: tek bir koşuyu izleyip SymPy ifadesine çeviriyor |

## Karar

1. **`ykn read İŞLEV` işlevin formülünü kaynağından okur; hiçbir şey çalıştırmaz.** Söz dizimi ağacı, sayıların yerine işlem adımları konarak izlenir (`ykn.reading.interpreter`). Girdilere bağlı olmayan her şey yerinde bilinir: `range(20)` yirmi kez dönülür, `if order == 2` tek yola gider.

2. **Girdiye bağlı bir karşılaştırma iki yola da gider.** Her yol, kendisini seçen karşılaştırmalarla birlikte ayrı bir formüldür; hata fırlatan yollar da görünür. Yol sayısı en çok 64'tür.

3. **Tahmin yoktur.** Okunmayan şey nedenini ve satırını taşır; sonucu ona bağlı değilse kimseyi ilgilendirmez, bağlıysa işlev okunmaz ve neden söylenir. Kabul edilen bir şey varsa (okunmayan bir denetimin geçtiği, bir `try` içinde hata olmadığı, bir işlevin aynı girdiye aynı yanıtı verdiği) yanıtta satırıyla yazar.

4. **Sayı yazıldığı gibidir.** `0.1` onda birdir; kayan noktalı sayıya çevrilmesi bir yuvarlamadır ve [ADR-0049](ADR-0049-rounding-bounds.md) onu sayar.

5. **Çağrılan işlevlerin de kaynağı okunur.** Uzun bir döngüsü olan işlev formülde adıyla kalır (`angle = eccentric_anomaly(…)`); `--keep` başka bir işlevi de böyle bırakır. Yuvarlama sınırı aranırken her döngü sonuna kadar izlenir.

6. **`--is FORMÜL` iki soru sorar.** Önce iki formül, kurayla çekilen 24 noktada altmış basamakla hesaplanır. Bir noktada ayrılıyorlarsa ve fark yüz yirmi basamakta da duruyorsa iş biter: girdiler, iki değer ve varsa aradaki sabit çarpan yazılır. (İkinci hesap V-179 ile geldi: birbirini götüren terimlerden kalan yuvarlama artığı fark sayılıyordu.) Hepsinde aynılarsa, biri ötekinden kesin cebirle türetilir (`ykn.theory`). "Aynı formül" yalnızca türetim bulununca söylenir; yalnızca noktalarda tutuyorsa "karar verilemedi" denir ve çıkış kodu 3 olur.

7. **Eksik koşul kullanıcıya söylenir.** Türetim bir girdinin işaretine dayanıyorsa ve bunu kimse söylememişse, yetecek en zayıf işaretler aranır ve yazılır: "provided that a >= 0 and mu >= 0".

8. **`--from a=6500..42000` yuvarlama hatasının sınırını verir.** Yanında kurayla çekilen noktalarda görülen en büyük hata durur: biri ispattır, öteki ispatın ne kadar sıkı olduğunu gösterir. Kayan noktalı sayıların karşılaştırmada başka yola sapabileceği yer varsa ne kadar yakında olduğu yazılır.

9. **Kuramlar `asin`, `acos`, `atan` işlevlerini ve `pi` sayısını tanır.** `pi`, bildirilmeden kullanılabilen tek büyüklüktür ve 3,14159… sayısının kendisidir: `S = pi*r^2` ise `S < 4*r^2` türetilir. İlk yazımda herhangi bir artı sayı sayılıyordu; bu, doğru sonuçların reddedilmesine yol açtı (V-174).

10. **Diziler NumPy'deki gibidir** (`ykn.reading.arrays`, 2026-12-27). Bir dizinin parçası kopya değildir: `v = state[3:]` yazıldıktan sonra `v[0] = 0` `state[3]`'ü de değiştirir. Bu yüzden dizinin her sayısının bir gözü vardır ve parçası aynı gözleri gösterir. Değişen uzunluklar NumPy'nin kuralıyla birbirine uydurulur, `axis` ve `ord` okunur. Üç şey okunmaz ve nedeni yazılır:
    - tam sayılardan yapılmış bir diziye kesirli sayı koymak, çünkü NumPy kesri atar (`x = np.array([0, 0]); x[0] = 1.5` sonunda 1 vardır);
    - `reshape` ya da `ravel` sonrasında dizinin değiştirilmesi, çünkü NumPy bazen kopya çıkarır, bazen çıkarmaz;
    - sayı mı dizi mi olduğu bilinmeyen bir girdinin toplamı, boyu ya da `@` çarpımı.

    Adıyla verilen her seçenek ya okunur ya da işlevi okunmaz yapar. Sessizce geçilen seçenek yoktur. Python'un hata vereceği yer de okunmaz: `math.sqrt` bir dizi alınca formül çıkmaz, nedeni yazılır.

11. **Vektörler kitaptaki gibi yazılır ve sorulur** (`ykn.reading.vectors`, `ykn.reading.together`, 2026-12-27).
    - *Sorarken.* `--shape r=3 --is "a = -mu*r/norm(r)^3"` üç sayının üçünü de sorar. `dot`, `cross`, `norm` ve `vec` kuramlardaki tanımlarıyla ([ADR-0054](ADR-0054-vectors-and-fields.md)) açılır; `r[0]`, `r.x` ve `y[0:3]` de okunur. Yanlış olan sayı adıyla ve iki değeriyle söylenir. Uzunluk tahmin edilmez: kimse söylememişse ve kaynak da `x, y, z = r` diye ayırmıyorsa dizinin adı kullanılamaz.
    - *Yazarken.* Üç sayının formülü üst üste konur. Aynı oldukları yerde bir sayı, bir dizinin birinci, ikinci ve üçüncü sayısının durduğu yerde o dizi, sayıların döndüğü yerde vektörel çarpım vardır. Bulunan satır yalnızca bir tahmindir: sayılara geri açılır ve ancak kesin cebir aynı üç formülü veriyorsa yazılır. Vermiyorsa her sayının kendi satırı kalır.
    - *Düzenleyicide.* İmlecin altında, uzunluğu bilinmeyen dizi üç sayıyla okunur ve bu, formülün üstünde söylenir.

## Ne kadar güvenilir

Okuyucunun kendisi ispatlanmadı. Yerine şu yapıldı (V-171, diziler için V-176, vektörler için V-179): işlevler gerçekten çalıştırılıp okunan adımların verdiği kayan noktalı sayıyla karşılaştırıldı; karşılaştırma son bite kadardır. Test takımındaki 28 örnek işlevin bütün yollarında, `fluids` 1.3.1'in karşılaştırılabilen 488 işlevinin 481'inde ve Uncertis'in 61 işlevinin hepsinde sonuçlar aynı. `fluids`'teki yedi farkın hepsi tanım kümesinin dışında: `try` içinde hata oluşması, kullanılmayan bir ara değerin taşması ve negatif sayının kesirli kuvveti.

## Reddedilen seçenekler

- **İşlevi çalıştırıp izlemek** (scikit-verify'ın yolu). Yalnızca o koşunun geçtiği yolu gösterir ve projenin kodunu çalıştırır; YKN denetimde proje kodu çalıştırmaz.
- **SymPy.** Bağımlılık getirirdi ([ADR-0001](ADR-0001-name-and-license.md)). Sadeleştirmesi hangi koşula dayandığını söylemez; YKN'nin türetimi söyler.
- **Dil modeline sormak.** Yanıtı denetlenemezdi. Bir ajan formülü okuyup `--is` ile sorabilir; yanıtı YKN verir.

## Kapsam dışı ve açık kalanlar (`pending`)

- Uzunluğu bilinmeyen diziler. `--shape r=3` belli bir uzunluk için okur; toplam işareti (Σ) yoktur. Vektör iki ya da üç sayıdır; matrisler sayı sayı sorulur.
- `float32` ve karmaşık diziler; `einsum`, `linalg.solve`, `linalg.inv`, `cumsum`.
- `floor`, `round`, `%` ve sayısal çözücüler (`scipy.optimize`, `scipy.integrate`).
- Karmaşık sayılar.
- `max` ve `min` formülde kalır, ama cebir onları tanımaz.

## Geri alma

`ykn read` hiçbir kayda yazmaz. Komutu, `src/ykn/reading` paketini ve kuram dilindeki üç işlevi kaldırmak yeter; bu işlevleri kullanan kuram dosyaları o zaman okunmaz.
