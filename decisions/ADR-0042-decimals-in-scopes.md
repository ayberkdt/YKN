# ADR-0042: Kapsamda ondalık sayı

Durum: Kabul edildi (2026-12-25; 2026-12-24'te önerildi ve uygulandı) · Tarih: 2026-12-24 · Karar sahibi: depo sahibi

## Bağlam

Özetlenen kayıtlar ikili kayan noktalı sayı tutmaz; ondalık değerler dizge olarak yazılır ([ADR-0004](ADR-0004-canonical-json.md)). O karar `interval` sınırlarının nasıl yazılacağını açık iş olarak bırakmıştı. Uygulama yalnızca tamsayı kabul etti. Sonuçları şunlardı:

- `{"e": {"points": [0.5]}}` yazan iddia reddediliyordu. Bilimsel kodda girdilerin çoğu tamsayı değildir.
- `observe("a", 7000.0)` çağrısı testi değil, bütün pytest koşusunu iç hatayla düşürüyordu.
- Yazarlar ondalık değerleri `set` içine dizge olarak koyuyordu. Dizge olarak `"0.5"` ile `"0.50"` farklıdır ve hiçbiri bir aralığın içinde sayılmaz.

## Karar

1. **Yazılış.** Tamsayı olmayan sayı, noktası ya da üssü olan bir ondalık dizgedir: `"0.1"`, `"1.5e-7"`. Biçimi [evidence.schema.json](../schemas/evidence.schema.json) içindeki `number` tanımıdır: en çok 20 basamak tam kısım, 40 basamak kesir, üç basamak üs; artı işareti, baştaki gereksiz sıfır ve büyük `E` yoktur.

2. **Anlam.** Bu dizge `points` içinde, `interval` ve `quantity` uçlarında yazdığı sayının tam kendisidir ve kesin kesir olarak karşılaştırılır. `set` içinde metindir, çünkü `"1.1"` ile `"1.10"` iki sürüm olabilir. Yalnızca rakamdan oluşan dizge (`"1"`) her yerde metindir.

3. **Yazar kayan noktalı sayı yazabilir.** İşarette, iddia dosyasında, yan dosyada, şüphe ve bileşim belgesinde, `observe` çağrısında ve `--at` seçeneğinde `0.1` yazılır; kayıtta `"0.1"` olur. Kayan noktalı sayı, onu geri veren en kısa ondalık yazılıştır: `0.1` onda birdir, ona en yakın ikili kesir değil. `1.0` tamsayı 1 olur. İçinde kayan noktalı sayı olan ve metin olmayan bir `set`, `points` olur.

4. **Dekoratörde dizge yazılır.** Kopyalanan `scimeta.py` kayan noktalı sayıyı reddetmeyi sürdürür ([ADR-0002](ADR-0002-integration-modes.md)). Dosyayı değiştirmek projelerdeki bütün kopyaları eskitirdi.

5. **Metin sayıya eşit değildir.** `set` içindeki `"0.5"`, `points` içindeki 0,5'i göstermez. Kalan bir kayıtta yanıt `false` değil `unknown` olur: metnin o sayı olarak yazılmış olması mümkündür ve başarısızlık gözden kaçmamalıdır.

6. **Gözlenen değerin türü denetlenir.** `observe` metin, sonlu sayı ya da Boole değeri alır; numpy sayıları da sayıdır. Başka bir değer yalnızca o testi, nedenini söyleyen bir iletiyle düşürür.

## Reddedilen seçenekler

- **Kayıtlarda kayan noktalı sayıya izin vermek.** ADR-0004'ün gerekçesi değişmedi: aynı kayıt her dilde aynı baytları vermelidir.
- **Pay ve payda yazmak.** `"1/10"` tamdır, ama kimse kapsamı böyle yazmaz ve okumaz.
- **`set` içindeki ondalık dizgeyi sayı saymak.** Sürümü `1.1` olan bir kitaplıkta koşan test, `1.10` sürümü için de sayılırdı.
- **Metin ile sayının aynı yazılışını eşit saymak.** İlk uygulama böyleydi. Rust ile Python'un rastgele sorularda karşılaştırılması, aynı modülün iki işlevinin bu kuralı farklı uyguladığını gösterdi. Kural sadeleştirildi.

## Uygulama

`ykn._core.scope` içindeki `written`, `plain`, `number` ve `value_key`. Modül `evidence` katmanından `_core`a taşındı, çünkü sözleşme, iddia ve kanıt aynı kapsamı yazar. Rust çekirdeğindeki karşılığı `native/crates/kernel/src/scope.rs`tir.

## Denetim

- Rastgele 4.000 kayan noktalı sayı yazılıp okunduğunda aynı sayı geri gelir; 3.000 aralık çifti, testte ayrıca yazılmış kesir aritmetiğiyle aynı sonucu verir (`tests/unit/test_decimals.py`).
- Rust ve Python 200.000 rastgele soruda aynı yanıtı verdi. Bu karşılaştırma depoda değildir; 103 soruluk seçmesi ortak tablodadır (`native/tests/parity/scope_cases.json`).
- JSON şemaları ile elle yazılmış denetim, geçerli ve geçersiz 59 yeni örnekte aynı hükmü verir.

## Kapsam dışı ve açık kalanlar (`pending`)

- Birim dönüşümü yoktur: `"0.5"` km ile `500` m karşılaştırılmaz.
- Ölçüm belirsizliği taşıyan değer (`7000 ± 1`) yazılamaz; aralık olarak yazılır.

## Geri alma

Yeni kayıtlardaki ondalık dizgeler eski sürümlerde `interval` içinde şema hatası verir, `points` içinde metin sayılır. Eski kayıtların anlamı değişmedi, çünkü onlarda bu yazılış yalnızca `points` ve `set` içinde bulunabilirdi; `points` içindeki ondalık dizge artık sayıdır.

## Sonuçlar

- `{"e": {"interval": [0.1, 0.9]}}` gibi bir hedef ve onun kanıtı artık yazılabilir.
- Kanıt: `tests/unit/test_decimals.py`, `tests/integration/test_claims_name_their_cases.py`, `tests/unit/test_method_spec.py`, `tests/unit/test_evidence_records.py`, `tests/unit/test_native_parity.py`.
