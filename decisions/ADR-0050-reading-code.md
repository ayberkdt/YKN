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

2. **Girdiye bağlı bir karşılaştırma iki yola da gider.** Her yol, kendisini seçen karşılaştırmalarla birlikte ayrı bir formüldür; hata fırlatan yollar da görünür. Yol sayısı en çok 64'tür. Formüldeki ad, kodun o yolda verdiği addır; aynı sayı başka bir yolda adsız ya da başka bir adla durabilir (V-184).

3. **Tahmin yoktur.** Okunmayan şey nedenini ve satırını taşır; sonucu ona bağlı değilse kimseyi ilgilendirmez, bağlıysa işlev okunmaz ve neden söylenir. Kabul edilen bir şey varsa (okunmayan bir denetimin geçtiği, bir `try` içinde hata olmadığı, bir işlevin aynı girdiye aynı yanıtı verdiği) yanıtta satırıyla yazar.

4. **Sayı yazıldığı gibidir.** `0.1` onda birdir; kayan noktalı sayıya çevrilmesi bir yuvarlamadır ve [ADR-0049](ADR-0049-rounding-bounds.md) onu sayar.

5. **Çağrılan işlevlerin de kaynağı okunur.** Uzun bir döngüsü olan işlev formülde adıyla kalır (`angle = eccentric_anomaly(…)`); `--keep` başka bir işlevi de böyle bırakır. Yuvarlama sınırı aranırken her döngü sonuna kadar izlenir.

6. **`--is FORMÜL` iki soru sorar.** Önce iki formül, kurayla çekilen 24 noktada altmış basamakla hesaplanır. Bir noktada ayrılıyorlarsa ve fark daha çok basamakta da duruyorsa iş biter: girdiler, iki değer ve varsa aradaki sabit çarpan yazılır. İkinci hesap yüz yirmi basamakla yapılır. Fark, hesapta geçen en büyük sayının yanında çok küçükse gerektiği kadar basamak daha eklenir; 1.500 basamak da yetmiyorsa o nokta atlanır. (V-179 ve V-183: birbirini götüren terimlerden kalan artık fark sayılıyordu.) İki değer on iki basamaktan çok tutuyorsa yanıt bunu da yazar: "they agree to 17 digits", yani birinde yuvarlanmış bir sayı olabilir. Hepsinde aynılarsa, biri ötekinden kesin cebirle türetilir (`ykn.theory`). "Aynı formül" yalnızca türetim bulununca söylenir; yalnızca noktalarda tutuyorsa "karar verilemedi" denir ve çıkış kodu 3 olur.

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

12. **Bir girdi, aksi söylenmedikçe sayıdır** (`ykn.reading.same`, `ykn.reading.enums`, 2026-12-27). Kaynak onu sayı olmayan bir şeyle karşılaştırıyorsa kimse hangisi olduğunu söylememiş demektir. Seçim sessizce yapılmaz:
    - *Varsayılan değer varsa* onun gittiği yol okunur ve yanıtta yazar. Varsayılan değer bir sabitin, bir işlevin, bir türün ya da bir numaralandırma üyesinin adı olabilir (`edition=TENTH`, `mode=Mode.FAST`).
    - *Yoksa* YKN sorar: "say which one with --with mode=Mode.FAST". Metin, işlev, tür, üye, `is True` ve bir sözlüğün anahtarı için de böyledir.
    - *Kaynak bir tür şart koşuyorsa* (`isinstance(n, int)`, `callable(f)`, `mask is not None`, tür notu) önce sayı denenir. Reddedilirse kaynağın istediği denenir: `n` bir `int`, `f` bir işlev, `orbit` o sınıfın bir nesnesi, `mask` `None`. Neyin kabul edildiği yanıtta "taken for granted" satırında yazar; `prove_formula` da onu bir varsayım sayar.
    - *O da reddedilirse* yanıt "raises TypeError" değil, neyin bilinmediğidir: "it raises TypeError if table is a number, and what else it can be is not known". Yalnızca hata veren bir işlev ancak gerçekten öyleyse böyle okunur; örneğin varsayılan değerleri birbirini tutmuyorsa.
    - *Gövdesi olmayan bir yöntem* (`Protocol`, `abstractmethod`, `raise NotImplementedError`) `None` döndürüyor sayılmaz. Gerçeğini alttaki sınıf yazar; burada adıyla kalır.
    - `--with`, `--shape` ya da `--free` ile verilen ad işlevin girdisi değilse yanıt verilmez. Kod okunmayan bir işlevin ne döndürdüğünü soruyorsa (`isinstance(solve(x), int)`) bunun yanıtı da tahmin edilmez.

13. **İşleç, nesnenin sınıfında ne yazıyorsa onu yapar** (`ykn.reading.objects`). Projenin bir sınıfından nesneler için `a + b` `a.__add__(b)` olarak, `a[0]` `a.__getitem__(0)` olarak okunur; toplama olması gerekmez. Sınıfın tanımlamadığı işleç okunmaz: "p is an object of Plain and used as a number". Veri sınıflarının eşitliği alan alan, `NamedTuple` sırasıyla okunur.

14. **Çalışırken değişen, değişmiyor sayılmaz.** Bir modülün listesi, sözlüğü ya da nesnesi yapıldıktan sonra aynı dosyada değiştiriliyorsa okunmaz (`ykn.catalog.changes`). İşlevin kendisi modülün listesini değiştiriyorsa bir sonraki çağrı başka bir şey verir; bu da söylenir. `global` ile değiştirilebilen bir sabitin değeri modülün verdiği değerdir ve kabul edilenler arasında yazar. `zip`, `map` ya da üreteç bir kez dolaşılır; ikinci kez dolaşan kod okunmaz, çünkü Python orada boş bir dizi bulur.

15. **Bir yolun koşulları birkaç sözcükle yazılır** (`ykn.reading.when`). Çizelgede satır satır ilerleyen kod, yirmi karşılaştırma yerine `0.875 < Do/inch < 1` diye okunur. Kısaltma yalnızca aynı şeyin sayılarla karşılaştırılmasında yapılır; koşulun kendisi JSON yanıtında bütünüyle durur.

16. **Uzunluğunu kimsenin söylemediği liste kısa bir uzunlukla okunur ve bu söylenir** (2026-12-27). `sum(x)/len(x)` için kaynak bir uzunluk vermez. Eskiden yanıt yalnızca "x is a sequence whose length is not known" idi.
    - Sırayla 3, 2, 4, 5, 6 ve 8 denenir; işlevin hata vermeden bir şey döndürdüğü ilk uzunluk alınır. Yanıtta yazar: "read for x of length 3, which the source leaves open (--shape x=4 changes that)". `--shape` ile söylenen uzunluğa dokunulmaz.
    - Tür notu yol gösterir: `Sequence[float]` bir liste, `tuple[float, float]` iki sayıdır. `x @ P @ x` içinde `P` bir matristir, çünkü kitaplar matrisi büyük harfle yazar.
    - Liste ile dizinin ayrı şeyler yaptığı yerde (`2 * x`, `x + y`) hangisinin alındığı kabul edilenler arasında yazar.
    - Hiçbir uzunlukla okunamıyorsa işlev bir de uzunluksuz okunur; ondan bir formül çıkıyorsa yanıt odur. O da olmuyorsa ilk uzunluğun neden okunmadığı yazılır.
    - İspat isteyen yerde bu yapılmaz: `prove_formula` ve yuvarlama sınırı uzunluğu sorar. Üç sayı için türetilen bir formül dört sayı için türetilmiş değildir.

17. **Kitaplığın hesapladığı birkaç işlev daha okunur** (2026-12-27): `erf`, `erfc`, `gamma`, `lgamma`, `cbrt` (`math`, `scipy.special`), `statistics.NormalDist`'in `cdf`, `pdf` ve `zscore`'u, bilinen tam sayılar için `factorial`, `comb`, `perm`, `gcd`, `lcm`, `isqrt`, `ldexp`. Kuram dili bunları tanımaz; formülde adlarıyla kalırlar ve iki formül yalnızca noktalarda karşılaştırılır.

18. **`--is` formülü makalede durduğu gibi alır** (2026-12-27). Kural yalnızca bu komut içindir. `prove_formula` ve kuram dosyaları katı yazımı ister, çünkü orada yanlış anlaşılan bir formül kayda geçerdi.
    - `Re^0.8` ve `x^(1/3)` türetimde `exp(0.8*log(Re))` olur. Bu `Re > 0` ister, yanıtta da yazar.
    - Çarpma işareti olmayan yazımı ve LaTeX'i [ADR-0055](ADR-0055-docstring-formulas.md)'in okuyucusu okur. Nasıl anlaşıldığı "read as T = 2*pi*sqrt(a^3/mu)" satırında durur.
    - Bir yanı kök ya da kare olan eşitlik (`1/sqrt(f) = -2*log10(x)`) öteki yanın negatif olmadığı girdiler içindir. Yanıt bunu koşul olarak yazar.

19. **`--with` ile verilen sayı yazıldığı gibidir** (2026-12-27). `--with e=0.1` onda birdir, 0,1'e en yakın kayan noktalı sayı değil. Kaynaktaki sayılar zaten böyle okunuyordu.

20. **Yanıtı belli olan karşılaştırma yeni bir yol açmaz** (2026-12-27). `x < 0.5` tuttuktan sonra `x <= 1` sorulmaz. Eskiden hiçbir girdinin gidemeyeceği yollar da listeleniyordu; altmış dört yol sınırını dolduranlar da oluyordu.

## Ne kadar güvenilir

Okuyucunun kendisi ispatlanmadı. Yerine şu yapıldı (V-171, diziler için V-176, vektörler için V-179, girdinin ne olduğu için V-180): işlevler gerçekten çalıştırılıp okunan adımların verdiği kayan noktalı sayıyla karşılaştırıldı; karşılaştırma son bite kadardır. Test takımındaki örnek işlevlerin bütün yollarında, `fluids` 1.3.1'in karşılaştırılabilen 488 işlevinin 481'inde ve Uncertis'in 61 işlevinin hepsinde sonuçlar aynı. `fluids`'teki yedi farkın hepsi tanım kümesinin dışında: `try` içinde hata oluşması, kullanılmayan bir ara değerin taşması ve negatif sayının kesirli kuvveti.

Yayımlanmış altı pakette de denendi ([`benchmarks/reading_packages.py`](../benchmarks/reading_packages.py), V-180, V-184): `fluids` 1.3.1, `ht` 1.2.0, `chemicals` 1.5.2, `hapsira` 0.18.0, `skyfield` 1.55, `filterpy` 2.0.0. 1.402 işlev, kendi belgelerindeki örneklerin girdileriyle ve rastgele girdilerle 40.691 noktada okunan formülle aynı sayıyı verdi (10⁻⁹ göreli fark içinde). Üç işlev 33 noktada ayrıldı; hepsinde fark kayan noktalı hesaptandır. 670 işlev okunmadı ve nedeni yazıldı. Uncertis'in liste alan 294 işlevi de çalıştırılınca okunan formülün sayısını verdi.

**26 Aralık'tan 27 Aralık'a kadar verilen yanıtların bir bölümü yanlıştı** (V-180). O karşılaştırmalar yalnızca sayı alan işlevlere bakıyordu. `isinstance` soran, metin alan, varsayılan değeri bir sabitin adı olan ya da projenin sınıflarıyla çalışan işlevler hiç sınanmamıştı.

## Reddedilen seçenekler

- **İşlevi çalıştırıp izlemek** (scikit-verify'ın yolu). Yalnızca o koşunun geçtiği yolu gösterir ve projenin kodunu çalıştırır; YKN denetimde proje kodu çalıştırmaz.
- **SymPy.** Bağımlılık getirirdi ([ADR-0001](ADR-0001-name-and-license.md)). Sadeleştirmesi hangi koşula dayandığını söylemez; YKN'nin türetimi söyler.
- **Dil modeline sormak.** Yanıtı denetlenemezdi. Bir ajan formülü okuyup `--is` ile sorabilir; yanıtı YKN verir.

## Kapsam dışı ve açık kalanlar (`pending`)

- Her uzunluk için geçerli bir formül. Yanıt belli bir uzunluk içindir; toplam işareti (Σ) ile yazılmaz. Vektör iki ya da üç sayıdır; matrisler sayı sayı sorulur.
- `float32` ve karmaşık diziler; `einsum`, `linalg.solve`, `linalg.inv`, `cumsum`.
- `floor`, `round`, `%` ve sayısal çözücüler (`scipy.optimize`, `scipy.integrate`). Yakınsayana kadar dönen döngüler de (Newton yinelemesi gibi) okunmaz.
- Altmış dörtten çok yolu olan işlevler ve bir yolunda `nan` döndürenler.
- Yuvarlama hatasını bilerek hesaplayan kod (iki parçalı aritmetik). Okuyucu gerçel sayılarla çalışır; orada o hata sıfırdır.
- Karmaşık sayılar.
- `max` ve `min` formülde kalır, ama cebir onları tanımaz.

## Geri alma

`ykn read` hiçbir kayda yazmaz. Komutu, `src/ykn/reading` paketini ve kuram dilindeki üç işlevi kaldırmak yeter; bu işlevleri kullanan kuram dosyaları o zaman okunmaz.
