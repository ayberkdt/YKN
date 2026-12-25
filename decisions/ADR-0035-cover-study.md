# ADR-0035: Noktalardan aralığa, beyan edilen eğimle

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

Sınanmış noktalar bir aralığı kapsamaz (SSS-PRV-006). [ADR-0033](ADR-0033-tested-ranges.md) bağımsız testin aralık yazmasını kapattı; `falsify` ise yalnızca başarısızlık oranını sınırlar. Bir aralık üzerindeki iddiayı sayısal olarak göstermenin tek yolu, aralık aritmetiği yapan ayrı bir aracın çıktısını `enclosure` çalışmasıyla bildirmekti. Denetim o çıktının yalnızca özetini karşılaştırabilir.

Oysa bir hatanın girdiyle en çok ne kadar hızlı değişebileceği çoğu zaman türetilebilir. Böyle bir sınır varsa bir noktada bulunan marj, çevresindeki bir bölgeyi de gösterir.

## Kaynak

Malherbe ve Vayatis, "Global optimization of Lipschitz functions", arXiv:1703.02628 ([literatür notu](../research/04_literature_2026-12.md), "Sekizinci tur"):

- Bölüm 2.1: `k`-Lipschitz fonksiyonun tanımı.
- Bölüm 3.1: değerlendirilen noktalardan görülmemiş bir değerin sınırı, `f(x) ≤ min f(Xᵢ) + k·‖x − Xᵢ‖`.
- Bölüm 4.1: `k` bilinmiyorsa nokta çiftlerindeki en büyük değişim oranıyla kestirilmesi. Bu oran `k`yi yalnızca alttan sınırlar.

YKN aynı eşitsizliği alttan okur ve her boyuta ayrı bir eğim verir. Kutunun boşluksuz örtüldüğünü gösteren yordam YKN'nin tasarımıdır.

## Karar

1. **`cover` çalışması** (`ykn.evidence.cover`). Çalışma bir kutu, kutudaki noktaları, her noktanın marjını ve boyut başına bir eğim bildirir. Marj, özelliğin bozulmaya uzaklığıdır; negatifse özellik bozulmuştur. Eğimler `|m(x) − m(y)| ≤ Σ Lₖ·|xₖ − yₖ|` sınırını beyan eder. `p` noktasındaki `m(p)` marjı bu durumda `Σ Lₖ·|xₖ − pₖ| ≤ m(p)` olan her `x`'te özelliği gösterir. Bu komşuluklar kutuda boşluk bırakmıyorsa özellik bütün kutuda tutar.

2. **Denetim örtüyü yeniden hesaplar.** Sayılar tamsayıya çevrilir ve bütün karşılaştırmalar kesindir. Tek boyutta aralıklar taranır. Çok boyutta kutu, her parça tek bir komşuluğun içinde kalana kadar ikiye bölünür; merkezi hiçbir komşulukta olmayan parça boşluktur ve yeri `uncovered_at` alanında yazılır. Komşulukların hiç pay bırakmadan birleştiği örtüler sınırlar içinde karara bağlanamayabilir. Böyle bir çalışma doğrulanmış sayılmaz.

3. **Beyanlar.** Denetim eğimin doğru olduğunu bilemez. Çalışma eğimin nereden geldiğini (`slope_basis`) ve hesaplanan marjın kesin değerden en çok ne kadar saptığını (`evaluation_error`) yazar. Sapma her marjdan düşülür. İkisinden biri eksikse hüküm `conditional` olur (`SE4016`). `slope_basis` iddianın varsayımları arasında listelenir (23 Aralık 2026'da eklendi): `ykn verification assumptions --without` onsuz hangi iddiaların desteğini yitirdiğini söyler, `withdrawn-assumptions` onu geri çeker.

4. **Noktalar eğimi sınamak zorundadır.** Çok küçük beyan edilen bir eğimle tek nokta bütün kutuya yeter ve yanlışı gösterecek ikinci bir nokta kalmaz. Bu yüzden her boyutta yalnızca o boyutta ayrılan iki nokta istenir. İki marj eğimlerin ve sapmanın izin verdiğinden uzaksa çalışma `not_verified` olur. 300 noktaya kadar bütün çiftler, daha çok noktada her boyuttaki yakın komşular karşılaştırılır.

5. **Karşı örnek.** `−evaluation_error` değerinin altındaki marj karşı örnektir. Sıfır ile bu değer arasındaki marj ne karşı örnektir ne de bir şey gösterir. Kalan kaydın yeri `failed_at` alanına, kaydın kendi birimiyle yazılır ve ADR-0022'nin kuralı o noktaya uygulanır.

6. **Kayıt.** Çalışma yalnızca `certified_bound` oracle'lı `certified_numeric_bound` kaydını destekler. Kaydın kapsamı kutunun içinde kalmalıdır; kutu, kapsamın yazıldığı birimdedir. Kapsam değerleri tamsayı olduğu için birim buna göre seçilir.

7. **`cover(margin, statement=, box=, slopes=, slope_basis=, evaluation_error=, max_points=1000)`** (`ykn.evidence.pytest_plugin`). Yardımcı noktaları kendisi seçer: önce merkez ve her boyutun iki ucu, sonra yarılanan parçaların merkezleri. Karşı örnekte `AssertionError` verir. Noktalar yetmediyse test geçer ama kayıt sayılmaz, çünkü eksik ispat özelliğin bozulduğunu göstermez.

8. **Güvence profili.** Çalışma `formal_assurance` boyutuna `claimed` olarak girer. Örtü denetlendi, eğim denetlenmedi; boyutun `met` olması bağımsız inceleme ister.

9. **İskelet.** `verification compile`, aralık isteyen `certified_numeric_bound` gereksinimi için bu çalışmanın iskeletini yazar ve öteki yolun `enclosure` olduğunu söyler. Adı Python adı olmayan boyut artık kayıtta kendi adıyla kalır; bu `falsify` iskeleti için de geçerlidir.

## Reddedilen seçenekler

- **Eğimi noktalardan kestirmek:** noktalar arasındaki değişim gerçek eğimi yalnızca alttan sınırlar. Kestirilen eğimle kurulan örtü bir ispat gibi görünürdü ama noktaların arasını yine göstermezdi. Kullanılan pay `largest_slope_use` alanında rapor edilir.
- **Bağımsız teste aralık yazma izni vermek:** test koştuğu değerleri gösterir. Aralığı gösteren şey eğim beyanıdır ve bunun türü `certified_numeric_bound`dır.
- **Örtüyü sık bir ızgarada denetlemek:** ızgaranın da araları vardır.

## Kapsam dışı ve açık kalanlar (`pending`)

- Eğimi gösteren iddiayı çalışmanın içinde adıyla vermek. Bağ bugün bir şüpheyle kurulur ([ADR-0030](ADR-0030-assurance-case.md)): "marj yazılandan hızlı değişebilir" şüphesi, eğimi gösteren kaydın adıyla `answered` yazılır. O kayıt sayılmaz olunca şüphe yeniden açılır ve aralık iddiası `supported` kalmaz. `tests/integration/test_cover_records.py` bunu dener.
- Gereken nokta sayısı boyutla hızla büyür. Çalışma en çok 4096 nokta ve 8 boyut taşır.
- Kutu dikdörtgendir; boyutlar arası kısıt yazılamaz.

## Geri alma

Ekleme niteliğindedir. Silinirse var olan kayıtlar tanınmayan bir çalışma taşır ve `SE4014` alır.

## Doğrulama

[VERIFICATION](../VERIFICATION.md) V-133.
