# Kütüphanelere geçiş

Bu belgedeki hedef kütüphane betimlemeleri (Kozmos'un `_sources.py` tasarımı, Uncertis'in atıf ve bağımlılık politikası, RPL ve Toporlogy'nin kapsamı) v0.1 paketinden aktarılmıştır. Hiçbir hedef depo bu sürüm hazırlanırken okunmamıştır; her geçişin ilk adımı bu betimlemeyi depoda doğrulamaktır.

## Strateji

Bir bağımsız SDK ve bir depodan bağımsız standart vardır. Her kütüphane kendi alanını, bağımlılık felsefesini ve sürüm takvimini korur. Kütüphane ile SDK arasında döngüsel bağımlılık kurulmaz. Bağlanma biçimi üç kipten biriyle seçilir ([ADR-0002](../decisions/ADR-0002-integration-modes.md)): yan bildirim (M0), kopyalanan shim (M1), çalışma zamanı bağımlılığı (M2). Bağımlılıksız kalmak isteyen kütüphane için öneri M1'dir.

## Her geçişte izlenen adımlar

| # | Adım | Çıktı |
|---|---|---|
| 1 | Depoyu oku: gerçek public API, bağımlılıklar, atıf düzeni, test durumu | Envanter notu; v0.1 betimlemesiyle farklar |
| 2 | Taban çizgisini kaydet | Commit, public içe aktarma yolları, kaynak raporu, test sonucu, içe aktarma ve sıcak yol süresi |
| 3 | Pilot alanı ve 5–10 yöntemi seç | Yöntem listesi ve seçim gerekçesi |
| 4 | Üstveriyi ayrı bir PR ile ekle | Yalnızca dekoratör ya da yan bildirim; davranış değişikliği yok |
| 5 | Mevcut testleri değiştirmeden koş | Taban çizgisiyle aynı sonuç |
| 6 | Kataloğu kur ve `check` koş | Sınıflandırılan, eksik ve çelişen simge sayıları |
| 7 | Bağımsız kanıt kayıtlarını ekle (P3'ten sonra) | İddia başına destek durumu |
| 8 | Ölç ve raporla | Yöntem başına açıklama süresi; içe aktarma ve sıcak yol farkı |

Geçiş boyunca toplu yeniden adlandırma, API kırılması ve geniş bağımlılık eklemesi yapılmaz. Eksik kaynak `pending` kalır; kaynak tahmin edilmez. Sayımlar paydasıyla raporlanır: kaç public simgeden kaçı sınıflandırıldı, kaçı `unknown`, kaç yinelenen, kaç kaynak çatışması, iddia başına kanıt kapsaması.

`ykn init` boş bir projeye en küçük `[tool.ykn]` tablosunu, `notes/` dizinini ve `.science/`, `.ykn/` yoksayma satırlarını ekler; `--dry-run` yalnızca ne değişeceğini söyler. `ykn doctor` yapılandırılmış bütün çevrimdışı denetimleri (notlar ve atıflar, katalog tazeliği, kopyalanan shim sürümü, kanıt denetimi) bir kez koşar ve her başarısızlık için sonraki komutu yazar.

**Kapsamı daraltarak başlama.** Uncertis kopyasında `ykn doctor` (13 Aralık 2026), `roots = ["src"]` ile 3478 `SE3003` hatası verdi: kütüphanenin sınıflandırılmamış public işlevleri. Sahibin aynı gün verdiği kararla `SE3003` artık `development` politikasında uyarı, `release` politikasında hatadır ([provenance/01_citations.md](../provenance/01_citations.md)); benimseme yeşil başlar, ama sürüm denetimi geçmeden önce ya her simge sınıflandırılır ya da `roots` listesi dekoratörü eklenmiş alt paketlerle sınırlanıp paket paket genişletilir. Yardımcı işlevler `@infrastructure` ile işaretlenir. Aynı koşu iki şeyi daha gösterdi: kopyalanan `_scimeta.py` yayımlanmamış bir `PROTOCOL_VERSION` ("1.1") taşıyordu ve shim dosyasının kendi işlevleri yöntem sayılıyordu. İkincisi tarayıcıda düzeltildi; birincisini `doctor` artık `unknown_protocol` olarak bildirir ([ADR-0002](../decisions/ADR-0002-integration-modes.md)).

## Geri dönüş

Geçiş geri alınabilir olmalıdır. Eski kaynak alanları ve eski API silinmez; geçiş takma adları ve kaldırma politikasıyla ([SSS-API-006](../standards/01_python.md)) korunur. Ek yük ölçülür ya da API bozulursa çalışma zamanı üstverisi kapatılır ve yalnızca statik dışa aktarma (M0) kalır. Politika `development`tan `release`e ancak gerçek kanıt kapsaması ölçüldükten sonra yükseltilir; eski kod için taban çizgisi muafiyetleri sahibi ve gerekçesiyle kaydedilir.

## Kozmos (ilk)

v0.1'e göre mevcut tasarım: `_sources.py`, `SourceRecord`, `@source`, `@infrastructure`, `bibliography/*.bib` ve kaynak kuralı testleri.

- Mevcut API ve `read`/`pending` anlamı korunur. Bağdaştırıcı eski kayıtları okur; `read` değeri `equation_read` ve `reviewer_independence: self` olarak aktarılır ve bağımsız incelemeye yükseltilmez ([SSS-PRV-002](../provenance/01_citations.md)).
- Statik tarayıcı mevcut sabit bağımsız değişkenli dekoratörleri tanıyacak biçimde yapılandırılır; dosyalar yeniden yazılmaz.
- Pilot yöntemler kozmoloji, görelilik ve mekanikten seçilir. Her birine `method_id`, kapsam, denklem ilişkisi ve bağımsız kanıt kaydı eklenir.
- Eski kaynak raporu ile yeni doğrudan atıf raporu karşılaştırılır. Dışarıda bırakılan public sınıflar ve yardımcılar açıkça doğrulanır.
- P4'ten sonra iki farklı çıktı için bir izleme oturumu eklenir.

## Uncertis (ikinci)

v0.1'e göre mevcut yaklaşım atıf öncelikli tasarım ile biçimsel ve başvuru testleridir; zorunlu bağımlılığı olmama politikası hâlâ geçerliyse katalog geliştirme aracıyla üretilir.

- Mevcut kaynak anahtarları ve denklem kaydı kullanılır; ikinci bir kaynakça açılmaz.
- Önce yöntemler alana göre envanterlenir ve public API belirlenir.
- Pilot: kovaryans yayılımı, kübatür, ters problem ve tanımlanabilirlik, ölçüm kalibrasyonu. Her yöntem için kesin ya da yaklaşık olduğu, dağılım, pozitiflik, geçerli boyut, birimler ve belirsizliğin anlamı kaydedilir.
- Lean teoremleri yalnızca denetlenmiş ve eşlenmişse kanıt olarak bağlanır ([provenance/04_evidence.md](../provenance/04_evidence.md)).
- Sayısal sıcak döngülere varsayılan olarak sarmalayıcı eklenmez.

## Rocket Propulsion Lab ve Toporlogy

Yöntem seçiminden önce güncel kaynak incelenir. Küçük işlevlerle başlanır; bütün çözücü sonraya kalır. Fiziksel model iddiaları sayısal kod testlerinden ayrı tutulur.

| | RPL | Toporlogy |
|---|---|---|
| Ayrılması gerekenler | Dengeli ve donmuş akış; taşınım bağıntıları; duvar ısı transferi; yanma verimi; model rejimi; çözücü yakınsaması | Malzeme modeli; gerinim kuralı; elastik ve plastik bölge; sınır koşulları; ağ ve yakınsama; homojenleştirme |
| Hata ayrımı | Model ile sayısal hata | Sonlu eleman model hatası ile çözücü hatası |
| Veri | Lisansı belli ampirik geçerleme verisi | Analitik ve üretilmiş çözümler |

Bu çalışma uçuş ya da mühendislik sertifikasyonu değildir.
