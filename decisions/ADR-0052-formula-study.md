# ADR-0052: Bir aralığın tamamı için iddia: `formula` çalışması

Durum: Önerildi (2026-12-26; uygulandı) · Tarih: 2026-12-26 · Karar sahibi: depo sahibi

## Bağlam

Test, iddiayı koştuğu değerlerde gösterir ([SSS-PRV-006](../provenance/04_evidence.md)). Araştırmacının söylemek istediği ise çoğunlukla bir aralık hakkındadır: "6500 km ile 42000 km arasındaki her yörünge için". Bugüne kadar bunun iki yolu vardı. Biri dışarıdaki bir aracın çıktısını kayda bağlamak ([ADR-0020](ADR-0020-assurance-profile.md)), öteki noktalarla birlikte bir eğim sınırı bildirmekti ([ADR-0035](ADR-0035-cover-study.md)). İlki başka bir araç istiyor, ikincisinde eğimin doğruluğu yazarın sözünde kalıyor.

`ykn read` işlevin formülünü kaynağından okuyor ([ADR-0050](ADR-0050-reading-code.md)), `ykn.rounding` kayan noktalı hatayı bütün aralık için sınırlıyor ([ADR-0049](ADR-0049-rounding-bounds.md)). İkisi birlikte bir iddiayı aralığın tamamında gösterebilir. Eksik olan, bunu bir kayda çevirmekti.

## Kaynak

Bu karar yeni bir yöntem getirmiyor. [ADR-0049](ADR-0049-rounding-bounds.md) ile [ADR-0050](ADR-0050-reading-code.md) içindeki iki yöntemi bir kayda bağlıyor; kaynaklar ve hangi yerlerinin okunduğu orada yazılı.

## Karar

1. **Yeni çalışma türü `formula`.** Söylediği şey: kutudaki her girdi için `function`, `formula` değerini en çok yazılan hatayla döndürür. Üç şeye bakılır, hiçbirinde işlev koşulmaz:
   - kutudan bir girdinin gidebileceği her yolda kaynak bu formülü hesaplıyor mu (kesin cebirle türetim),
   - kutudan bir girdi hata fırlatan bir yola düşebiliyor mu,
   - yuvarlama hatası bütün kutuda yazılan sınırın altında mı.

2. **Denetim kayda inanmaz, yeniden ispatlar.** Kayıtta yalnızca önerme durur. `ykn check` kaynağı okur, formülü türetir ve sınırı baştan bulur. Tipik bir formülde bu saniyenin onda biri sürüyor. Sabit başka bir dosyada değişmişse ve yöntemin sürümü o dosyayı kapsamıyorsa bile sonuç değişir. Yöntemin kodu kayıttan sonra değişmişse çalışma yeniden yargılanmaz: anlattığı kaynak artık yoktur, kayıt bayattır (`stale`). İlk yazımda böyle bir kayıt bugünün kaynağıyla yargılanıyor ve dürüst olduğu hâlde `SE4014` hatası alıyordu (V-179).

3. **Neye dayandığı adıyla yazılır.** C kitaplığının doğruluğu ölçülmüş bir varsayımdır; `accept = ["c_library"]` denmeden karar `conditional` kalır (`SE4016`). Okuyucunun denetleyemediği şeyler için `"reading"`, kutunun söylemediği koşullar için `"where"` gerekir. Kabul edilenler iddianın varsayımları arasında listelenir. Yalnızca IEEE 754 işlemlerinden oluşan bir formül hiçbir şey kabul ettirmez; `formal_assurance` ancak o zaman `met` olur.

4. **Kayıt, gösterilenden fazlasını söyleyemez.** Kapsamı kutunun içinde kalmak ve sınırlanan her girdiyi adlandırmak zorundadır; varsayılan değerinde bırakılanlar ve seçenek argümanları da buna dahildir. `mu` yalnızca Dünya'nın değeri için gösterildiyse kayıtta yazar. Çalışma, iddianın yönteminden başka bir işlev hakkındaysa kabul edilmez. İşaretçi kapsam ve oracle yazmazsa ikisini de çalışma verir.

5. **Çürütmek ile gösterememek ayrıdır.** Formülün yanlış olduğu bir nokta bulunursa test `AssertionError` ile düşer, kayıt `fail` olur ve o nokta iddianın düştüğü yer olarak yazılır. Türetim bulunamazsa ya da sınır yetmezse test `NotShown` ile düşer ve kayıt `inconclusive` olur: iddia henüz gösterilmemiştir, ama karşısında da bir şey yoktur.

6. **Dalın kenarı.** Bir karşılaştırma hesaplanmış bir değere bakıyorsa, kayan noktalı sayılar kenara çok yakın girdilerde öteki yola sapabilir. Formül o yolda yalnızca karşılaştırmanın kendisi sayesinde doğruysa iddia gösterilmiş sayılmaz ve satırı yazılır.

7. **Testte tek çağrı: `prove_formula`.**

   ```python
   @pytest.mark.ykn_claim("orbits.kepler.period#every_orbit", kind="certified_numeric_bound")
   def test_period():
       prove_formula(period, "2*pi*sqrt(a^3/mu)", box={"a": [6500, 42000]},
                     relative_error=1e-14, accept=["c_library"])
   ```

8. **`ykn start` bunu kendisi yazar.** Söylenen şey bir formülse ve bir girdiye `6500..42000` gibi bir aralık verilmişse test eksiksiz çıkar; doldurulacak `...` kalmaz. Komut önce iddiayı dener. Kod formülden ayrılıyorsa dosya yazmaz, ayrıldıkları noktayı gösterir.

9. **Hata sınırı oranlarla da izlenir** (ADR-0049'a ek). Çarpım, bölüm, kök ve aynı işaretli toplamlarda göreli hatalar çarpanların büyüklüğünden bağımsız toplanır. Geniş ve çok boyutlu aralıklarda sınır bu yüzden artık kutuyu bölmeden de keskin çıkıyor. İki yoldan küçük olan alınır. Bir yola kutudan hiçbir girdinin düşmediğini de ayrı bir arama söyler (`unreachable`): iki yanın ortak yanını çıkarır ve kutuyu karşılaştırmayı en çok etkileyen girdi boyunca böler.

10. **Diziler için `shapes`** (2026-12-27). `prove_formula(gravity, "a = -mu*r/norm(r)^3", box={"r[0]": [6500, 42164], …}, shapes={"r": 3}, absolute_error=1e-16, …)` bir vektör işlevini bir bölgenin tamamında gösterir. Kutu dizinin her sayısını adlandırır; kapsam da öyle yazılır. Uzunluk kutudan çıkarılmaz, çünkü yalnızca `state[0]`'ı sınırlayan biri dizinin bir sayılık olduğunu söylemiş olmaz. 0 olabilen bir bileşende göreli hata tanımsızdır; araç `absolute_error` ister.

## Ne gösterir, ne göstermez

`verified`, kaynağın bütün kutuda bu formülü bu hatayla hesapladığını gösterir. Formülün doğa için doğru olduğunu göstermez; formül bir kitaptan ya da makaleden gelmeli ve testte yazmalıdır. Okuyucunun, cebir çekirdeğinin ve hata sınırının kendi kodları ispatlanmadı; sınandıkları kapsam ADR-0049, ADR-0050 ve V-173'tedir. Bu ispat bağımsız inceleme değildir: formülü de testi de aynı kişi yazdıysa aynı yanlış ikisinde de olabilir.

## Reddedilen seçenekler

- **Kaydın içinde ispatı saklamak.** Türetim adımları kayda yazılabilirdi; ama denetim onları kaynağa karşı yine baştan kurmak zorunda kalırdı. Saniyenin onda biri süren bir işi saklamak yalnızca eskiyen bir kopya üretir.
- **C kitaplığını sessizce kabul etmek.** Kullanımı kolaylaştırırdı; varsayımı görünmez yapardı.
- **Gösterilemeyen iddiayı `fail` saymak.** Bir araç yetersizliği, kodun yanlışı gibi görünürdü.
- **Test yazmadan, yalnızca iddia dosyasıyla göstermek.** Mümkün; ama kanıtın iki ayrı girişi olurdu. pytest tek kapı olarak kalıyor.

## Kapsam dışı ve açık kalanlar (`pending`)

- Bir işlevin bir formüle ancak belli bir yöntem hatasıyla yaklaştığı iddialar (seri kesmesi, yinelemeli çözücü).
- Nesnenin yöntemleri `ykn start` ile bağlanmıyor; test elle yazılabiliyor.
- Tam sayı girdiler kayan noktalı sayı gibi ele alınıyor. Python tam sayılarında hata daha küçüktür, ama bu ayrıca ispatlanmadı.

## Geri alma

`formula` türünü, `prove_formula` yardımcısını ve `ykn start` içindeki aralık yolunu kaldırmak yeter. Yazılmış kayıtlar o zaman bilinmeyen bir çalışma türü taşır ve denetimde sayılmaz; iddialar "gösterilmedi" durumuna döner.
