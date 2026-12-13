# ADR-0015: Bilimsel doğrulama kapsamı (ilk katman)

Durum: Önerildi ve bu dalda uygulandı (2026-12-13); depo sahibinin kabulü bekleniyor · Tarih: 2026-12-13 · Karar sahibi: depo sahibi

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

   Kayıtlar hiçbir zaman birleştirilmez. Bayat kayıtlar ve denetimin saymadığı kayıtlar hiçbir senaryoyu kapsamaz.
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

## Uygulanmayanlar (F1–F7'nin geri kalanı)

- Beyan edilen ile gözlenen test kapsamının ayrımı: pytest eklentisi `scope`'u işaretçiden alır, testin gerçekten çalıştırdığı girdileri ölçmez.
- Bilimsel mutasyon testi ve test yeterliliği (F2).
- Doğrulama çizgesinin yeni ilişkileri (F3).
- Boşluklardan test planına bağlantı (F5): `design plan` hâlâ kullanıcının yazdığı hipotez ve deneyleri alır.
- Gerçek bir projede ölçüm (F7).

Bu kalemlerin her biri ayrı karar ister. Ölçüm protokolü ve kabul eşikleri sonuçlardan önce yazılmalıdır.

## Kabul testi

`tests/integration/test_verification_coverage.py`:

- iki test aradaki senaryoyu kapsamaz;
- sertifikalı sınır kendi aralığını kapsar;
- noktalar aralığı kapsamaz;
- başarısız, bayat ve boyutu eksik kayıtlar doğru durumu verir;
- metin çıktısı yalnızca kapsanmayanları gösterir.
