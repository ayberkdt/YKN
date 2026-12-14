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

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Uygulamadaki karşılığı: depoda izlenen `catalog.json` yoktur (`git ls-files`, 13 Aralık 2026); CI'daki temiz kurulum işi kataloğu kurulu paketten üretir, denetler ve iki dağıtımınkini karşılaştırır (`tools/check_install.py`). Kataloğun wheel'e konması aynı gün uygulandı: `setup.py` içindeki `build_py` kancası kopyalanan kaynaktan `ykn catalog build` çalıştırır ve sonucu `ykn/resources/catalog.json` olarak paketler (editable kurulumda katalog yoktur). `tools/check_install.py` wheel ve sdist kurulumlarında paketlenen kataloğun özetini kurulu koddan yeniden üretilenle karşılaştırır; 13 Aralık 2026'da ikisi de `sha256:c79945ee…` verdi. YKN'nin kendi kodu dekoratör taşımadığından bu katalogda yöntem yoktur (323 sınıflandırılmamış simge); mekanizma, onu benimseyen kütüphaneler içindir.

## Ek: tarama önbelleği (14 Aralık 2026, önerildi, sahibin kabulünü bekliyor)

`ykn catalog build` ve sorgu komutlarının yeniden derleme denetimi, metni değişmeyen bir dosyanın tarama sonucunu yeniden kullanır (`src/ykn/catalog/cache.py`). Anahtar beş parçadır: yorumlayıcı (uygulama ve küçük sürüm; `ast.parse` sürüme göre farklı sözdizimi kabul eder), tarayıcının kaynak özeti, dekoratör modülleri, dosya yolu, dosya metninin özeti. Yorumlayıcı parçası 14 Aralık'taki bağımsız incelemede bulunan bir hatadan sonra eklendi: 3.14'te taranıp önbelleğe alınan bir dosya, ayrıştırılamadığı 3.12'de yeniden kullanılıyordu. Katalog önbellekle ve önbelleksiz aynıdır. Bunu `tests/unit/test_scan_cache.py` sınar. Uncertis kopyasında (1084 dosya) üç katalog birebir eşit çıktı: önbelleksiz, soğuk ve sıcak.

Önbellek projede değil, kullanıcının önbellek klasöründe durur: Windows'ta `%LOCALAPPDATA%/ykn/scan-cache`, öteki sistemlerde `$XDG_CACHE_HOME` ya da `~/.cache` altında. `YKN_SCAN_CACHE=DİZİN` başka bir dizin seçer, `YKN_SCAN_CACHE=off` önbelleği kapatır. Değişen her dosya yeni bir kayıt eklediği için dizin kendiliğinden yalnızca büyür. Bu yüzden 30 gündür ne yazılmış ne okunmuş kayıtlar ve yarım kalmış geçici dosyalar silinir (okunan kayıt, son işaretinden bir gün geçtiyse yeniden işaretlenir); bu budama günde en çok bir kez, bir işaret dosyasının tarihine bakılarak yapılır. Budama yalnızca önbelleğin kendi yazdığı dosyalara dokunur: iki onaltılık haneli parça dizininde anahtar adlı `.json` ve `tmp*.tmp`. Sembolik bağlı dizinleri izlemez. Bu sınır ikinci bağımsız incelemeden sonra kondu: `YKN_SCAN_CACHE` başka dosyalar tutan bir dizini gösterdiğinde, 30 günden eski `db/settings.json` siliniyordu. Silinen kaydın dosyası bir sonraki derlemede yeniden taranır. Dizin her an elle de silinebilir. Gece ölçümlerinde Uncertis kopyasının birkaç derlemesi ve aramaları 4336 kayıtla 43 MB tuttu.

Gerekçe: depo veridir (SSS-AGT-005). Depoyla gelen bir önbellek, kaynakların bildirmediği kayıtlar taşıyabilir ve katalogu taze derlemeyle karşılaştıran denetimi boşa çıkarabilir. Okunamayan ya da beklenen yapıda olmayan bir kayıt yok sayılır ve dosya yeniden taranır. JSON'a dönüşüp geri geldiğinde eşit kalmayan bir tarama hiç yazılmaz.

Ölçüm, aynı Windows makinesinde Uncertis kopyasıyla:
- değişiklikten önce tam derleme 37,7 s;
- dekoratör adı olmayan dosyada ağaç dolaşmayı atlayan erken dönüşle 29,0 s (katalog özeti değişmedi);
- soğuk önbellekle 31,1 s, sıcak önbellekle 19,4 s.

Kalan sürenin çoğu kanonik JSON yazımında (yaklaşık 5 s) ve dosya okumada (yaklaşık 3 s); bu ölçüm profilleyiciyle alındı.

`ykn method search` aynı dizini kullanır: her dosyanın işlev listesi ve ağırlıklı terimleri yorumlayıcıyla birlikte dosya baytlarının, yolunun, kökünün ve arama modülü kaynağının özetiyle tutulur. Biçime uymayan kayıt yok sayılır. Paketlenen katalog (`setup.py`) ve `tools/check_install.py` içindeki yeniden derleme önbelleği kapatır (`YKN_SCAN_CACHE=off`): yayımlanan yapı, makinedeki değişebilir duruma bağlı olmaz.

Reddedilen seçenek: önbelleği `.science/` altında tutmak (yukarıdaki gerekçe).
