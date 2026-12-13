# ADR-0016: Mutasyonla test yeterliliği

Durum: Kabul edildi (2026-12-14; 2026-12-13'te önerildi ve uygulandı) · Tarih: 2026-12-13 · Karar sahibi: depo sahibi

## Bağlam

Bir `code_test` kaydı, testin geçtiğini söyler. Kodun yanlış olduğu durumda testin başarısız olacağını söylemez. Bir katsayıyı %0,1 kaydıran ya da bir işareti çeviren hatayı yakalamayan bir test, kapsam raporunda yine `tested_points` olarak görünür.

13 Aralık 2026 tarihli dış değerlendirme bu açığı F2 başlığı altında, "test yeterliliği ve bilimsel mutasyon testi" olarak işaret etti.

## Karar

1. **Modüller ve komut.** İş iki katmana bölünür. `ykn.evidence.mutation` mutantları yalnızca kaynağı ayrıştırarak (`ast`) üretir ve kod çalıştırmaz; kanıt katmanının kod çalıştırma ve ağ yasağı (`tests/architecture/test_layers.py`) korunur. `ykn.adapters.mutation` projeyi kopyalar ve testleri `subprocess` ile koşar; kanıt katmanını içe aktarmaz, mutantları CLI'dan düz veri olarak alır. Yeni bağımlılık yoktur. Komut biçimi:

   ```
   ykn verification adequacy --method ID -- KOMUT...
   ```

   Komut, katalogdaki yöntemin kendi fonksiyonunda tek bir düğümü değiştirir (bir mutant üretir) ve kullanıcının verdiği test komutunu koşar.

2. **Operatörler.**

   | Operatör | Değişiklik |
   |---|---|
   | `arithmetic` | `+` ile `-`, `*` ile `/` yer değiştirir; `**` yerine `*` gelir |
   | `comparison` | `<` ile `<=`, `>` ile `>=`, `==` ile `!=` yer değiştirir |
   | `constant` | Tamsayı `n` yerine `n+1` gelir; kayan noktalı `c` yerine `c·(1+10⁻³)` gelir. Bu, katsayının biraz yanlış olduğu durumu taklit eder |
   | `sign` | Tekli eksi kaldırılır |

   Dosyada yalnızca fonksiyonun satırları değişir; dosyanın geri kalanı yazıldığı gibi kalır.

3. **Güvenceler.**
   - **Kopyada çalışma.** Komut projenin geçici bir kopyasında koşar; projenin kendi dosyalarına hiç yazılmaz. Kopyanın kök dizinleri `PYTHONPATH`'in başına konur. Böylece orijinalin düzenlenebilir (editable) kurulumu kopyanın önüne geçemez.
   - **Taban koşu.** Önce testler değiştirilmemiş kopyada koşar. Geçmezlerse sonuç `baseline_failed` olur.
   - **Kanarya.** Sonra hemen hata fırlatan fonksiyonla bir koşu yapılır. Testler buna rağmen geçerse ya testler yöntemi hiç çağırmıyordur ya da koşan kod kopyadaki kod değildir. Bu durumda sonuç `not_exercised` olur ve hiçbir mutant koşulmaz. Kanarya koşusu zaman aşımına uğrarsa testlerin fonksiyona ulaşıp ulaşmadığı bilinmez; sonuç `canary_inconclusive` olur ve hiçbir mutant koşulmaz (14 Aralık 2026 eki, dış inceleme: önceden bu durumda sonuç `complete` çıkıyordu).
   - **Çıkış kodu.** Bu iki durumda çıkış kodu 3'tür (`INCOMPLETE`).

4. **Sonuç biçimi.** Her mutant için sonuç `killed`, `survived` ya da `timeout` olur. Sayılar ve hayatta kalan mutantların listesi verilir; tek bir mutasyon skoru ya da yüzde verilmez.

   Hayatta kalan bir mutant iki şeyden biri olabilir: testteki bir boşluk ya da eşdeğer bir mutant (yani aynı değerleri hesaplayan bir değişiklik). Eşdeğerlik karara bağlanmaz; bu yüzden hayatta kalan mutant bir hüküm değil, incelenecek bir sorudur.

5. **Komut kaynağı.** Test komutunu kullanıcı komut satırında verir. YKN üstveriden ya da depo içeriğinden komut almaz ve çalıştırmaz (SSS-AGT-005).

## Sınırlar

- Yalnızca katalogdaki bir Python fonksiyonu mutasyona uğratılır. Rust çekirdeği ve fonksiyonun çağırdığı öteki kodlar kapsam dışıdır.
- Her mutant testlerin tam bir koşusunu gerektirir. Bu yüzden en çok 200 mutant koşulur; varsayılan sınır 50'dir. Sınır aşılırsa sonuç `partial` olur.
- Sonuç kanıt kaydı olarak yazılmaz. Bir `adequacy` kanıt türü ve bunun iddia gereksinimleriyle ilişkisi ayrı bir karar gerektirir.
- Kanarya yalnızca fonksiyonun hiç çağrılmadığı durumu yakalar. Fonksiyonun yalnızca bir dalının çağrıldığı durumu yakalamaz.

## Kabul testi

`tests/integration/test_mutation_adequacy.py`:

- güçlü bir test dört mutantı da öldürür ve proje dosyası değişmez;
- zayıf bir test (`scale(1) > 0`) dört mutantı da hayatta bırakır;
- yöntemi çağırmayan test `not_exercised` verir;
- başarısız taban koşu `baseline_failed` verir;
- zaman aşımına uğrayan kanarya `canary_inconclusive` verir;
- mutant dosyanın geri kalanını ve dekoratörü korur.

## Ek: duyarlılık eşiği (14 Aralık 2026, önerildi, sahibin kabulünü bekliyor)

`--sensitivity` verildiğinde, hayatta kalan her kayan noktalı sabit mutantı (%0,1) aynı sabit %1 ve %10 değiştirilerek sırayla yeniden koşulur. İlk öldürülen adımda durulur. Satıra `sensitivity: {step, tried, noticed_at}` eklenir. Sayımlar mutantların kendi sonucudur; ek koşular `sensitivity_runs` altında sayılır. Hayatta kalan her sabit için en çok iki ek koşu yapılır; bayrak verilmezse hiçbir şey eklenmez.

Gerekçe: Hayatta kalan bir katsayı mutantı iki şey olabilir: bir test açığı ya da kütüphanenin vaat ettiği doğruluğun altında kalan bir değişiklik. Testlerin hangi büyüklükteki hatayı yakaladığını bilmek, bu ikisini ayırmaya yardım eder. Eşdeğerlik kararı yine verilmez. Demo projesinde trapez kuralının uç ağırlığı (0,5) için testler %10'luk hatayı yakalar, %1'lik hatayı yakalamaz (`examples/demo/README.md`).

Kabul testi: `tests/integration/test_mutation_adequacy.py::test_sensitivity_says_how_large_a_coefficient_error_the_tests_notice`.
