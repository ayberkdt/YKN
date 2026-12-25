# ADR-0018: Mertebe doğrulaması, çözüm doğrulaması ve V&V basamağı

Durum: Kabul edildi (2026-12-25; 2026-12-18'de önerildi ve uygulandı) · Tarih: 2026-12-18 · Karar sahibi: depo sahibi

## Bağlam

`convergence_study` bir kanıt türü olarak vardır ([SSS-TST-001](../standards/03_testing_vv.md)), ama YKN böyle bir kaydın gerçekten bir yakınsama gösterip göstermediğine bakmaz. Kayıt, testin geçip geçmediğini taşır. "Hata beklenen mertebeyle azalır" iddiasını taşıyan bir test, hatanın birinci mertebeden azaldığını görüp yanlış bir eşikle geçebilir. Kayıt yine `convergence` biçimiyle sayılır.

Literatürde kod doğrulamasının en sıkı ölçütü gözlenen mertebe testidir: kesin çözümü bilinen bir problemde (MES, *method of exact solutions*) ya da kaynak terimiyle kesin çözümü önceden seçilmiş bir problemde (MMS, *method of manufactured solutions*), hata sistemli inceltmeyle kuramsal mertebede azalmalıdır. Çözüm doğrulaması ise belirli bir hesabın ayrıklaştırma hatasını, kesin çözüm olmadan, üç ızgaradan Richardson kestirimi ve ızgara yakınsama göstergesiyle (GCI) sınırlar. Belirsizlik nicelemesi yöntemleri için üretilmiş evren yöntemi (MMU) gerçeği bilinen yapay bir evrende yöntemin tahmin ettiği belirsizliği gerçekle karşılaştırır. Kaynaklar ve okunma dereceleri [literatür notunda](../research/04_literature_2026-12.md), "Üçüncü tur" bölümündedir.

Depo sahibi 18 Aralık 2026'da MES, MMS, MMU ve "MMA" yöntemlerinin eklenmesini ve V&V seviyesinin artırılmasının teşvik edilmesini istedi; kapsam olarak hepsini seçti, mertebe eşiğini araştırma sonucuna bıraktı.

## Karar

1. **Ham veri koşu dosyasına yazılır, YKN yeniden hesaplar.** Test ham veriyi `observe_order(...)` (MES, MMS), `observe_grids(...)` (üç ızgara) ya da `observe_coverage(...)` (MMU) ile bildirir (`ykn.evidence.pytest_plugin`). Eklenti veriyi koşu dosyasına yazılacağı biçimde hemen denetler (testin işaretlediği tür ve oracle çalışmaya uymuyorsa da test o anda düşer) ve `study` bloğu olarak yazar; kayan noktalı sayılar (NumPy sayıları dahil) en kısa ondalık metinleriyle saklanır, çünkü kanonik JSON kayan nokta tutmaz (ADR-0004). Dosya kayda özetiyle bağlıdır. Denetim, kaydı saymadan önce hükmü bu veriden kendisi hesaplar (`ykn.evidence.order`, saf ve yalnızca standart kütüphane). Testin kendi geçme kararına güvenilmez.

2. **Oracle türleri.** `oracle.kind` listesine üç değer eklenir: `exact_solution` (MES), `manufactured_solution` (MMS), `manufactured_universe` (MMU). Kanıt kaydının şeması başka değişmez.

3. **Hesaplar.**
   - **Gözlenen mertebe, kesin çözümle (MES, MMS).** Ardışık iki düzey için `p = ln(e_kaba / e_ince) / ln(h_kaba / h_ince)`. En az üç düzey gerekir: tek bir mertebe, yaklaşmayı göstermez. Ardışık iki düzeyin oranı en az 1,1'dir. Hata her inceltmede azalmalıdır.
   - **Üç ızgara, kesin çözüm yok (çözüm doğrulaması).** Sabit inceltme oranı `r` ile `p = ln((f3 − f2) / (f2 − f1)) / ln r`; Richardson kestirimi `f1 + (f1 − f2) / (r^p − 1)`; ince ızgaranın GCI'sı `Fs · |(f1 − f2) / f1| / (r^p − 1)`, `Fs = 1,25`; asimptotik bölge oranı `GCI23 / (r^p · GCI12)` raporlanır ama hükme girmez: `p` aynı üç ızgaradan hesaplandığında bu oran özdeş olarak `|f1 / f2|`'ye eşittir ve asimptotik bölge hakkında bir şey söylemez (bağımsız incelemede bulundu, birim testi var). Farklar işaret değiştiriyorsa (salınımlı yakınsama) ya da büyüyorsa (`p ≤ 0`, ıraksama) hüküm verilmez. Sabit olmayan oran desteklenmez, çünkü bu oturumda kaynağından okunmuş bir formül yoktur. `r < 1,1` reddedilir.
   - **Üretilmiş evren (MMU).** Her deney için tahmin aralığı ve gerçek değer verilir. Aralığın gerçeği kapsama oranı için Clopper–Pearson kesin güven aralığı hesaplanır. Aralık beyan edilen nominal kapsamayı içermeli ve beyan edilen genişlikten dar olmalıdır. Kaç deneyin yeteceğini beyan edilen `confidence` ve `max_width` belirler; ikisi de hükümle birlikte raporlanır, bu yüzden gevşek bir beyan incelemede görünür.

4. **Eşik beyan edilir, YKN varsaymaz.** Gözlenen ile kuramsal mertebe arasındaki izinli farkı veren sayısal bir eşiğe okunan kaynakların hiçbirinde rastlanmadı (literatür notu). Bu yüzden `tolerance` zorunlu bir alandır, kayıtla birlikte saklanır ve raporda gösterilir. Kural en ince iki çiftin mertebesine uygulanır: ikisi de `|p − p_kuramsal| ≤ tolerance` olmalıdır, çünkü tek bir mertebe rastlantıyla tutabilir. `tolerance < p_kuramsal` zorunludur; yoksa yakınsamayan bir çözüm (`p ≤ 0`) de geçerdi. Çözüm doğrulaması için ek olarak `error_bound` (göreli, GCI'nın üst sınırı) beyan edilir. MMU için `nominal`, `confidence` ve `max_width` beyan edilir.

5. **Denetim kodları.**
   - `SE4014`: Verisi geçme hükmünü desteklemeyen kayıt. Örnek: `pass` diyen ama gözlenen mertebesi eşiğin dışında olan bir `convergence_study`. Kayıt sayılmaz. İki politikada da hata.
   - `SE4015`: Hesap gerektiren bir kayıtta (`convergence_study`, ya da oracle'ı `manufactured_universe` olan kayıt) veri bloğu yok. `development`'ta uyarı; `release`'te hata ve kayıt sayılmaz. Oracle'ı `exact_solution` ya da `manufactured_solution` olan tek noktalı bir test veri bloğu istemez; o bir noktadaki sınamadır, mertebe çalışması değildir.
   - Çalışma türü kaydın türüne ve oracle'ına uymalıdır: `order` için `convergence_study` ve `exact_solution` ya da `manufactured_solution`; `grid` için `convergence_study`; `coverage` için `independent_numerical_test` ya da `benchmark` ve `manufactured_universe`; üretilmiş veri `experimental_validation` kaydını desteklemez. Uymayan bir `pass` `SE4014` alır. Kural tek yerdedir (`ykn.evidence.order.fits`); eklenti ve denetim onu birlikte kullanır.
   - Geri çekilmiş (`revoked`) ya da yerine başkası konmuş (`superseded`) kayıt bu kodları üretmez; hatalı bir kayıt böylece geri çekilerek temizlenebilir.

6. **V&V basamağı ve teşvik.** Her iddia için sayılan kayıtlardan sıralı bir basamak türetilir:

   | Basamak | Ad | Koşul (sayılan, eskimemiş, tartışmalı olmayan `pass` kaydı; aynı denetimden böyle bir `fail` kaydı basamağı düşürür. Kapsamın bir kısmını örten kayıt da sayılır; kalan boşluğu kapsama raporu gösterir) |
   |---|---|---|
   | 0 | `none` | Hiçbiri |
   | 1 | `tested` | `code_test`, `independent_numerical_test` ya da `benchmark` |
   | 2 | `code_verified` | MES ya da MMS ile doğrulanmış gözlenen mertebe |
   | 3 | `solution_verified` | GCI'sı beyan edilen sınırın altında üç ızgara çalışması |
   | 4 | `validated` | Oracle'ı üretilmiş olmayan (`exact_solution`, `manufactured_solution`, `manufactured_universe` dışı) `experimental_validation` |

   Basamak, kesintisiz sağlanan en yüksek seviyedir. Doğrulanmamış bir kodla geçerleme yapan iddia 1'de kalır ve rapor eksik basamağı söyler. Bu, Oberkampf ve Roy'un doğrulamanın geçerlemeden önce gelmesi gerektiği yaklaşımına dayanır; o kitabı bu oturumda okumadım, kaynak `pending`. MMU ayrı bir işarettir (`uq_checked`), çünkü belirsizlik nicelemesi yöntemleri için anlamlıdır, her iddia için değil. `ykn verification coverage` basamağı gösterir. Bir iddianın kapsam boşluğu kalmadığında `ykn verification plan` son adım olarak `raise_level` verir: bir üst basamak ve ona ne ulaştırır. Boşluğu olan iddia önce boşluk adımlarını alır; böylece teşvik gürültüye dönüşmez. Basamak bir doğruluk ölçüsü değildir; neyin yapıldığını söyler.

7. **MMA bekliyor.** Depo sahibi MMA'yı "Method of Manufactured Averages, kaotik ve türbülanslı sistemler için" diye tanımladı. Bu adla bir yayın 18 Aralık 2026'daki aramalarda bulunamadı. Kaynağı okunana kadar uygulanmaz (SSS-AGT-001). Kaynak gelince aynı `study` bloğuna yeni bir tür olarak eklenir.

## Gerekçe

Veriyi koşu dosyasına koymak, kanıt kaydının şemasını değiştirmeden ham ölçümü özetle bağlar. Elle `pass` yazılmış bir kayıt, verisi tutarsızsa `SE4014` alır; verisi hiç yoksa `release` onu saymaz. Eşiğin beyan edilmesi, kaynağı olmayan bir sayıyı her projeye dayatmaktan iyidir; beyan edilen eşik raporda göründüğü için gevşek bir eşik incelemede yakalanabilir. Basamak tek bir yüzde yerine sıralı ve açıklanabilir bir ilerleme verir. Bir sonraki adımın ne olduğunu söylediği için seviye artırmayı teşvik eder.

## Sonuçlar

- Yeni bağımlılık yoktur. `ykn.evidence.order` kanıt katmanındadır ve kod çalıştırmaz.
- Eski `convergence_study` kayıtları `development`'ta uyarı alır, `release`'te sayılmaz. Depoda ve demo projede böyle bir kayıt yoktur. Uncertis kopyası denetlenmedi.
- `independent_numerical_test` kaydı MES oracle'ıyla tek noktada geçebilir. Bu kayıt basamak 1'dir, basamak 2 için mertebe çalışması gerekir.
- Salınımlı yakınsama ve MMA kapsam dışıdır. Sabit olmayan inceltme oranı [ADR-0034](ADR-0034-varying-refinement.md) ile eklendi.
- Eşiğin beyan edilmesini ve basamak tanımını depo sahibi 25 Aralık 2026'da kabul etti. MMA (madde 7) kaynağını beklemeyi sürdürür.

## Reddedilen seçenekler

Bu bölüm ile altındaki ikisi kabulden önce, 25 Aralık 2026'da eklendi; karar maddeleri değişmedi.

- **Hiçbir şey yapmamak:** bağlamdaki açık kalırdı. Birinci mertebeyle azalan bir hata, yanlış eşikli bir testle yakınsama kanıtı sayılırdı.
- **Testin kendi geçme kararına güvenmek:** kayıt yalnızca testin geçtiğini söyler; mertebeyi söylemez.
- **Varsayılan bir mertebe eşiği koymak:** okunan kaynaklarda böyle bir sayı yoktur. Eşik beyan edilir ve raporda görünür (madde 4).
- **Ham veriyi kanıt kaydına yazmak:** kaydın şemasını değiştirirdi. Koşu dosyası kayda özetiyle zaten bağlıdır.
- **Asimptotik bölge oranını hükme katmak:** üç ızgarada bu oran özdeş olarak `|f1 / f2|`'dir ve bölge hakkında bir şey söylemez (madde 3).
- **Tek bir güvenilirlik yüzdesi vermek:** neyin eksik olduğunu gizlerdi. Sıralı basamak bir sonraki adımı söyler.

## Kabul testi

- `tests/unit/test_order.py`: kaynağın üç ızgaralı örneği, kesin kuvvet yasaları, birinci mertebeden hatanın ikinci mertebe iddiasını doğrulamaması, tek bir uyuşan mertebenin yetmemesi, Clopper–Pearson'ın kapalı biçimleri.
- `tests/unit/test_vv_level.py`: basamağın eksik bir basamağın üstüne çıkmaması; bayat, itirazlı ve sayılmayan kaydın basamak vermemesi; kalan kaydın basamağı düşürmesi.
- `tests/integration/test_verification_studies.py`: `test_a_pass_whose_numbers_show_another_order_is_not_counted` (`SE4014`), `test_a_convergence_study_without_numbers_counts_only_under_development` (`SE4015`), `test_a_verified_order_study_raises_the_claim_to_code_verified`.

## Geri alma

- `SE4014` ve `SE4015` satırları ile `vv_level` silinirse denetim, kaydın yalnızca testin sonucunu taşıdığı eski hâline döner ve bağlamdaki açık yeniden açılır.
- Hüküm her denetimde koşu dosyasındaki ham sayılardan hesaplandığı için kayıtlar değişmez.
- `oracle.kind` listesindeki üç değer şemada kalmalıdır; silinirse onları taşıyan kayıtlar şema denetiminden geçmez.
- Bu karar tek başına geri alınamaz: ADR-0019–0021, 0023–0027, 0034, 0035 ve 0038–0040 aynı `study` bloğunu kullanır.
