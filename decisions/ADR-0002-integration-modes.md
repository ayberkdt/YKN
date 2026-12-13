# ADR-0002: Kütüphaneler SDK'ya nasıl bağlanır

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-10 · Karar sahibi: depo sahibi

## Bağlam

v0.1 iki şeyi birlikte istiyordu: standardı benimsemek için SDK'ya çalışma zamanı bağımlılığı gerekmemesi ve yöntemlerin `from scievidence import source` ile işaretlenmesi. İkincisi birincisini bozar. v0.1 çözüm olarak "shim ya da gömme" seçeneğini anmış ama karar vermemişti. Hedef kütüphanelerden en az biri (Uncertis) v0.1'e göre zorunlu bağımlılığı olmama politikası izler; bu, depo okunarak doğrulanmamıştır.

## Karar

Üç bütünleştirme kipi tanımlanır. Üçü de aynı kataloğu üretir, çünkü katalog çalışan koddan değil kaynak metninden kurulur ([SSS-PRV-004](../provenance/03_registry.md)).

| | M0: yan bildirim | M1: kopyalanan shim | M2: çalışma zamanı bağımlılığı |
|---|---|---|---|
| Kütüphane kodunda değişiklik | Yok | Dekoratör satırları ve tek dosya | Dekoratör satırları |
| Çalışma zamanı bağımlılığı | Yok | Yok | `scievidence` |
| Üstverinin yeri | `science/*.method.json` | Kodun yanında | Kodun yanında |
| Çalışma zamanında iç gözlem | Yok | `metadata_of(fn)` | Tam API |
| Kayma riski | Yüksek: kod taşınınca bildirim eskir | Düşük | Düşük |
| Uygun olduğu durum | Kodu değiştirilemeyen ya da dış paket | Bağımlılıksız kalmak isteyen kütüphane | Uygulama ve izleme kullanan proje |

M1'de proje `src/ykn/citations/scimeta.py` dosyasını `_scimeta.py` adıyla kendi paketine kopyalar (P1'e kadar `prototypes/scimeta_shim.py` idi). Dosya standart kütüphane dışında ve `ykn` içinden bir şey içe aktarmaz (testle korunur), destek matrisiyle birlikte boş satırlar dışında 245 satırdır ve `PROTOCOL_VERSION` taşır. Bu sayıyı `tools/check_blueprint.py` dosyanın kendisinden sayar; dosya değişip bu satır güncellenmezse denetim kusur verir. Tarayıcı dekoratörleri modül adından tanır (`[tool.ykn] decorator-modules`; eski `[tool.scievidence]` tablosu okunmaz, yalnızca uyarı verir).

`PROTOCOL_VERSION` iliştirilen üstveri kaydının biçimini sürümler, dekoratörün doğrulama katılığını değil. ab5cb47'deki değişiklik (kimliklerin tam eşleşmeyle denetlenmesi, örneklerin sınıf üstverisini devralmaması) kayıt biçimini değiştirmediği için sürüm "1" kalmıştır. Aynı protokol sürümündeki iki kopyanın davranışı bu yüzden farklı olabilir; kopya kaymasını protokol sürümü değil, aşağıdaki içerik denetimi yakalar.

## Sonuçlar

- M1 kopyaları zamanla ayrışabilir. `ykn doctor`, `decorator-modules` adındaki her kopyayı `src/ykn/resources/known_shims.json` içindeki yayımlanmış sürümlerle (satır sonu ve sondaki boşluk dışında aynı içerik) karşılaştırır: güncel kopya `current`, eski bir sürüm `outdated` ve değiştirilmiş kopya `modified` olarak uyarı verir; yayımlanmamış `PROTOCOL_VERSION` ise `unknown_protocol` hatasıdır. Liste `tools/known_shims.py` ile Git geçmişinden üretilir. Tarayıcı, shim dosyasının kendi işlevlerini yöntem olarak sınıflandırmaz.
- M0'da simge yolu ile kod arasındaki bağ yalnızca adla kurulur. Tarayıcı, bildirimdeki simgenin kaynakta var olduğunu ve kaynak özetinin bildirimdekiyle uyuştuğunu denetler; uyuşmazlık `SE3006` üretir.
- Aynı simge için hem yan bildirim hem dekoratör varsa dizin kurucu hatayla durur.
- İzleme ([provenance/05_tracing.md](../provenance/05_tracing.md)) yalnızca M2'de kullanılabilir; M0 ve M1 kütüphanelerini izlemek isteyen uygulama SDK'yı kendi bağımlılığı olarak kurar.

## Reddedilen seçenekler

Yalnızca M2: bağımlılıksız kütüphaneleri dışarıda bırakır ve döngüsel bağımlılık riski taşır (Uncertis → SDK → sayısal bağdaştırıcı → Uncertis). Yalnızca M0: üstveriyi koddan uzaklaştırır ve inceleme sırasında gözden kaçar. Docstring içine gömülü üstveri: ayrıştırması kırılgandır ve biçimi şemayla denetlemek zordur.

## Kabul testi

Aynı örnek paket üç kiple işaretlenir; üç katalog, kip alanı dışında bayt bayt aynıdır. M1 paketi SDK kurulu olmayan temiz bir ortamda içe aktarılır ve testleri geçer. Dekoratörlü ve dekoratörsüz içe aktarma süresi ile sıcak yol süresi ölçülür ve raporlanır.

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Uygulamadaki karşılığı: M0 yan bildirimleri ve M1 shim'i katalog derlemesi okur (`src/ykn/catalog/`); yayımlanmış shim sürümleri `src/ykn/resources/known_shims.json` dosyasındadır ve `ykn doctor` kopyalanan shim'i bunlarla karşılaştırır.
