# ADR-0004: Özet için kısıtlı kanonik JSON profili

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-10 · Karar sahibi: depo sahibi

## Bağlam

Katalog özeti, uygulama özeti ve `evidence_id` kayıtların baytlarından hesaplanır; aynı kayıt her platformda aynı baytları vermelidir. v0.1 iki yol göstermiş ve seçmemişti: RFC 8785'i (JCS) benimsemek ya da kısıtlı bir kodlama tanımlamak. `json.dumps(sort_keys=True)` çıktısının JCS'ye eşit olmadığını da belirtmişti.

RFC 8785, Haziran 2020 tarihli, "Informational" statüsünde bir belgedir (V-15). JCS anahtarları UTF-16 kod birimlerine göre sıralar ve sayılar için ECMAScript biçimini tanımlar. Python standart kütüphanesinde JCS uygulaması yoktur; `_core` katmanı ise standart kütüphane dışına bağımlı olamaz.

## Karar

Özetlenen kayıtlar **SE-CJ1** adlı kısıtlı profile uyar.

1. Anahtarlar dizgedir; değerler `null`, Boole, tamsayı, dizge, dizi ya da nesnedir.
2. İkili kayan noktalı sayı yoktur. Tolerans gibi ondalık değerler dizge olarak yazılır (`"1e-12"`).
3. Bütün metin Unicode NFC biçimine getirilir.
4. Normalleştirme sonrası yinelenen anahtar hatadır.
5. Serileştirme: anahtarlar Unicode kod noktasına göre sıralı, ayraçlar `,` ve `:`, boşluk yok, ASCII dışı karakterler kaçışsız, kodlama UTF-8.
6. Özet `sha256:` önekiyle küçük harfli onaltılık yazılır.

Girdi ayrıştırması yinelenen anahtarı ve `NaN`, `Infinity` değerlerini reddeder. Profil `prototypes/canon.py` içinde uygulanmış, P0'da `src/ykn/_core/canonical.py` dosyasına taşınmıştır; ekleme sırasından ve Unicode biçiminden bağımsızlık ile ret durumları sınanmıştır.

## Sonuçlar

- JCS uyumluluğu iddia edilmez. Sıralama farkı yalnızca temel çok dilli düzlemin dışındaki karakterleri içeren anahtarlarda ortaya çıkar; şema anahtarları ASCII olduğundan pratikte görünmez, ancak iddia yine de yapılmaz.
- Kayan noktalı sayının yasak olması şema tasarımını etkiler: `scope` içindeki `interval` sınırları özetlenen kayıtta dizge ya da tamsayı olarak tutulmalıdır. [evidence.schema.json](../schemas/evidence.schema.json) şu an `number` kabul eder; P3'te özetlenen biçim ile değişim biçimi ayrılır ya da alan dizgeye çevrilir. Bu açık bir iştir.
- Başka dilde yazılan bir okuyucu profili altı kuraldan uygulayabilir; diller arası test verisi P1'de eklenir.

## Reddedilen seçenek

JCS'yi benimsemek: ya üçüncü taraf bağımlılığı ya da ECMAScript sayı biçiminin elle uygulanmasını gerektirir. Kayıtlarda kayan noktalı sayı bulunmadığında bu karmaşıklığın karşılığı yoktur.

## Kabul testi

Aynı kayıt farklı anahtar sırası ve farklı Unicode biçimiyle verildiğinde özet aynıdır (prototipte var). Kayan noktalı değer içeren kayıt `TypeError` verir (prototipte var). Sabit test verisinin özeti Linux, Windows ve macOS koşucularında aynıdır (P1).

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Uygulamadaki karşılığı: SE-CJ1 `src/ykn/_core/canonical.py` içindedir. Aynı gün eklenen `MAX_JSON_DEPTH` (512) iç içelik sınırı bu profilin okuma tarafına aittir ve özetleri değiştirmez.
