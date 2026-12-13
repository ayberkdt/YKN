# ADR-0003: Katalog depoya işlenmez

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-10 · Karar sahibi: depo sahibi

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

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Uygulamadaki karşılığı: depoda izlenen `catalog.json` yoktur (`git ls-files`, 13 Aralık 2026); CI'daki temiz kurulum işi kataloğu kurulu paketten üretir, denetler ve iki dağıtımınkini karşılaştırır (`tools/check_install.py`). Kataloğun sürümde wheel'in `resources/` dizinine konması **henüz uygulanmadı**; bu kabul o adımı ilk sürüm hazırlığına bırakır.
