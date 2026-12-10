# ADR-0003: Katalog depoya işlenmez

Durum: Önerildi · Tarih: 2026-12-10

## Bağlam

Katalog kaynak ağacından üretilir. Depoya işlenirse her kod değişikliği iki yerde fark yaratır ve işlenen kopya eskiyebilir; işlenmezse depoyu klonlayan biri kataloğu görmek için aracı çalıştırmak zorundadır.

## Karar

`catalog.json` depoya işlenmez. Yetkili kaynaklar izlenir: dekoratörlü kod, yan bildirimler, kaynak deposu ve işlem sözlüğü. Katalog CI'da üretilir, PR çıktısı olarak eklenir ve sürümde wheel'in `resources/` dizinine konur.

## Sonuçlar

- CI, kataloğu iki kez kurup baytların aynı olduğunu denetler. Belirlenimsizlik bir hata olarak yakalanır.
- `catalog check` yerelde çalışma ağacı ile verilen bir katalog özetini karşılaştırır (`SE3006`).
- PR incelemesinde katalog farkı görülmek istenirse CI, ana daldaki katalog ile PR katalogu arasındaki farkı yorum olarak üretir.
- SDK kurmayan kullanıcı kataloğu sürüm çıktısından ya da wheel içinden düz JSON olarak okur.

## Reddedilen seçenek

Kataloğu işlemek ve CI'da güncelliğini denetlemek. Bu, birleştirme çatışması üretir ve "işlenen dosya doğrudur" izlenimi verir; oysa doğruluk kaynağı koddur.

## Kabul testi

Aynı commit üzerinde iki ayrı işletim sisteminde kurulan katalogların özeti aynıdır. Bir dekoratör bağımsız değişkeni değiştirildiğinde `catalog check` sıfırdan farklı kodla çıkar.
