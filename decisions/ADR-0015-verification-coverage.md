# ADR-0015: Bilimsel doğrulama kapsamı (ilk katman)

Durum: Kabul edildi (2026-12-14; 2026-12-13'te önerildi ve uygulandı) · Tarih: 2026-12-13 · Karar sahibi: depo sahibi

## Bağlam

13 Aralık 2026'daki ikinci dış değerlendirme, code coverage'ın yanında bir **bilimsel doğrulama kapsamı** istedi (F1). Bunun anlamı: bir iddianın hedef alanının hangi bölgelerinde hangi tür kanıt olduğu.

YKN'de bunun yapı taşları vardı:

- **Kapsam cebiri** (`ykn.evidence.scope`): kanıt kaydı başına bir kapsam tutar. Bu yüzden iki test birleştirilip sınanmamış bir bileşim sınanmış sayılmaz. 3 boyut/1σ ve 6 boyut/3σ testleri 6 boyut/1σ'yı kapsamaz. Sınanmış noktalar bir aralığı kapsamaz. İkisi de 13 Aralık'ta `contains` çağrısıyla doğrulandı.
- **İddia dosyası** hedef kapsamı (`scope`) taşır.
- **`evidence audit`** her iddia için hangi kayıtların sayıldığına karar verir.

Eksik olan, hedef kapsamı senaryolara bölüp her senaryoyu hangi kaydın, hangi kanıt biçimiyle kapsadığını söyleyen rapordu.

## Karar

1. **Yeni modül.** `ykn.evidence.coverage` yalnızca standart kütüphaneyi kullanır ve kanıt katmanında yer alır.
   - Girdisi `evidence audit` raporundaki iddia satırlarıdır. Bu satırlar artık her kaydın `scope` alanını da taşır.
   - Hedef kapsam senaryolara bölünür:
     - `set` ve `points` boyutlarında listelenen her değer bir senaryo değeridir;
     - `interval`, `any`, `version_range` ve `quantity` boyutları bütün kalır;
     - bir iddia en çok 4096 senaryoya bölünür.
2. **Senaryo durumu.** Her senaryo dört durumdan birini alır:
   - `covered`: tek bir sayılan geçen kayıt onu kapsar ve kapsayan hiçbir kayıt başarısız olmamıştır;
   - `failed`: sayılan bir kayıt onu kapsar ve başarısız olmuştur;
   - `unknown`: kapsadığı bilinen kayıt yoktur, ama kapsıyor olabilecek bir kayıt vardır (örneğin kaydın belirtmediği bir boyut);
   - `uncovered`: hiçbiri.

   Kayıtlar hiçbir zaman birleştirilmez ([ADR-0032](ADR-0032-joined-support.md), önerildi: bir aralığı aralarında boşluk bırakmadan tutan kayıtlar onu birlikte kapsar; sınanmamış kombinasyon yine kapsanmaz). Bayat kayıtlar ve denetimin saymadığı kayıtlar hiçbir senaryoyu kapsamaz.
3. **Kanıt biçimi.** Kapsayan her kaydın türü bir biçime eşlenir:

   | Biçim | Kanıt türleri |
   |---|---|
   | `proof` | `formal_proof`, `analytic_derivation` |
   | `certified_region` | `certified_numeric_bound` |
   | `physical_validation` | `experimental_validation` |
   | `convergence` | `convergence_study` |
   | `tested_points` | `code_test`, `independent_numerical_test`, `benchmark` |

   İnceleme türleri bir girdi bölgesi hakkında değildir. Bunlar `region_free` altında listelenir ve hiçbir senaryoyu kapsamaz.
4. **Komutlar.**
   - `ykn verification coverage` her iddiayı ve kapsanmayan senaryoları listeler; `--all` kapsananları da gösterir.
   - `ykn verification gaps` kanıt boşluklarını tek tek listeler:
     - `missing_scenario`;
     - `unknown_applicability`;
     - `contradicting_evidence`;
     - `no_target_scope`;
     - `no_regional_evidence`.
   - `ykn verification matrix` iddia başına bir satır yazar: senaryo sayıları ve kapsayan biçimler.
   - Hepsi `--json` ile yapılandırılmış yanıt verir.
5. **Tek yüzde yok.** Tek bir kapsam yüzdesi ya da güvenilirlik puanı üretilmez. `covered` "doğrulandı" demek değildir. Bir noktadaki geçen test komşu noktalar hakkında bir şey söylemez.
6. **Boşluk türleri ayrıdır.** `verification gaps` yalnızca kanıt boşluğu verir. Depo ve kaynakça boşluklarını `ykn scan` verir. Literatür boşluğu YKN'nin söyleyebileceği bir şey değildir.

## Ek: aynı turda eklenenler

- **Senaryo başına gereksinim.** Her senaryoda iddianın kendi kanıt gereksinimi, o senaryoyu kapsayan kayıtlarla karşılanıyor mu (`requirement_met`), karşılanmıyorsa eksik olan en küçük tür kümeleri (`missing`).
- **`ykn verification explain --claim ID [--at AD=DEĞER]`.** Her kaydın senaryoyu neden kapsadığını ya da kapsamadığını boyut boyut verir; denetimin saymadığı kaydın nedenini de yazar.
- **`ykn verification plan` (F5).** Boşlukları kapatacak adımlar, ucuzdan pahalıya:
  1. başarısız kaydı incele;
  2. eskimiş kaydı yeniden koş (`refresh_stale`): eksik türden bir kayıt var ve senaryoya uyardı, ama kodun başka bir sürümüne karşı alınmış ya da testi değişmiş. Bu adım F7 ölçümünden sonra eklendi; Uncertis'te boşlukların 11'inden 10'u bu türdendi ve `plan` hepsine "yeni kanıt" diyordu;
  3. geçmiş ama sayılmayan kaydı onar (`mend_record`) ve atlanan testi koş (`run_skipped`); [ADR-0036](ADR-0036-mend-first.md) ile eklendi;
  4. boyutu yazılmamış kaydı yeniden kaydet;
  5. yeni kanıt üret: senaryolar listelenen değerlerle en az kapsama birleştirilir, asla aralığa genişletilmez;
  6. bölge bağımsız inceleme.

  Türler iddianın gereksiniminden gelir. Adım, kanıtın geçeceğini söylemez.
- **`ykn verification graph [--dot]` (F3).** Yöntem, iddia, senaryo ve kayıt düğümleri. Kenar türleri: `asserts`, `targets`, `covers`, `contradicts`, `may_cover`, `supports_method`. Her kenar tek bir kayda aittir.
- **Beyan edilen ve gözlenen kapsam.** pytest eklentisinin `observe(ad, değer)` işlevi testin gerçekten koştuğu değeri bildirir. Kayıt kapsamı gözlenen beyan değerlerine daraltılır, hiç gözlenmeyen boyut düşer, kapsam genişletilmez. Fark ham dosyada `scope_check` alanında durur.
- **Birlikte gözlenen senaryolar (14 Aralık 2026, dış inceleme).** `observe` boyutları tek tek kaydettiği için (3, 1) ve (6, 3) senaryolarını koşan bir döngü dört senaryoyu kapsıyor ve iddiayı `supported` yapıyordu; aynı senaryoları koşan parametrik test ise iki senaryo kapsıyor ve `unsupported` kalıyordu. Artık birden çok değer alan iki boyutun eşleşmesi bilinmiyorsa bu boyutlar kayıttan düşer (`unpaired`). `observe_scenario(**değerler)` birlikte koşan değerleri bildirir; kombinasyonlar tam çarpım değilse her biri ayrı kayıt olur.
- **Mutasyonla test yeterliliği (F2).** Ayrı karar: [ADR-0016](ADR-0016-mutation-adequacy.md).
- **Yanıt öncesi kapı (14 Aralık 2026): `ykn verification assertable --claim ID [--at AD=DEĞER]`.** Bir ajan ya da kişi iddiayı kesin dille söylemeden önce sorar. Kararlar:
  - `established`: söz konusu her senaryo kapsanmış ve denetim `supported` diyor;
  - `established_here`: `--at` noktasındaki senaryolar kapsanmış ama iddia bütünüyle desteklenmiyor; yalnızca daraltılmış cümle söylenebilir;
  - `contradicted`: senaryolardan birinde sayılan bir kayıt başarısız;
  - `outside_target`: nokta hedef kapsamın dışında. Bu bir boşluk değil, dış değerdir (extrapolation); iddia orada bir şey söylemez;
  - `not_established`: geri kalan her durum (kapsanmamış, bilinmiyor, bayat, gereksinim eksik, hedefin anmadığı boyut).

  Denetim herhangi bir hata bildirirse (örneğin okunamayan bir kanıt olayı) karar ne olursa olsun izin verilmez ve çıkış kodu 1'dir. Okunamayan kayıt sayılmaz ama tam o noktadaki başarısız kayıt o olabilir. Bu kural 14 Aralık'taki bağımsız incelemeden sonra eklendi: bozuk bir başarısız olay sessizce düşüyor ve kapı `established_here` ile 0 veriyordu. İkinci incelemeden sonra her yanıtın kendi kararı da `not_established` olur ve `may_assert` alanı `false` yazılır; yalnızca üst düzey alanı okuyan tüketici değil, yanıt başına okuyan da yanılmaz. Karşılaştırılamayan bir değer (NaN, sonsuz, sayı listesinde mantıksal değer) hata vermek yerine `not_established` alır.

  Çıkış kodu ilk ikisinde 0, ötekilerde 1'dir; bu yüzden betik ve ajan döngülerinde kapı olarak kullanılır. `say` alanı kararın izin verdiğinden fazlasını söylemeyen bir cümledir. Kapı yeni bir kanıt ölçütü getirmez: `coverage` ve `evidence audit` kararlarını yanıt diline çevirir. Hedef dışı durumu, doğrulama alanı (validation domain) dışındaki tahminin ayrı ele alınması önerisinden alındı ([literatür notu](../research/04_literature_2026-12.md)).

## Uygulanmayanlar

- **Gerçek bir projede ölçüm (F7).** Ölçüm protokolü ve kabul eşikleri sonuçlar görülmeden yazılmalı; ölçümü üreten ile değerlendiren ayrı olmalı (SSS-AGT-004).
- **Bilgi kazancıyla plan sıralaması.** `plan`, maliyeti ve bilgi kazancını tahmin etmez; adımları türüne göre sıralar. `design plan` ile birleştirmek için kullanıcının olasılıkları gerekir.

## Kabul testi

`tests/integration/test_verification_coverage.py`:

- iki test aradaki senaryoyu kapsamaz;
- sertifikalı sınır kendi aralığını kapsar;
- noktalar aralığı kapsamaz;
- başarısız, bayat ve boyutu eksik kayıtlar doğru durumu verir;
- metin çıktısı yalnızca kapsanmayanları gösterir;
- `explain` kaydı dışarıda bırakan boyutu söyler;
- `plan` önce başarısızlığı, sonra eskimiş kaydı, sonra boyut eksiğini listeler ve noktaları genişletmeden birleştirir;
- çizgede kayıt ve senaryo başına tek kenar vardır.

`tests/unit/test_pytest_plugin.py`: kayıt yalnızca gözlenen beyan değerlerini tutar.
