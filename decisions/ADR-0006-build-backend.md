# ADR-0006: Derleme arka ucu ve bağımlılık grupları

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-10 · Karar sahibi: depo sahibi

## Bağlam

v0.1 şablonu `setuptools>=77` kullanıyor, geliştirme araçlarını `[project.optional-dependencies] dev` altında topluyor ve hatchling'i kabul edilebilir alternatif sayıyordu.

## Bulgular

- PyPA "Writing your pyproject.toml" kılavuzundaki setuptools örneği `requires = ["setuptools >= 77.0.3"]` satırını gösterir ve standartlaştırılmış lisans alanları için en düşük arka uç sürümünün 77.0.3 olduğunu yazar. `license` alanı SPDX ifadesidir; `file` ya da `text` anahtarlı tablo biçimi kullanımdan kaldırılmıştır (V-11).
- pip belgeleri (v26.3) `--group <[path:]group>` seçeneğini belgeler: `pyproject.toml` içindeki adlandırılmış bağımlılık grubunu kurar (V-16). Bu makinedeki pip 25.0.1'in `install --help` çıktısında `group` geçmez (V-22).
- Bu makinede kurulu setuptools 70.0.0'dır; yalıtılmış derleme gereken sürümü indirir.

## Karar

Derleme arka ucu setuptools'tur ve alt sınır `77.0.3`tür. Geliştirme bağımlılıkları yayımlanan üstveriye girmeyen `[dependency-groups] dev` grubundadır. `--group` seçeneğini tanımayan pip sürümleri için aynı liste `requirements-dev.txt` dosyasında tutulur ve CI oradan kurar; `tests/unit/test_packaging.py` iki listenin aynı kaldığını denetler.

Bu karar, ilk taslaktaki "şimdilik `dev` ekstrası" seçeneğinin yerini almıştır: P0 iskeletinde grup ile metin dosyası birlikte kullanıldığı için aşağıdaki geçiş koşulunu beklemek gerekmedi.

Ekstra, yayımlanan üstverinin parçasıdır ve geliştirme araçlarını paketin kullanıcılarına da görünür kılar; bağımlılık grupları (`[dependency-groups]`) bu sızıntıyı önler. Geçiş, desteklenen bütün ortamlardaki pip sürümü `--group` seçeneğini tanıdığında yapılır; bu koşulu CI'daki en eski pip belirler.

## Sonuçlar

- Tek arka uç kullanılır; ikincisi eklenmez. hatchling'e geçiş yeni bir ADR ister.
- Sürüm `pyproject.toml` içinde statiktir ([SSS-PKG-003](../standards/04_release_security.md)). Etiketten türetme (`setuptools-scm`) ek bir derleme bağımlılığıdır ve gerekçesi doğduğunda ayrıca değerlendirilir.
- Şablon [templates/01_bootstrap.md](../templates/01_bootstrap.md) içindedir ve en küçük iskeletle bu makinede derlenip kurularak sınanmıştır ([VERIFICATION.md](../VERIFICATION.md)).

## Kabul testi

`python -m build` temiz bir ortamda sdist ve wheel üretir; wheel depo dışındaki bir sanal ortama kurulur, `python -m pip check` hatasız döner ve paket içe aktarılır.

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. `pyproject.toml` bu kararı uygular (`setuptools>=77.0.3`, `[dependency-groups] dev`); CI'daki temiz kurulum işi aynı koşuda yeşildi.
