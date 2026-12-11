# SSS: paketleme, CI, sürüm ve güvenlik

## Paketleme

### SSS-PKG-001: Paket `src/` düzenindedir

- MUST: Dağıtılan kod `src/<paket>/` altındadır; testler `tests/` altındadır ve pakete kurulu hâliyle erişir.
- MUST: Testler depo kökünü `sys.path`e eklemez.

Düz düzende çalışma dizinindeki paket kurulmadan içe aktarılabilir ve eksik dosya, yanlış paket verisi gibi paketleme hataları gizlenir. `src/` düzeni geliştirme kurulumu (`python -m pip install -e .`) gerektirir.

### SSS-PKG-002: Wheel ve sdist temiz ortamda sınanır

- MUST: CI wheel'i depo dizininin dışındaki temiz bir sanal ortama kurar, `python -m pip check` koşar, paketi içe aktarır, CLI'yı ve paket verisine erişimi sınar.
- MUST: sdist'ten yeniden wheel üretilir ve aynı duman testi koşar.
- MUST: Duman testi `importlib.metadata.version()` değerini ve paketin `__file__` yolunun kurulu ortamı gösterdiğini denetler.

Düzenlenebilir kurulumla geçen test, dağıtım çıktısının testi değildir.

### SSS-PKG-003: Sürümün tek kaynağı vardır

- MUST: Sürüm tek yerde tutulur (statik `pyproject.toml` alanı ya da git etiketinden türetme; ikisi birden değil). `__version__` gerekiyorsa `importlib.metadata`dan okunur.
- MUST: Dağıtım sürümü PEP 440'a uyar.

### SSS-PKG-004: İçe aktarmanın yan etkisi yoktur

- MUST: Paketi içe aktarmak ağ isteği yapmaz, dosya yazmaz, depo taramaz, ağır hesap başlatmaz ve günlük yapılandırmaz.
- MUST: Bunu bir test denetler: içe aktarma, soket ve dosya yazımı engellenmiş bir alt süreçte yapılır.

### SSS-PKG-005: Bağımlılık yönü tek yönlüdür

- MUST: Katmanlar arası içe aktarma kuralları ([architecture/01_repository.md](../architecture/01_repository.md)) statik olarak denetlenir (import-linter ya da AST tabanlı test).
- MUST: Döngüsel içe aktarma, işlev içine taşınan yerel `import` ile değil sorumluluk ayrılarak çözülür.
- SHOULD: Çalışma zamanı bağımlılıkları en az kümedir; geliştirme, test ve belge bağımlılıkları ayrı gruplardadır. Yeni bağımlılık için lisans, platform, bakım durumu ve güvenlik etkisi ADR'de yazılır.

Statik denetim dinamik içe aktarmayı kanıtlamaz; eklenti ve koşullu içe aktarma yolları için duman testi yazılır.

### SSS-PKG-006: Paket verisi `importlib.resources` ile okunur

- MUST: Şema ve katalog gibi paket verisi wheel'e dahildir ve `importlib.resources` ile okunur; çalışma zamanında depo köküne güvenilmez.
- MUST: Ham büyük veri ve gizli değerlendirme dosyaları wheel ve sdist dışındadır.

## CI ve sürüm

### SSS-REL-001: CI dört kademede koşar

| Kademe | Tetikleyici | İçerik |
|---|---|---|
| PR | Her PR | Lint, biçim, tip, hızlı testler, mimari ve kaynak politikası, paket duman testi |
| Ana dal | Birleştirme | Geniş test takımı, platform ve sürüm matrisi |
| Zamanlı | Gecelik ya da elle | Yavaş oracle, stokastik, geçerleme, mutasyon, başarım |
| Sürüm | Etiket | Zorunlu tam takım, temiz çıktı doğrulaması, güvenlik taraması, belge derlemesi, kanıt arşivi, onay |

- SHOULD: Dal koruması zorunlu denetimleri ister; CI yapılandırma değişikliği inceleme gerektirir.

### SSS-REL-002: Destek matrisi sınanmış sürümlerden oluşur

- MUST: `requires-python` ve belgelenen platformlar CI'da gerçekten koşan matrisle aynıdır.
- MUST: Matris hem en düşük hem en yeni uyumlu bağımlılık sürümlerini ve isteğe bağlı ekstraların var ve yok durumlarını kapsar.

10 Aralık 2026'da Python geliştirici kılavuzuna göre 3.11, 3.12 ve 3.13 güvenlik düzeltmesi, 3.14 ve 3.15 hata düzeltmesi aşamasındadır; 3.11'in ömrü 2027-10'da biter ([VERIFICATION.md](../VERIFICATION.md), V-12). Önerilen matris [ADR-0005](../decisions/ADR-0005-python-support.md) içindedir.

### SSS-REL-003: Sürüm kapısı bilinmeyeni doğrulanmış saymaz

- MUST: `release` politikası şu durumlarda sürümü reddeder: yinelenen kimlik, tanımsız atıf, geçersiz şema, sürüm kapsamındaki bir iddia için eksik, eski ya da çelişen kanıt, özeti olmayan kanıt dosyası, kayıtsız API kırılması.
- MUST: `unknown` hiçbir politikada `supported` sayılmaz.
- SHOULD: `experimental` yöntemler sürüm iddia kümesinin dışında tutulabilir; dışarıda tutulanlar sürüm notunda listelenir.

Emniyet açısından kritik ya da uçuş nitelendirmesi gerektiren kullanım, bu denetim listesinin sağlamadığı bağımsız bir kurumsal süreç ister.

### SSS-REL-004: Her sürümün değişiklik kaydı ve özeti vardır

- MUST: Değişiklik kaydı Added, Changed, Deprecated, Removed, Fixed, Security başlıklarını kullanır.
- MUST: Sürüm kaydı git etiketini, çıktıların SHA-256 özetlerini, şema sürümünü ve katalog özetini içerir.
- SHOULD: Arşivlenen sürüme DOI alınır.

Belgelenmiş derleme ortamı ile bayt bayt aynı çıktı ayrı özelliklerdir; ikincisi ölçülmeden iddia edilmez.

### SSS-REL-005: Başarım gerilemesi aynı koşucuda ölçülür

- SHOULD: Kıyaslamalar sabit durumlar, denetimli iş parçacığı sayısı, ısınma ve tekrarla koşar; ortanca ve yayılım raporlanır.
- SHOULD: Paylaşılan koşucudaki gürültülü sonuç katı eşik yerine inceleme tetikler; kıyaslama birim testlerinden ayrı koşar.

## Güvenlik

Tehditler ve güven sınırları [architecture/04_threat_model.md](../architecture/04_threat_model.md) belgesindedir; aşağıdaki kurallar o modelin CI ve yayın tarafındaki karşılığıdır.

### SSS-SEC-001: CI en az yetkiyle çalışır

- MUST: İş akışı varsayılanı `permissions: contents: read`tir; yazma yetkisi yalnızca gereken işe verilir.
- MUST: Güvenilmeyen PR'dan otomatik yayın yapılmaz; yayın işi ayrıdır ve onay ister.
- SHOULD: PyPI yayını kısa ömürlü OIDC kimliğiyle (trusted publishing) yapılır; uzun ömürlü belirteç saklanmaz.

### SSS-SEC-002: Eylemler değişmez sürüme sabitlenir

- MUST: Üçüncü taraf CI eylemleri commit SHA'sına sabitlenir ve güncellemesi incelemeden geçer.

10 Aralık 2026'da `actions/checkout` v7.0.1, `actions/setup-python` v7.1.0 ve `actions/upload-artifact` v7.0.2 en son sürümlerdir (V-13). Şablonlardaki etiketler bu sürümleri gösterir; SHA değerleri kopyalanmadan önce kaynağından alınır.

### SSS-SEC-003: Ağ erişimi açık istekle yapılır

- MUST: Varsayılan test takımı ağsız çalışır. Ağ kullanan komut bunu adında ya da bayrağında taşır (`refs verify --online`).
- MUST: Çözümleyici izinli alan adları listesi, zaman aşımı, geri çekilmeli yeniden deneme, hız sınırı ve önbellek kullanır; iç ağ adreslerine yönlendirmeyi izlemez.
- MUST: Kaynak üstverisinde geçen bir URL kendiliğinden indirilmez.

### SSS-SEC-004: Güvenilmeyen girdi sınırlanır, çalıştırılmaz

- MUST: Katalog, kanıt ve iz dosyaları için boyut, derinlik, öğe sayısı ve yol sınırı uygulanır; yol dizin dışına çıkamaz.
- MUST: `eval`, `exec`, `pickle` ve güvensiz YAML yükleme güvenilmeyen girdide kullanılmaz. Üstverideki ifade çalıştırılmaz; denetleyiciler izinli kimlik listesinden seçilir.
- MUST: Yinelenen anahtar ve sonlu olmayan sayı içeren JSON reddedilir (`src/ykn/_core/canonical.py`, `loads_strict`).

### SSS-SEC-005: Gizli bilgi depoya, kayda ve isteme girmez

- MUST: Depoda gizli bilgi taraması koşar; `.gitignore` bu taramanın yerine geçmez.
- MUST: Kimlik bilgisi günlüklere, kanıt kayıtlarına ve ajan istemlerine yazılmaz. Hassas verinin özeti de bilgi sızdırabilir; dışa aktarımdan önce ayıklama politikası uygulanır.

### SSS-SEC-006: Yayın çıktısının bileşen listesi ve kökeni üretilir

- SHOULD: Her çıktı için SBOM (CycloneDX ya da SPDX) ve derleme kökeni kaydı üretilir; bağımlılıklar güvenlik açığı taramasından geçer.

Uyumluluk (örneğin SLSA düzeyi) kanıtı olmadan iddia edilmez. İmza ve köken kaydı çıktıyı kimin ürettiğini gösterir; kodun doğruluğunu göstermez. Bilinen açığın bulunmaması güvenli olduğunu kanıtlamaz.

Kaynaklar: [PyPA paketleme](https://packaging.python.org/en/latest/), [trusted publishing](https://docs.pypi.org/trusted-publishers/), [SLSA](https://slsa.dev/), [SPDX](https://spdx.dev/).
