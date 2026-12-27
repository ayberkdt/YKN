# ADR-0049: Yuvarlama hatasının ispatlı sınırı

Durum: Önerildi (2026-12-26; uygulandı) · Tarih: 2026-12-26 · Karar sahibi: depo sahibi

## Bağlam

YKN bir formülün varsayımlardan çıktığını gösterebiliyor ([ADR-0045](ADR-0045-theories.md)), bir işlevin sınanan noktalarda doğru sonuç verdiğini de. İkisinin arasında bir boşluk var: kod formülü kayan noktalı sayılarla hesaplar ve her işlemde yuvarlar. Bugüne kadar bu hataya iki araç bakıyordu. `mca` çalışması rastgele yuvarlamayla kestirir ([ADR-0039](ADR-0039-stochastic-arithmetic.md)); noktalardaki testler de baktıkları noktaları görür. İkisi de "bu aralıktaki hiçbir girdide hata şundan büyük değildir" diyemez.

Bu karar, bir işlem listesi ve girdi aralıkları verildiğinde hatanın üst sınırını ispatlar. Listenin bir Python işlevinden nasıl okunacağı sonraki kararın konusudur.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "On üçüncü tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Magron, Constantinides ve Donaldson, "Certified Roundoff Error Bounds Using Semidefinite Programming", arXiv:1507.03331 | Çizelge II ve girdi modeli; okuma aracının aktarımından | Karşılaştırma: 19 programın yayımlanmış sınırları |
| FPBench, `408c85c` | `benchmarks/*.fpcore` dosyaları | Aynı programların tanımı ve aralıkları |
| Gladman, Innocente, Mather, Ozaki ve Zimmermann, "Accuracy of Mathematical Functions…", Ağustos 2026 | Çizelge 3; aktarım | C kitaplığı işlevlerinin bilinen en büyük hataları |
| NumPy 2.5.5, `numpy/_core/tests/data` | Dosyaların kendisi | NumPy'nin kendi testlerinin izin verdiği hata |
| Satire (arXiv:2503.05924), PRECiSA 4.0 (FM 2024), FPTaylor | Arama özeti | Benzer araçların varlığı |

## Karar

1. **Sınır, kalansız bir özdeşlikten gelir.** Adımların anlattığı işlev `f`, her adımın sonucuna `r[j]` hatası eklenmiş hali `F(x, r)` olsun. Ortalama değer teoremine göre `F(x, r) - f(x)`, `t` 0 ile 1 arasında bir sayıyken `dF/dr[j](x, t r) * r[j]` terimlerinin toplamıdır. Her terim aralıklarla çevrelenir: bir geçiş ileri (değerler), bir geçiş geri (türevler). Aralıklar yuvarlanmış değerleri de içerdiği için ikinci mertebeden bir kalan atılmaz.

2. **Aralık aritmetiği dışa yuvarlar ve yalnızca `+ - * /` ile kareköke güvenir.** Öteki işlevler (`exp`, `log`, `sin`, `atan` …) tam sayılarla ve hatası sayılarak hesaplanır (`ykn.rounding.functions`). Sınırı bulan makinenin C kitaplığı ispata girmez.

3. **Değerler ortak kaynaklarıyla birlikte izlenir** (afin aritmetik). `x - x` böylece sıfır çevresinde geniş bir aralık olmaz.

4. **Türev, kapıdan kapıya çarpılır.** Bir adımdan sonuca giden bütün yolların ortak ilk adımı onun kapısıdır. Sonucun o adıma göre türevi, kapıların ara türevlerinin çarpımıdır; her çarpanın büyüklüğü ayrı alınır. Yakınsayan bir yinelemede bir turun hatası sonraki turda küçülür ve sınır da bunu görür: Kepler denklemi için yirmi Newton adımının (186 işlem) sınırı 4,8 · 10⁻¹⁶ çıkıyor. Yalnızca aralık aritmetiği orada bütün basamakları kaybediyordu.

5. **Kutu, sınırın en kötü olduğu yerde bölünür.** Sonuç en çok hangi girdiyle değişiyorsa o kenar yarılanır. İş, saniyeyle değil kutu sayısıyla sınırlıdır; aynı soru her makinede aynı yanıtı alır. Daha çok iş sınırı yalnızca küçültür. Sınırın yanında `floor` da verilir: kutular sonsuza kadar bölünse bile bu yöntemin ineceği yere içeriden bakış.

6. **C kitaplığının doğruluğu adı olan bir varsayımdır** (`ACCURACY`). Hiçbir standart bunu güvence altına almaz ve raporun sayıları da kanıtlanmış en büyükler değil, bulunmuş en büyüklerdir. Linux (GNU, Musl), macOS ve Windows için bulunanların en büyüğü bir sonraki yarıma yuvarlanır. Test takımı bunu her makinede noktalarda yoklar; bir düzeltme de bu yoklamadan geldi: Python 3.11, Windows'ta `log2` için rapordaki 0,81 yerine 1,08 ulp şaşıyor.

    **Düzeltme (2026-12-27, V-180): bu sayılar her sürüm için doğru değildi.** Aynı rapor, GNU C kitaplığı 2.44'teki `sinh`'in tek bir girdide (`0x1.2b705c15abeb9p+5`) 10¹⁹ ulp'ten fazla şaştığını yazıyor. Böyle bir kitaplık varsa sınır verilmez. YKN bunu sürüm numarasından değil, o girdiyi hesaplayıp sonuca bakarak anlar (`wrong_here`). `asinh`, `acosh` ve `atanh` aynı gün eklendi; kabul edilen doğrulukları 2,5, 3,5 ve 3 ulp.

    **Düzeltme (2026-12-27, V-182).** Kesin değer hesabı, işlevin tanımlı olmadığı yerde bir şey döndürmez: `log1p(-3)` için seri bitmiyordu, `log(0)` ile `0`'ın eksi üssü sonsuz bir sayı veriyordu. Üçü de artık Python'daki gibi hata.

7. **Yanıt bulunamayan yer saklanmaz.** Bölen sıfır olabiliyorsa ya da bir kök negatif sayıdan alınabiliyorsa o kutu nedeni ile `open` listesinde kalır ve sınır sonsuzdur.

8. **Bir yol yalnızca kendi noktalarında sayılır.** Dallanan işlevde her yol, geçtiği karşılaştırmalarla birlikte ayrı bir programdır. Yalnızca girdilere bakan karşılaştırma, kayan noktalı sayılarla da aynı sonucu verir. Hesaplanmış bir değere bakan karşılaştırma için sınırın ne kadar yakınında yolun değişebileceği ayrıca bulunur.

9. Toplama sırası bilinmeyen işlemler (`numpy.dot`, `numpy.linalg.norm`, `sum`) her sıra için geçerli sınırı alır (Higham).

## Karşılaştırma

[`benchmarks/rounding_fpbench.py`](../benchmarks/rounding_fpbench.py), FPBench'in döngüsüz ve aralıkları belli 67 programını okur. Çizelge II'deki 19 programın hepsinde bulunan sınır, yayımlandığı üç basamağa kadar, FPTaylor'ın geliştirilmiş yuvarlama ile verdiği sınırdan büyük değil; 16'sında küçük. Hiçbir programda rastgele noktalarda görülen hata sınırı aşmadı (V-170). 14 programda sınır bulunamadı: on ikisinde kök negatif sayıdan alınabiliyor görünüyor, birinde bölen, birinde logaritmanın içi sıfıra değiyor.

Bu, aracın FPTaylor'dan iyi olduğunu göstermez: karşılaştırılan sayılar yayımlanmış tek bir çizelgenin ve çift duyarlığındır; bugünkü FPTaylor çalıştırılmadı. FPTaylor, Satire ve PRECiSA'nın denetlenebilir ispat çıktısı, tek duyarlık desteği ve çok büyük programları vardır; bunlar burada yok.

## Reddedilen seçenekler

- **FPTaylor'ı ya da Gappa'yı çağırmak.** Kurulması gereken programlardır; [ADR-0001](ADR-0001-name-and-license.md)'in bağımlılıksız paketi bozulurdu. Sınır denetimde yeniden hesaplanacağı için her kullanıcıda bulunmaları gerekirdi.
- **Birinci mertebe terimleriyle yetinmek.** Kalanı atan bir sınır ispat değildir.
- **`math` işlevlerini biraz genişletip kullanmak.** Daha hızlı olurdu, ama ispat o zaman sınırı bulan makinenin kitaplığına dayanırdı.

## Kapsam dışı ve açık kalanlar (`pending`)

- Tek duyarlık, genişletilmiş duyarlık ve bu ikisinin karışımı.
- `floor`, `round`, `%` gibi sıçrayan işlemler.
- `erf`, `erfc`, `gamma`, `lgamma` ve `cbrt`. Bu işlevler okunur ve formüller karşılaştırılırken altmış basamağa kadar hesaplanır (`ykn.rounding.special`, 2026-12-27), ama yuvarlama hatalarına sınır verilmez: kitaplıkların bunlarda ne kadar yanıldığına dair okunmuş bir ölçüm yok. Yanıt bunu söyler.
- İspatın Lean'de denetlenmesi. Bugün güven, bu kodun kendisine dayanır: rastgele programlarla sınandı, bağımsız incelenmedi.
- Yöntem hatası (seriyi kesmek, yinelemeyi durdurmak). Sınır, kodun hesapladığı formül ile formülün kesin değeri arasındadır; formülün doğru olup olmadığına bakmaz.

## Geri alma

`src/ykn/rounding` hiçbir kayda yazmaz; paketi ve onu kullananları silmek yeter.
