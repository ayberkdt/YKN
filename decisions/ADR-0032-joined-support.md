# ADR-0032: Hedefin her parçası gösterilince iddia desteklenir

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

[ADR-0015](ADR-0015-verification-coverage.md)'in "kayıtlar hiçbir zaman birleştirilmez" kuralını ve [ADR-0031](ADR-0031-test-skeletons.md)'in 7. maddesindeki `no_single_record` ile `one_record` adımlarını değiştirir. ADR-0015'in koruduğu ilke yerinde kalır: sınanmamış bir kombinasyon, başka kombinasyonların kayıtları birleştirilerek sınanmış sayılmaz.

## Bağlam

Bir iddia, hedef kapsamındaki her durum için kurulmuş bir önermedir. [ADR-0022](ADR-0022-refuting-failures.md) bunun bir yarısını uyguladı: hedefteki tek bir karşı örnek iddiayı çürütür. Öbür yarısı eksikti. Hedef parçalara bölünür ve her parça gösterilirse bütün de gösterilmiş olur; denetim ise hedefin tamamını tutan tek bir kayıt arıyordu.

| Kod | Durum (`release`) | b19c44a | Bu kararla |
|---|---|---|---|
| D01 | Hedef `n` için 1, 2, 3; durum başına bir test geçti | `unsupported` | `supported` |
| D02 | Aynı hedef; işaretinde üç değeri de yazan tek bir test geçti | `supported` | `supported` |
| D03 | Hedef `x` için [0, 9]; [0, 5] ve [5, 9] üzerinde iki sertifikalı sınır | `unsupported` | `supported` |
| D04 | Aynı hedef; [0, 3] ve [5, 9] üzerinde iki sınır | `unsupported` | `unsupported`; tanı `x in (3, 5)` boşluğunu yazar |

D01 ile D02 birlikte bakıldığında kural dürüst yazarı değil, fazla beyan edeni ödüllendiriyordu. Yakınsama çalışmasında durum daha da kötüydü: bir test tek çalışma bildirdiği için, üç dış merkezliği ayrı ayrı doğrulayan yazarın desteğe ulaşma yolu yoktu.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "Sekizinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Bloomfield ve Rushby, "Assessing Confidence with Assurance 2.0", arXiv:2205.04522 | Bölüm 1.3, 2.1, 2.3 ve 3.3, aktarım | Bir iddiayı alt iddialara bölen adım, bölünmenin eksiksiz olduğunu ve iddianın parçalara dağıldığını gösteren bir yan iddia ister. Birden çok alt iddianın birlikte doğru olma güveni, şüphelerin toplamıyla alttan sınırlanır |

Yan iddianın iki koşulu burada hesapla karşılanır. Bölünmenin eksiksizliği kapsam cebirinde kesin olarak denetlenir (`ykn.evidence.regions`). Parçalara dağılma, iddianın her durum için kurulmuş olmasından gelir.

## Karar

1. **Parçalar.** Hedef, kayıtların yazdığı bütün sınırlarda ve değerlerde hücrelere bölünür (ADR-0021'in `union_coverage` hesabı). Aynı kayıtların tuttuğu hücreler bir parçadır. Bir kayıt bir parçayı bütün boyutlarda birden tutar ya da tutmaz.

2. **Kural.** Hiçbir kayıt ya da kayıt kümesi hedefin bütünü için gereksinimi karşılamıyorsa parçalara bakılır. Her parçada, o parçayı tutan geçen kayıtlar gereksinimi karşılıyorsa iddianın gereksinimi karşılanmıştır. Gereksinim parça içinde değerlendirilir: `all_of` her parçada bütün türleri ister, `any_of` bir parçayı testle, ötekini ispatla göstermeye izin verir.

3. **Değişmeyenler.** Sayılmayan, bayat, geri çekilmiş ya da `release` altında tasdiksiz kayıt parça da göstermez. Hedefte kalan bir başarısızlık iddiaya karşı sayılır. Tuttuğu yer bilinmeyen kayıt parça göstermez. Tek kayıtla desteklenen bir iddianın hükmü parçalar yüzünden değişmez.

4. **Rapor.** Hedefin bir kısmını tutan geçen kaydın `applicability` değeri `partial` olur. Kanıt satırındaki `supports`, desteğin o kayda dayanıp dayanmadığını söyler. İddia satırındaki `joined`, hangi parçanın hangi kayıtlara dayandığını listeler. Eksik parça `SE4003` tanısında yazılır. Kayıtları hedefin bütününü aralarında tutan bir kanıt türü, iddia başka bir tür yüzünden desteklenmese de eksik sayılmaz: `required_evidence`, gerekçe ve plan yalnızca öteki türü ister (24 Aralık 2026'da düzeltildi).

5. **Ortak olasılık.** Parçalardaki çalışmalar bir aralığın ya da sınırın güvenilirlik düzeyini beyan ediyorsa `joined.confidence`, hepsinin birden doğru olma olasılığının alt sınırını verir: bir eksi şüphelerin toplamı. Sınır kayıtların bağımsızlığını varsaymaz. Çok sayıda parçada sıfıra iner; bu bir hüküm değil, okura bilgidir.

6. **Dayanılan varsayımlar.** Bir varsayım tek bir parçayı düşürüyorsa iddiayı da düşürür. `rests_on` ve `SE4018` bunu hesaplar: bir parçanın tek kaydı sınanan kodla LAPACK paylaşıyorsa, öteki parçaların ayrı oracle'ı onu kurtarmaz.

7. **Kapsam raporu ve plan.** Aralık içeren bir senaryo, kayıtlar aralarında boşluk bırakmıyorsa `covered` olur; bırakıyorsa kalan bölge `open_regions` alanında ve planda yazılır. `no_single_record` boşluğu ile `one_record` adımı kalkar.

8. **Rust çekirdeği.** Bellek deposunun destek hesabı aynı kuralı uygular. İki uygulama ortak vaka dosyasıyla karşılaştırılır (`native/tests/parity`).

## Reddedilen seçenekler

- **Kuralı bir ayara bağlamak:** aynı kayıtlar iki projede iki ayrı hüküm alırdı. Kural mantıksal olarak geçerli olduğu için ayar gerekmez.
- **Yalnızca listelenen değerlerde birleştirmek:** hesap aralıkta da kesindir. Sınırın iki komşu aralıkta ayrı ayrı kurulması sık görülen bir durumdur.
- **Boşlukları yakın kayıtlarla doldurmak:** sınanmış noktalar aralarını kapsamaz (SSS-PRV-006).
- **Ortak güven sıfıra inince desteği düşürmek:** tek testin içindeki otuz karşılaştırma aynı çoklu sınama sorununu bugün de taşıyor ve görünmüyordu. Eşik seçmek proje sahibinin kararıdır.

## Kapsam dışı ve açık kalanlar (`pending`)

- Hedefi 65.536'dan çok hücreye bölen iddia parçalara ayrılmaz; tek kayıt kuralı uygulanır.
- Önermesi durum başına kurulmayan bir iddia (örneğin yöntemler üzerinden alınmış bir ortalama) ortalaması alınan boyutu kapsamına yazmamalıdır. Denetim önermenin metnini okumaz.
- Birleşen istatistiksel kayıtlar için çoklu sınama düzeltmesi yapılmaz; yalnızca ortak sınır yazılır.

## Geri alma

`claim_status` çağrısına parçalar verilmezse eski kural döner. `partial` değeri ile `supports` ve `joined` alanları yalnızca eklenen bilgidir. Geri almak, parçalarla desteklenen iddiaları yeniden `unsupported` yapar.

## Doğrulama

[VERIFICATION](../VERIFICATION.md) V-129. Kural, tanımın durum durum yeniden yazılmış hâliyle karşılaştırıldı: 1500 rastgele gereksinim ve kayıt kümesi, 300 rastgele varsayım formülü ve üç kapsam türünde 500'er bölünme. Bir kaydın durumlarına bölünmesi hükmü değiştirmiyor (14 rastgele proje, uçtan uca).
