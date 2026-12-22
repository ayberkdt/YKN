# Değişiklik kaydı

## Yayımlanmamış

### Gerçek projede deneme ve açık kalan noktalar (22 Aralık 2026, gece)

- **CI'da kanıt tarifi** ([şablon](templates/04_evidence_ci.md)). GitHub Actions için iki iş: biri kanıtı kaydedip kontrol noktası ekliyor ve günlüğü denetliyor, öteki bir birleştirme isteğinin hedef daldaki kayıtları silmediğini denetliyor. Betikleri test geçici bir Git deposunda koşturuyor.
- **Koşu bildirimi** ([ADR-0037](decisions/ADR-0037-run-manifest.md), önerildi). Kalan testi `-k` ile dışarıda bırakıp kayıt almak iddiayı tanısız `supported` yapıyordu. Kayıtlı her koşu artık işaretli testlerin ne olduğunu bir dosyaya yazıyor. Desteklenen bir iddianın bugünkü kodda hüküm vermemiş testi ve toplanamayan test dosyası `SE4024` alıyor (`release` altında hata). Ham dosyasıyla birlikte silinen başarısızlık kontrol noktası olmadan da görünüyor. Atlama nedeni kayda ve plana giriyor.
- **Şüphenin kapsamı** ([ADR-0030](decisions/ADR-0030-assurance-case.md)). Bir şüphe artık yalnızca bazı durumlarla ilgili olduğunu `scope` alanında söyleyebiliyor. İddia yine `supported` olmuyor ama şüphenin dışındaki bir noktada `ykn verification assertable` gösterilene izin veriyor. Hedefin dışında kalan şüphe yalnızca notlarda görünüyor. `assertable`, kapsanmış bir iddiayı reddederken artık onu tutan şüpheyi de söylüyor.
- **Uncertis'in bütün test takımıyla deneme** ([rapor](adoption/uncertis_full_audit.md)). 9.248 iddia, iki YKN sürümü, iki politika. `development` altında hiçbir hüküm değişmedi. `release` altında 4.304 iddia desteğini yitirdi; hepsinde bağımsız testin oracle'ı neyi paylaştığını yazmıyor (`SE4017`).
- **Plan önce var olan kaydı onarır** ([ADR-0036](decisions/ADR-0036-mend-first.md), önerildi). Denemede `release` planının 4.379 "yeni kanıt" adımından 4.378'i yanlıştı: test ya geçmiş ama sayılmamıştı ya da atlanmıştı. Plan artık kaydın neden sayılmadığını ve ne değişeceğini söylüyor (`mend_record`) ya da atlanan testi koşturuyor (`run_skipped`). Denetim satırına `excluded_by` alanı eklendi. Çok iddialı projede metin çıktıları özetleniyor; JSON eksiksiz.
- **Denetim iki kat hızlı.** Aynı test dosyası ve bildirilen bağımlılık koşu başına bir kez özetleniyor, iddialar yöntemlere bir kez dağıtılıyor. Uncertis'te `development` denetimi 49–59 saniyeden 26 saniyeye indi, kayıt eklentisinin pytest açılışına eklediği süre 34 saniyeden 12'ye. JSON çıktısı aynı.
- **Noktalardan aralığa: `cover`** ([ADR-0035](decisions/ADR-0035-cover-study.md), önerildi). Bir aralık üzerindeki iddia artık bir testle gösterilebiliyor: test marjları bildiriyor, yazar marjın girdiyle en çok ne kadar hızlı değişebileceğini beyan ediyor, denetim de noktaların çevresindeki bölgelerin kutuda boşluk bırakmadığını kesin tamsayı aritmetiğiyle yeniden hesaplıyor. Boşluk varsa yeri yazılıyor. Noktalar yanlış eğimi çürütebiliyor ama doğru olduğunu gösteremiyor; bu yüzden güvence profili `claimed` diyor. `verification compile` aralık isteyen sınır iddiaları için bu iskeleti yazıyor.
- **Sabit olmayan inceltme oranı** ([ADR-0034](decisions/ADR-0034-varying-refinement.md), önerildi). `observe_grids` ve `goal` artık üç ızgarada iki farklı oranı kabul ediyor; önceden çalışma `invalid` oluyordu. Gözlenen mertebe ASME yordamının denkleminden (Celik ve diğerleri 2008) bulunuyor. Denklemin tek pozitif çözümü var ya da değerler yakınsamıyor. Eşit oranlı çalışmaların sayıları değişmedi.
- **Davranış değişikliği: bağımsız test aralık beyan edemez** ([ADR-0033](decisions/ADR-0033-tested-ranges.md), önerildi). Kapsamına `[0, 9]` yazan tek bir geçen `independent_numerical_test`, aralık üzerindeki iddiayı tanısız `supported` yapıyordu. Yeni kayıt artık aralık yazamıyor. Eski günlükteki böyle bir geçen kayıt okunuyor ama sayılmıyor (`SE4023`); kalan kayıt sayılmaya devam ediyor. Aralık yazan `convergence_study` ve `experimental_validation` kayıtları notlarda listeleniyor.
- **Davranış değişikliği: hedefin parçaları üzerinden destek** ([ADR-0032](decisions/ADR-0032-joined-support.md), önerildi). Üç durumu üç ayrı testle sınayan iddia `unsupported` kalıyor, işaretine üç değeri de yazan tek test ise onu `supported` yapıyordu. Artık hedefin her parçası kendi kayıtlarıyla gösterilince iddia destekleniyor; durum başına yazılmış testler, yakınsama çalışmaları ve komşu aralıklardaki sınırlar sayılıyor. Kanıt satırlarına `partial` uygulanabilirliği ile `supports`, iddia satırına `joined` eklendi. Eksik parça tanıda ve planda bölgesiyle yazılıyor (`no record covers x in (3, 5)`). Bir parçanın dayandığı ortak varsayım iddianın tamamını düşürüyor. Rust çekirdeği aynı kuralı uyguluyor. ADR-0031'in `no_single_record` boşluğu ile `one_record` adımı kalktı.

### Güvence iş paketleri (22 Aralık 2026)

- **Davranış değişikliği: hedefin içindeki karşı örnek** ([ADR-0022](decisions/ADR-0022-refuting-failures.md), önerildi). Kalan bir kayıt artık hedefin içinde kaldıysa sayılır; önceden hedefin tamamını örtmesi gerekiyordu. `[0, 9]` üzerindeki bir iddia, `5`'te kalan bir testle `release` altında `supported` kalıyor ve hiçbir tanı verilmiyordu; artık `review_required` ve `SE4010` alıyor. Yeri bilinmeyen başarısızlık da iddiayı desteklenmiş göstermiyor. Kapsam yazmayan sözleşme iddiaları aynı kurala uyuyor. `verification coverage` başarısız kayıtları `failures` alanında kapsamlarıyla listeliyor, `explain` kalan kaydın senaryonun içinde mi dışında mı kaldığını yazıyor. Rust çekirdeği aynı kuralı uyguluyor.
- **Davranış değişikliği: tasdiksiz başarısızlık** (ADR-0022). `release`, tasdiksiz bir `fail` kaydını yok sayıyordu; `development`ın `review_required` dediği iddia `release` altında `supported` görünüyordu. Güven düzeyi artık yalnızca destekleyen kayıtta aranıyor. Verisi olmayan kalan `convergence_study` kayıtları da sayılıyor.
- **Davranış değişikliği: oracle bağımsızlığı** ([ADR-0023](decisions/ADR-0023-common-causes.md), önerildi). `independent_numerical_test` kaydı artık bir oracle ve oracle'ın sınanan kodla ne paylaştığını yazan `shared_dependencies` listesini taşımak zorunda; taşımayan geçen kayıt `SE4017` alıyor ve `release` altında sayılmıyor. Denetim bu alanı önceden okumuyordu.
- **Tek hata noktası.** Desteği tek başına düşürebilen paylaşılan bağımlılık `SE4018` olarak bildiriliyor (`development`'ta uyarı, `release`'te hata). İkinci bir oracle ya da `[tool.ykn] accepted-common-causes` tanıyı kaldırıyor. Yöntemin atıf verdiği ve oracle'ın adını andığı kaynağı denetim kendisi buluyor.
- **Varsayım bakımı.** `ykn verification assumptions` her iddianın dayandığı koşulları, paylaşılan bağımlılıkları ve birlikte yanıldığında desteği düşüren kümeleri listeliyor; `--without AD` o varsayım olmadan hangi iddiaların düştüğünü veriyor. `withdrawn-assumptions` listesindeki bir ada dayanan geçen kayıtlar sayılmıyor.
- **`diversity` çalışması.** İki ya da daha çok uygulamanın aynı girdide birlikte yanılma oranını Clopper–Pearson üst sınırıyla yargılıyor.
- **Yanlışlama koşucusu** ([ADR-0024](decisions/ADR-0024-falsification.md), önerildi). `falsify(margin, box=...)` bir kutuda iddiayı bozan girdiyi arıyor: önce bağımsız rastgele girdiler, sonra en düşük marjların çevresi. Denetim girdileri kayıttan yeniden üretiyor; düşürülen ya da eklenen bir marj çalışmayı geçersiz kılıyor. Başarısızlık görülmezse oran kesin binom sınırıyla yargılanıyor. Bulunan karşı örneğin yeri kaydın kapsamı yerine geçiyor. Geçen arama kapsama sayılmıyor, `verification coverage` onu ayrı listeliyor.
- **Yeniden denetlenen sertifikalar** ([ADR-0025](decisions/ADR-0025-rechecked-certificates.md), önerildi). `certificate` çalışması bir sonucu tanığıyla birlikte bildiriyor: doğrusal sistemin çözümü ve yaklaşık ters, pozitif tanımlılık, Lyapunov kararlılığı, simetrik özdeğer, doğrusal programın eş çözümü. Denetim teoremin koşulunu tam sayı aritmetiğiyle hesaplıyor. Kapsamlı profilde biçimsel güvencenin `rigor: checked` düzeyi böylece doldu; politika adı `scoped-assurance/2` oldu.
- **Türev kodu ve hedef nicelik** ([ADR-0026](decisions/ADR-0026-goal-oriented.md), önerildi). `adjoint` çalışması elle yazılmış adjoint kodu iç çarpım özdeşliğiyle, `taylor` çalışması yönlü türevi Taylor kalanının mertebesi ve türev hatasının büyüklüğüyle, `goal` çalışması kesin değeri bilinmeyen bir hedef niceliğin hata kestirimini ızgaralar arası tutarlılıkla sınıyor.
- **Kullanımdaki modelin izlenmesi** ([ADR-0027](decisions/ADR-0027-monitoring.md), önerildi). `monitor` çalışması tarihli artıkları alıyor; ortalama kaymasını ve gürültü genişlemesini her adımda geçerli bir saptayıcıyla, ortalama hatayı yine her adımda geçerli bir aralıkla yargılıyor. Ölçüm boşlukları ve geçerlenen koşulların dışındaki adımlar da denetleniyor. Yeni `--as-of TARİH` seçeneği süresi biten izlemeyi `stale` yapıyor; tarih verilmezse rapor bunu not ediyor.
- **Kanıt boşluğundan test iskeleti** ([ADR-0031](decisions/ADR-0031-test-skeletons.md), önerildi). `ykn verification compile` planın adımlarını bir pytest modülüne çeviriyor: uygulamanın çağrısı, iddia işareti ve açık kalan kapsam yazılı; oracle, beklenen değer ve tolerans `...`. İşaretinde `...` kalan test atlanıyor ve kayıt yazmıyor.
- **Düzeltme: desteğe götürmeyen plan.** Senaryoları ayrı kayıtlarla kapsanan iddia için `gaps` 0 boşluk sayıyor, `plan` bir üst düzey öneriyordu; denetim ise iddiayı desteklemiyordu. Önce `gaps` `no_single_record`, `plan` `one_record` adımını vermeye başladı; ikisi de yukarıdaki ADR-0032 ile kalktı. İki boyutlu bir hedefin bütün kombinasyonları tek adımda isteniyor; aralık isteyen adım, onu kapsayamayacak türleri `points_only` alanında yazıyor.
- **Kayıtlı şüpheler ve güvence vakası** ([ADR-0030](decisions/ADR-0030-assurance-case.md), önerildi). `[tool.ykn] doubts` ile gösterilen `ykn-doubts/1` dosyaları bir iddia ya da bileşim hakkındaki şüpheyi tutuyor. Açık şüphesi olan iddia `supported` olmuyor (`SE4022`) ve sınanmış bir noktada bile öne sürülemiyor. Yanıt, adı geçen kayıtlar sayıldığı sürece geçerli. `ykn verification case` denetim raporundan bir güvence vakası üretiyor: Markdown, JSON ya da gsn2x girdisi.
- **Düzeltme: bileşik gereksinim.** Gereksinimi `all_of` ya da `any_of` olan bir iddia `ykn evidence audit` ve ona dayanan bütün komutları `ValueError` ile durduruyordu (`b19c44a` ve öncesi). İddia artık okunuyor; sözleşmeden ve iddia dosyasından gelen bileşik gereksinim uçtan uca sınanıyor.
- **İddiaların bileşimi** ([ADR-0029](decisions/ADR-0029-composition.md), önerildi). `[tool.ykn] compositions` ile gösterilen belgeler bileşen iddialarının garantilerini doğrusal eşitsizliklerle yazıyor. Yeni `ykn verification compositions` komutu bütünün sınırının bu garantilerden çıkıp çıkmadığını kesin aritmetikle denetliyor: çıkıyorsa hangi garantilerin hangi katlarla toplandığını, çıkmıyorsa sınırın bozulduğu noktayı yazıyor. Tutmayan bileşim `SE4021` veriyor. İddia satırlarına `proposition` eklendi.
- **Silinen başarısızlık** ([ADR-0028](decisions/ADR-0028-log-checkpoints.md), önerildi). **Davranış değişikliği:** kalan bir testin dosyasını düzenlemek ya da silmek, kaydının olayını ya da ham dosyasını silmek artık iddiayı `supported` yapmıyor. Başarısızlık, aynı test aynı durumlarda geçince, kod değişince ya da `ykn evidence revoke EV-ID --reason METİN` ile gerekçeli olarak geri çekilince kapanıyor. `ykn evidence checkpoint` günlükteki olayları listeliyor; listelenen bir olay kaybolursa denetim `SE4019` veriyor ve hiçbir iddia `supported` olmuyor. `--expect-head` dışarıda saklanan günlük başını alıyor. Kaydı olmayan başarısız koşu `SE4020` ile bildiriliyor. Rapora `log` bloğu eklendi.
- **Düzeltme: numpy kuruluyken kalan testler.** numpy ve scipy kurulu temiz bir ortamda 13 test `cannot load module more than once per process` ile kalıyordu (`b19c44a` ve öncesi). CI bu kütüphaneleri kurmadığı için testleri atlıyor ve hata görünmüyordu. `tests/conftest.py` onları artık iç pytest koşularından önce yüklüyor.
- **Hükümlerin mutasyon taraması.** Yeni çalışma türlerinin hüküm modülleri satır satır değiştirilip testlerin fark edip etmediğine bakıldı. Bir hükmü değiştiren hata bulunmadı. Testlerde ise boşluk vardı: sertifikada `‖I − RA‖` normunu satırların en büyüğü yerine en küçüğü alan bir hata fark edilmezdi. Bu ve benzeri boşluklar bağımsız hesapla kapatıldı. `falsify` girdi dizisi sabit değerlerle donduruldu, çünkü kayıt yalnızca marjları tutuyor ve denetim girdileri bu diziden yeniden üretiyor.
- **Kaynak arşivi.** Çevrimiçi okunup saklanmayan kaynaklar artık özetsiz kaydediliyor ve `python tools/sources.py verify` onları `ONLINE` diye ayrı listeliyor; eşleşen kaynaklara katmıyor. `pin` komutu bu kaynakları indirip özetlerini listeye yazıyor. Metin kaynakları için `sources/text/` eklendi.

### Kapsamlı güvence ve deney tasarımı (21 Aralık 2026)

- **Kapsamlı güvence profili** ([ADR-0021](decisions/ADR-0021-scoped-assurance.md), önerildi). `verification coverage` her boyut için hedef kapsam üzerinde ayrı bir karar verir: `full`, `partial`, `unknown`, `open`, `failing` ya da `disputed`; örtülmeyen bölgeleri ve kararın kuralını (SA001–SA104) yazar. Kayıt kapsamlarının birleşimi tam hesaplanır: iki kayıt hedefi birlikte örtüyorsa örtülmüş sayılır, bir noktalık boşluk da görünür. Eski profil (`assurance`) değişmedi.
- **Bilinmeyen sürüm.** Sürümü konunun sürümüyle karşılaştırılamayan bir kayıt (denetim satırında `revision_known: false`) bir boyutu hiçbir zaman tam ya da güncel yapmaz; en çok `unknown` yapar. İkinci okumada bulundu, yeni profilin ilk hâlinde `full` veriyordu.
- **Sürüm kapısı.** `ykn verification assertable --require BOYUT`, iddiayı yalnızca istenen boyut hedef kapsamda tam ve güncel ise kurulmuş sayar.
- **Davranış değişikliği: deney tasarımı beyanı.** `validation` ve `validation_set` çalışmaları hataların bağımsızlığını (`independence="declared"`) ya da aralarındaki ilişkiyi (`correlations`, GUM denklem 16) ister; `nees` örneklerin bağımsız koşulardan geldiğini (`independence="independent_runs"` ve her örnekte `run`) ister. Beyan yoksa hüküm `conditional` olur ve `SE4016` verilir: `development`'ta uyarı, `release`'te hata. Aynı NEES örneğinin kopyaları artık doğrulama sayılmaz. Tek duyarlıklı `precision` çalışması `invalid`.
- **Kaynak arşivi.** JCGM 100:2008 (GUM) eklendi; `python tools/sources.py verify` 28/28.


### Dış incelemenin güvence açıkları (19 Aralık 2026)

- **Duyarlık:** `precision` artık beyan edilen üretim duyarlığını (`production_bits`) da denetliyor ve her sonucu kendi bit sayısına yuvarlıyor. Yalnızca yüksek duyarlıkta doğru olan bir yöntem `verified` almıyor; 24 bitlik "0.1" artık float32 değeriyle karşılaştırılıyor.
- **Rigoröz aralık:** `enclosure` artık aracın çıktı dosyasını (`certificate_path`) ve SHA-256 özetini (`certificate`) istiyor; denetim dosyayı özetleyip karşılaştırıyor. Profilde biçimsel güvence yalnızca bağımsız incelenmiş kayıtla `met` oluyor, aksi hâlde `claimed`. YKN aracın rigörünü yeniden denetleyemez.
- **SBC:** sıralar ayrıca `L+1`'i bölen her ince çözünürlükte ve tam çözünürlükte Bonferroni düzeltmeli bantla, bir de Monte Carlo p-değerli ki-kare testiyle denetleniyor. Az sayıda değere yığılmış ya da değerlerin bir alt kümesine yayılmış sıralar, kaba histogram düzgün görünse de yakalanıyor.
- **Güncel geçerleme:** `continuous_validation` boyutunun adı `current_validation` oldu. Boyut izleme yapmıyor; sapma saptama ve zamanla güven kaybı `pending`.
- **CI:** mypy 2.5'in `bundle.py`'de bulduğu iki tip hatası düzeltildi. CI, 18 Aralık'taki üç push'ta bu adımda kırmızıydı.

### Güvenilirlik çalışmaları ve güvence profili (18 Aralık 2026)

- **On üç yeni çalışma türü** ([ADR-0020](decisions/ADR-0020-assurance-profile.md), önerildi). `observe_study(tür, ...)` metamorfik ilişkiyi, korunan niceliği, duyarlık taramasını, Monte Carlo aritmetiğinin anlamlı basamağını (Verificarlo), CRPS ve enerji skorunu, NEES/NIS ki-kare tutarlılığını, simülasyon tabanlı kalibrasyonu (SBC), uyarlamalı konformal kapsamayı ve sınırını (Gibbs–Candès önerme 4.1), adjoint ya da DWR kestiriminin etkinliğini, rigoröz araçların aralıklarını, çok koşullu V&V 20 geçerlemesini ve olasılıksal Richardson kestirimini (Oates ve diğerleri 2025) bildirir. Denetim her hükmü ham sayıdan yeniden hesaplar.
- **Güvence profili.** `verification coverage` her iddia için sekiz boyutu ayrı ayrı verir: kod doğrulaması, çözüm doğrulaması, sayısal güvenilirlik, biçimsel güvence, belirsizlik kalibrasyonu, fiziksel geçerleme, uygulanabilirlik ve sürekli geçerleme. V&V merdiveni korunur; boyutlar puana toplanmaz.
- **Kaynak arşivi.** Kararların dayandığı 27 kaynak `sources/pdf/` altında yerel olarak saklanır (depoya girmez). `sources/manifest.json` her kaynağın adresini, okunan bölümlerini ve SHA-256 özetini tutar; `python tools/sources.py verify|fetch` arşivi denetler ve yeniden kurar.
- **Yazım sırasında bulunanlar.** Kayan noktalı sayılar koşu dosyasına en kısa ondalık yazımla girdiği için duyarlık çalışması 53 bitlik hatayı sıfır görecekti; artık ikili değer karşılaştırılıyor. Olasılıksal Richardson'ın ölçek kestiricisi neredeyse tam uyumda sadeleşmeye uğruyordu; artık artık biçiminde (`|L^-1 (f - m 1)|^2`) hesaplanıyor. `pytest.approx`'un varsayılan `1e-12` mutlak toleransı küçük değerli iki testi etkisiz kılıyordu; düzeltildi.
- **Bağımsız inceleme.** On hata ve beş tasarım açığı bulundu, hepsi düzeltildi. En önemlisi: olasılıksal Richardson'ın seçimi verinin birimine bağlıydı ve yakınsamayan bir veri yalnız birimi değiştirilince `verified` alabiliyordu. Artık ölçek profilleniyor ve koşullanma kuralı yalnız korelasyon matrisine bakıyor. Diğerleri ADR-0020 "Sonuçlar" bölümünde. Eklenen 18 regresyon testinin 18'i de eski kodda düşüyor.

### Modern doğrulama ve geçerleme (18 Aralık 2026)

- **En küçük kareler GCI.** `observe_lsq_grids` dört ve daha çok ızgarada Eça ve Hoekstra'nın (2006) yordamını uygular: `φ = φ_o + α h^p` en küçük karelerle uydurulur, uyumun standart sapması `U_s` belirsizliğe eklenir, gözlenen mertebe güvenlik çarpanını ve veri aralığına geri dönüşü seçer ([ADR-0019](decisions/ADR-0019-modern-vv.md), önerildi). Saçılan ızgara verisi artık üç ızgaranın gizlediği bir belirsizlik olarak görünür.
- **Ölçüme karşı geçerleme.** `observe_validation` ASME V&V 20'nin karşılaştırma hatasını (`E = S − D`) ve geçerleme belirsizliğini (`u_val`) hesaplar; `observe_area` model ile ölçümün dağılımları arasındaki alanı (Ferson, Oberkampf ve Ginzburg). Kabul eşikleri çalışmada beyan edilir.
- **`validated` basamağı ölçüm ister.** `experimental_validation` türü tek başına 4. basamağa çıkarmaz; doğrulanmış bir `validation` ya da `area` çalışması gerekir. Kayıt yine sayılır ve iddiayı destekler.
- **İnceleme düzeltmeleri.** Bağımsız inceleme beş bulgu verdi, hepsi regresyon testiyle düzeltildi: logaritmik ıraksayan veri (`φ ~ ln h`) yuvarlamaya bağlı olarak `verified` alabiliyordu; çok küçük belirsizlikler `u_val`'ı sıfıra düşürüyordu; bildirilen mertebe tarama aralığını aşabiliyordu; kesin çözüm oracle'lı başarısız bir ızgara çalışması yanlış basamağı düşürüyordu; beyan edilen eşikler denetim raporunda görünmüyordu. Belirsizliği hiç beyan edilmemiş bir geçerleme artık `invalid`.

### Gelişmiş doğrulama yöntemleri (18 Aralık 2026)

- **Yakınsama çalışmasının hükmünü denetim verir.** `convergence_study` önceden yalnızca testin geçip geçmediğini taşıyordu; yanlış mertebeyle geçen bir test `convergence` olarak sayılıyordu. Artık test ham veriyi bildirir ve denetim hükmü kendisi hesaplar ([ADR-0018](decisions/ADR-0018-order-verification.md), önerildi): `observe_order` kesin (MES) ya da üretilmiş (MMS) çözüme karşı en az üç düzeyde gözlenen mertebe; `observe_grids` kesin çözüm olmadan üç ızgarada Richardson kestirimi ve GCI; `observe_coverage` üretilmiş evrende (MMU) belirsizlik nicelemesi yönteminin tahmin aralıklarının kapsaması, Clopper–Pearson aralığıyla. Yeni oracle türleri: `exact_solution`, `manufactured_solution`, `manufactured_universe`. Verisi `pass` hükmünü göstermeyen kayıt `SE4014` alır ve sayılmaz; verisi olmayan çalışma `SE4015` alır (`release`'te sayılmaz). GCI hesabı NASA NPARC'ın çözümlü örneğini yeniden üretir. İddianın V&V basamağı (`tested`, `code_verified`, `solution_verified`, `validated`) `verification coverage` çıktısında görünür; boşluğu kalmayan iddiaya `verification plan` bir üst basamağı önerir (`raise_level`). Bağımsız inceleme sekiz hata buldu, hepsi regresyon testiyle düzeltildi: NumPy sayılarıyla geçen testin kaydının reddedilmesi, bozuk bir `study` bloğunun denetimi çökertmesi, geri çekilen kaydın `SE4014`'ü temizlememesi, tartışmalı kayıtların basamağı yükseltmesi ve başarısız kaydın onu düşürmemesi, üretilmiş verinin `validated` basamağına çıkması, sınırsız `tolerance`, ıraksayan ızgaraların doğrulanması ve yalnız en ince mertebenin yargılanması. Asimptotik bölge oranı artık hükme girmez: `p` aynı üç ızgaradan geldiğinde özdeş olarak `|f1 / f2|`'dir.
- **V&V basamağı.** `verification coverage` her iddia için `tested`, `code_verified`, `solution_verified`, `validated` sırasında kesintisiz ulaşılan basamağı gösterir; `verification plan` boşluk kalmayınca son adım olarak bir üst basamağı ve ona neyin ulaştırdığını verir. Demo README'sine "One rung up" bölümü eklendi: bir mertebe testi demo iddiasını basamak 2'ye çıkarır; `formal_order=3` yazılınca test yine geçer ama denetim kaydı reddeder.
- **Eşik beyan edilir.** Okunan kaynakların hiçbiri gözlenen ile kuramsal mertebe arasında sayısal bir eşik vermiyor; eşik çalışmada yazılır ve hükümle birlikte gösterilir. Sabit olmayan inceltme oranı ve salınımlı yakınsama reddedilir. MMA ("Method of Manufactured Averages") için kaynak bulunamadı; uygulanmadı.
- **Bulunan hata.** Clopper–Pearson hesabı yaklaşık 1000 denemeden sonra taşıyordu (binom katsayısı ayrı bir `exp` içindeydi); uçtan uca test yakaladı, düzeltildi ve birim testine bağlandı.

### Demo proje ve defter (14 Aralık 2026)

- **[`examples/demo`](examples/demo/README.md).** Tek yöntemli kuadratür kütüphanesi, bir iddia ve etiketli bir test. Akış: katalog, `pytest --ykn-evidence`, `verification coverage`, `plan`, `explain`, `adequacy`. Test dört hedef senaryodan birini koşmuyor; dört mutant hayatta kalıyor, biri (`b - a` yerine `b + a`) her testin `[0, 1]` üzerinde koşmasından. [`walkthrough.ipynb`](examples/demo/walkthrough.ipynb) aynı adımları bir kopyada koşar. `tests/integration/test_demo.py` README'deki çıktıları denetler.
- **Mutasyonda duyarlılık eşiği.** `ykn verification adequacy --sensitivity`, hayatta kalan kayan noktalı sabit mutantını %1 ve %10 kaydırarak yeniden koşar ve testlerin fark ettiği ilk değişikliği yazar. Örnek: demo'da `the tests notice 0.5 -> 0.55`. Ana sayımlar değişmez. Karar ADR-0016'ya öneri olarak eklendi.
- **İkinci bağımsız incelemenin bulguları.** Budama yalnızca önbelleğin kendi yazdığı dosyaları siler: `YKN_SCAN_CACHE` başka dosyalar tutan bir dizini gösterince eski `settings.json` siliniyordu. Kapıda denetim hatası varken her yanıtın `may_assert` alanı da `false` olur ve yanıt satırı artık "established" demez. NaN ya da sonsuz bir `--at` değeri çökme yerine ret alır. Denetim hatası satırı 80 sütuna bölündü.
- **Tarama önbelleği budanır.** Önbellek dizini yalnızca büyüyordu (Uncertis kopyasının birkaç derlemesi 43 MB). 30 gündür ne yazılmış ne okunmuş kayıtlar ve yarım kalmış geçici dosyalar günde en çok bir kez silinir; dizin her an elle de silinebilir. Okunan kayıt, son işaretinden bir günden çok geçtiyse yeniden işaretlenir: her derlemede okunan değişmemiş bir dosyanın kaydı 30 gün sonra silinip yeniden taranmaz. İşaret açık dosya tanıtıcısının tarihinden okunur; her okumada `utime` çağırmak Windows'ta kayıt başına yaklaşık 0,2 ms tutuyordu (1000 dosyada ölçüldü).
- **Soğuk taramada `global`/`nonlocal` geçişi.** Tarayıcı bu deyimleri bulmak için her modülün bütün ağacını dolaşıyordu. Bu deyimler yalnızca düz ASCII anahtar sözcüklerden ayrıştırılır, başka yazım sözdizimi hatasıdır; metinde sözcük yoksa dolaşım atlanır. Uncertis kopyasında (1084 dosya, 130'unda sözcük geçiyor) soğuk derleme süreç CPU'su iki çiftte 31,4 → 21,8 s ve 26,4 → 23,5 s; katalog bayt bayt aynı. Bu dalı daha önce hiçbir test sınamıyordu; `global` ve `nonlocal` ile yeniden bağlama testleri eklendi.
- **Bağımsız incelemenin iki bulgusu düzeltildi.** (1) `verification assertable` denetim hatası varken izin veriyordu: okunamayan bir başarısız kanıt olayı sessizce düşüyor, kapı 0 ile çıkıyordu. Artık her denetim hatası izni kaldırır ve hatanın ilki yazılır. Aynı adı iki kez veren `--at` reddedilir. (2) Tarama ve arama önbelleklerinin anahtarında yorumlayıcı sürümü yoktu: 3.14'te taranan dosya, ayrıştırılamadığı 3.12'de yeniden kullanılıyordu. Anahtara uygulama ve küçük sürüm eklendi. İkisi de yeniden üretilip regresyon testine bağlandı. İncelemenin küçük bir notu da düzeltildi: senaryosu olmayan bir iddia `--at` verilmeden sorulduğunda `outside_target` değil `not_established` alır (ikisi de izin vermez). `--at` değeri, iddianın hedefi o boyutta metin kümesi tutuyorsa metin kalır: `grid=1` artık `["1"]` kümesiyle eşleşir (önce sayı 1'e çevrilip reddediliyordu). `verification explain --at` sayıyı değeriyle eşleştirir: `dimension=3.0` senaryo `3`'ü bulur, `1` ise `true` sayılmaz.
- **Uzun süren sorguda ilerleme satırı.** Katalog sorguları 200 ya da daha çok kaynak dosyada yeniden derleme denetimini başlatırken standart hataya bir satır yazar (`--no-rebuild-check` bu denetimi atlar). `method search` de 0,4 s'yi geçtiyse kaç dosya arayacağını yazar. Standart çıktı değişmez.
- **Büyük ağaçta sorgu gecikmesi.** `ykn method search`, kaynak dosyaların işlev listesini aynı kullanıcı önbelleğinde dosya baytlarının özetiyle tutar. Freshness denetiminin okuduğu girdileri ikinci kez okumaz. Sözcük kökü bulma önbelleğe alındı. Katalog okumadaki tek vekil karakter denetimi Python döngüsü yerine regex ile yapılıyor. Kökün yolu her dosya için yeniden çözülmüyor. Uncertis kopyasında, sıcak önbellekle, üçer koşunun medyanı (süreç CPU süresi; makine yüklüyken duvar saati oynak çıktı): `method search` 34,1 s'den 10,6 s'ye, `catalog build` 9,5 s'den 6,5 s'ye indi. Arama JSON'u ve katalog birebir aynı. Taramada her kapsamın bağları bir kez çıkarılır ve AST özetinin alan listesi düğüm türü başına bir kez sıralanır. Önbelleksiz (soğuk) derlemenin CPU süresi iki çiftte 30,4 / 30,1 s'den 28,6 / 25,5 s'ye indi; katalog aynı.
- **Artımlı katalog derlemesi.** Metni, yolu ve tarayıcısı değişmeyen dosyanın taraması yeniden kullanılır. Önbellek projede değil, kullanıcının önbellek klasöründedir (`YKN_SCAN_CACHE=off` kapatır); depoyla gelen bir önbellek katalog denetimini boşa çıkaramaz. Tanınan dekoratör adı olmayan dosyada iki ağaç dolaşması atlanır. Uncertis kopyasında tam derleme 37,7 s'den 29,0 s'ye, sıcak önbellekle 19,4 s'ye indi. Üç katalog birebir aynı. Sorgu komutlarının yeniden derleme denetimi de önbelleği kullanır. Karar ADR-0003'e öneri olarak eklendi; sahibin kabulünü bekliyor.
- **`explain` ve `assertable` `--at` değerini aynı okur.** `explain` tırnaklı metni (`backend="numpy"`) eşleştiriyor, `assertable` tırnağı metnin parçası sayıyordu; karışık bir kümede (`["1", 1]`) `explain` `1` ile iki senaryoyu da buluyordu. Artık ikisi de `coverage.read_at` ile okur: metin kümesinde `numpy` ile `"numpy"` aynı değerdir, öteki boyutlarda değer JSON'dur ve `1` metin `"1"` değildir. `explain` de aynı adı iki kez veren `--at` değerini reddeder (önce hiçbir senaryoyla eşleşmiyor diye hata veriyordu).
- **Kör deneyin koşu adımları.** `benchmarks/blind_study.py`: soru ve anahtar dosyalarının mührü (SHA-256), tohumlu soru ve kol sırası, kol etiketi olmayan değerlendirici paketi ve notları geri birleştiren eşleme. Kolu ele veren "ykn" sözcüğü geçen yanıtlar sayılır. Soru ve anahtar yazımı sahipte kalır.
- **Literatür taraması ve geniş kör deney protokolü.** [research/04_literature_2026-12.md](research/04_literature_2026-12.md) köken, doğrulama ve ajan araçlarını tarar; her kaynağın doğrulanma derecesi etiketlidir. [research/05_blind_experiment_protocol.md](research/05_blind_experiment_protocol.md) en az 100 yeni soru, kol başına 3 tekrar, rol ayrımı ve sonuçlardan önce sabitlenen başarı ölçütü içerir; koşulmadı. [`benchmarks/blind_analysis.py`](benchmarks/blind_analysis.py) tekrarları soru içinde ortalar, soru üzerinden küme bootstrap'i ve çoğunluk oyu McNemar testi yapar, örneklem hesabı verir.
- **Yanıt öncesi kanıt kapısı: `ykn verification assertable`.** Bir iddia kesin dille söylenmeden önce sorulur. Kararlar: `established`, `established_here` (yalnızca o noktada), `not_established`, `contradicted`, `outside_target` (hedef kapsamın dışında: boşluk değil, dış değer). Söylenebilir kararlarda çıkış kodu 0, ötekilerde 1. `say` alanı kayıtların gösterdiğinden fazlasını söylemeyen bir cümledir. Demoda kapsanmış `(sin, 8)` noktası `established_here`, kapsanmamış `(exp, 64)` noktası `not_established`, `n = 128` ise `outside_target` veriyor.
- **Hibrit arama: `ykn method search KELİME...`.** `method find` işlemin tam adını ister; ajan çoğu zaman yalnızca kelimeleri bilir. Yeni komut katalog kayıtlarını (kimlik, işlem, özet, sınırlama, koşul, iddia) ve kaynak köklerindeki bütün fonksiyonları tek sırada BM25 ile sıralar. Katalogdaki bir yöntemin fonksiyonu iki kez listelenmez. Katalogda olmayan fonksiyon `CODE` olarak, sözleşmesi ve kanıtı olmadığı yazılarak gösterilir. Uncertis kopyasında 7 yöntem ve 17.688 fonksiyon taranarak ilk sırada katalogda olmayan `gaussian_rule` bulundu (yaklaşık 22 s, bir Windows makinesi). Eşleşme metindir, kanıt değildir.
- **Bağlam paketinde bilimsel bilgi kaybı denetimi ve geri getirme.** `research()` bütçe aşılınca alanları düşürürken sınırlamaları, iddiaları ve denklem kimliklerini en sona bırakır; denklem metni kimlikten önce düşer. Düşen her koşul, sınırlama, denklem kimliği ve iddia `loss` içinde adıyla listelenir; bir öğe ancak metni gönderilen `prompt` içinde geçiyorsa korunmuş sayılır. `expand`, kesilen içeriği aynı anlık görüntüden yöntem başına geri getiren istekleri verir. Önceden sınırlamalar dördüncü sırada, özetle birlikte düşüyordu ve kayıp yalnızca evre adıyla (`capabilities_limitations`) görünüyordu.
- **`--ykn-evidence tests` kayıtları `tests/` içine yazıyordu.** Seçenek değer alır; arkasındaki test yolu kanıt dizini sayılıyordu. Python kodu içeren bir dizin artık kanıt dizini olarak reddedilir ve kullanım hatası döner (demo yazılırken bulundu).
- **`adequacy` başlayamayan test komutunun nedenini gizliyordu.** Taban koşusu kullanım hatasıyla düşünce son satır (`rootdir: ...`) gösteriliyordu. Artık son hata ya da özet satırı gösterilir.

### Üçüncü dış inceleme (14 Aralık 2026)

Her bulgu önce karşı örnekle yeniden üretildi:

- **Kapsam olduğundan geniş görünüyordu.** (3, 1) ve (6, 3) senaryolarını koşup `observe` ile boyutları tek tek bildiren döngülü test dört senaryoyu kapsıyordu ve iddia `supported` çıkıyordu. Aynı senaryoları koşan parametrik test ise iki senaryo kapsıyor ve `unsupported` kalıyordu. Artık birlikte değişen boyutların eşleşmesi bilinmiyorsa bu boyutlar kayıttan düşer (`unpaired`) ve kapsam `unknown` olur. Yeni `observe_scenario(**değerler)` birlikte koşan değerleri bildirir: kombinasyonlar tam çarpım değilse her biri ayrı kayıt olur. Döngü ve parametrik test artık aynı iki senaryoyu kaydediyor.
- **`compose` arama sınırında kesin `fail` veriyordu.** 4096'dan çok atama olduğunda her girdinin ilk eşleşmesi tutuluyor ve geçerli bir atama varken `incompatible` dönülüyordu. Artık aynı denetim sonucunu ve aynı simge boyutlarını veren adaylar tek aday sayılıyor. Sınır yine aşılırsa girdiler arası simge çakışması `unknown` olur ve yanıt `conditional` döner.
- **Kanarya zaman aşımı `complete` sayılıyordu.** Yeni `canary_inconclusive` durumunda hiçbir mutant koşulmaz ve çıkış kodu 3 olur.

### ADR kabulü (14 Aralık 2026)

Depo sahibi ADR-0014 (nicelik kimliği), ADR-0015 (doğrulama kapsamı) ve ADR-0016 (mutasyonla test yeterliliği) kararlarını kabul etti. Üçünün kodu zaten main'deydi; kod değişmedi.

### Dış inceleme düzeltmeleri (13 Aralık 2026, gece)

Her biri karşı örnekle yeniden üretildi, sonra düzeltildi:

- **Kare matris:** `compose` bir girdinin `[n, n]` şeklinde `n`'yi ilk eksende bağlayıp ikinciyi yok sayıyordu; `[2, 3]` çıktısı kare girdi için `compatible` çıkıyordu. Aynı simgenin iki ekseni artık bir boyut alır: iki farklı sayı `fail`, simgesel eksenler `unknown`.
- **Sıraya bağlı karar:** `compose` her girdi için ilk en iyi çıktıyı seçip simgeleri sonra bağlıyordu; çıktıların bildirim sırası değişince karar `incompatible`'dan `compatible`'a dönüyordu. Artık atamaların hepsi (en çok 4096) birlikte denenir; seçim sıradan bağımsızdır.
- **Sıfır ondalık sabit (F7 ölçümünün bulduğu):** `adequacy` `0.0`'ı `0.0 * (1 + 1e-3)` ile "değiştiriyor", kaynak aynı kalıyor ve hiçbir testin öldüremeyeceği bir mutant sayılıyordu. Sıfır artık `1e-3` olur; metni değiştirmeyen aday mutant sayılmaz. Uncertis sonuçları düzeltme öncesi araçla alındı ve öyle kaydedildi.
- **Eskimiş kayıt yeni kanıt sanılıyordu (F7 ölçümünün bulduğu):** `verification plan`, Uncertis'te 11 adımın hepsine "NEW EVIDENCE" diyordu; oysa 10'unda gerekli türden bir kayıt vardı ve yalnızca kodun başka bir sürümüne karşı alınmıştı. Yeni `refresh_stale` adımı bu kayıtları adıyla listeler; yeni kanıt yalnız kaydı hiç olmayan senaryo için istenir.
- **`adequacy` ilerleme satırı:** Uncertis'te yöntem başına 115–271 s süren koşu sessizdi. Artık her test koşusu standart hataya geçen süreyle bir satır yazar (`[ 12.3s] mutant 3/10 M002: killed (4.1s)`); JSON ve metin raporu değişmez. `compose` çıktısı seçilmeyen eşleşmeleri `not chosen` diye işaretler.
- **Eksik tekrar kaydı:** `trace diff --repeat` tekrar koşusunda hiç bulunmayan bir çıktıyı `nondeterministic` sayıyordu; artık `undetermined` ("output missing from the repeat run").

- **Eski odaklı karşılaştırma:** `benchmarks/focused_replay.py`, bağlam betiğine bütçe argümanını vermiyordu; 98a3b7f'den beri `IndexError` ile çıkış 1 veriyordu. Sahibin kararıyla (14 Aralık 2026) betik, odaklı kola çalışmanın koşulduğu bütçeyi (3200) verir; önceki kolun betiği bütçe almaz. E1 kuralı korundu. Kopya veritabanında iki kol çıkış 0 verdi; aynı koşulda eski çağrı çıkış 1. Bu, `focused_replay_20261213.json`'un sabitlediği betik özetini değiştirir: o kayıt düzeltme öncesi betiğe bağlıdır.

### Test yeterliliği, plan ve çizge (ADR-0015 eki, ADR-0016, 13 Aralık 2026)

- **`ykn verification adequacy --method ID -- KOMUT`:** yöntemin fonksiyonunda tek düğüm değiştirilir (aritmetik, karşılaştırma, %0,1 kaydırılmış katsayı, işaret) ve test komutu projenin geçici kopyasında koşar; proje dosyalarına yazılmaz. Taban koşu geçmezse `baseline_failed`, hata fırlatan kanarya mutantı testleri geçirirse `not_exercised` (çıkış 3). Sonuç `killed`/`survived`/`timeout` sayılarıdır; hayatta kalan mutant test boşluğu ya da eşdeğer mutanttır, ayrım yapılmaz.
- **`ykn verification explain`, `plan`, `graph`:** bir senaryoyu kayıt kayıt ve boyut boyut açıklama; boşlukları kapatacak adımlar (önce başarısızlık, sonra eksik boyut, sonra en az kapsama birleştirilmiş yeni kanıt); yöntem–iddia–senaryo–kayıt çizgesi (`--dot`).
- **Gözlenen kapsam:** pytest eklentisinde `observe(ad, değer)`; kayıt kapsamı testin gerçekten koştuğu beyan değerlerine daraltılır, hiç koşulmayan boyut düşer, kapsam genişletilmez; fark ham dosyada `scope_check`.

### Bilimsel doğrulama kapsamı (ADR-0015, 13 Aralık 2026)

- **`ykn verification coverage|gaps|matrix`:** bir iddianın hedef kapsamı senaryolara bölünür (`set`/`points` değerleri tek tek, aralıklar bütün) ve her senaryo için onu tek başına kapsayan sayılan kayıt ile kanıt biçimi (`proof`, `certified_region`, `physical_validation`, `convergence`, `tested_points`) raporlanır. Kayıtlar birleştirilmez: 3 boyut/1σ ve 6 boyut/3σ testleri 3 boyut/3σ'yı kapsamaz. `gaps` yalnızca kanıt boşluklarını verir (eksik senaryo, belirsiz uygulanabilirlik, çelişen kanıt, hedef kapsamı ya da bölgesel kanıtı olmayan iddia). Tek yüzde üretilmez. `evidence audit` raporundaki kanıt satırları artık kaydın `scope` alanını taşır.

### Doğruluk ve güven açıkları (F0, 13 Aralık 2026)

Dış değerlendirmenin F0 bulgularının beşi de karşı örnekle yeniden üretildi; her biri için regresyon testi var.

- **Aynı koşul kimliğinin ikinci tanımı atılmıyor:** iki yöntem bir koşul kimliğini farklı kısıtlarla (`n >= 10`, `n <= 5`) tanımladığında ikinci tanım sessizce düşüyor ve durum `pass` çıkıyordu. Artık her tanımın kısıtları sayılır, satır `conflict` ve `differs_in` verir, durum `pass` olamaz.
- **Değişken kimliği (ADR-0014, şema 1.2):** koşullar `variables` alanında kısıt değişkenlerinin niceliğini, birimini ve tanım kümesini bildirebilir. Aynı adlı farklı nicelikler birleştirilmez; bildirilmemiş ortak addan doğan çelişki `possible_conflict` olarak incelemeye gider; iki birimle bildirilen nicelik karşılaştırılmaz; `integer` değişkenler tamsayılarda karara bağlanır.
- **`method compose` girdi başına karar verir:** bir girdi `pass`, öteki `fail` iken yanıt `compatible` oluyordu; artık `incompatible`. Hiçbir çıktının beslemediği girdi yanıtı `partial` işaretler. Koşul tanımı çatışması ya da kısıt çelişkisi inceleme ister ve `compatible`'ı engeller. B'nin simgesel eksenleri A'nın eksenlerine bağlanır; aynı simgenin iki girdide farklı boyuta bağlanması yakalanır.
- **Karara bağlanamayan kısıt `pass` vermez:** çok değişkenli kısıt çözücüsüz `unknown` kaldığında `assumptions` durumu `pass` oluyordu; artık `unknown`.
- **Yeniden koşu koşulları:** `trace diff` ve `revalidate confirm` iki koşunun girdilerini, üst düzey parametrelerini, ortamını ve bildirilen bağlamını karşılaştırır; biri farklıysa ya da gösterilemiyorsa çıktılar `undetermined` olur ve temizlenmez. Fonksiyon girdisi kod sayılır, veri gibi karşılaştırılmaz (`code_inputs`); ilk sürüm onu da karşılaştırdığı için Uncertis pilotunda hiçbir çıktı temizlenmiyordu. Koşular artık `environment` yazar; `ScientificSession(context=...)` tohum, veri sürümü ve protokolü adlarıyla ve parmak iziyle kaydeder.
- **Güven sınırı:** `ykn-cli` (Rust ikili dosyası) dışarıdan gelen istekte `trusted` alanını reddeder; bu listeyi yalnızca tasdikleri anahtarla doğrulayan Python API'si geçebilir. Önceden `ykn-cli`'ye `trusted` yazan herkes release politikasında tasdiksiz kanıtı geçerli saydırabiliyordu. `Workspace.ask(policy="release")` artık her iddianın kararını tasdik doğrulamalı `explain`'den alır; iki yanıt aynı anlık görüntüde aynıdır.

### Akıl yürütme, deney planlama ve makale çıktısı (13 Aralık 2026)

- **İddialar için yeniden koşu:** `revalidate confirm --cases FILE --tests-before JUNIT --tests-after JUNIT` işaretli iddiaları kayıtlı testlerinin değişiklikten önceki ve sonraki sonuçlarıyla ayırır: hepsi aynıysa `cleared`, biri değiştiyse `confirmed`, test yok, atlanmış ya da koşmamışsa `still_flagged`. Uncertis pilotunda iddia yanlış alarmı 88/97'den 0/97'ye indi; gerçek etki de test sonucuyla tanımlandığı için bu öngörü başarımı değildir.
- **Yeniden koşuyla doğrulama:** `ykn trace diff ÖNCE SONRA [--repeat KOŞU]` aynı iş akışının iki koşusunda çıktı özetlerini karşılaştırır (`unchanged`, `changed`, `nondeterministic`, `undetermined`); `python -m ykn.experimental revalidate confirm` etki raporunun işaretli çıktılarından yeniden koşuda bit bit aynı çıkanları temizler. Değer parmak izi artık yalnızca bildirilmiş alanları olan dataclass örneklerini kodlar. Uncertis pilotunda çıktı yanlış alarmı 53/60'tan 0/60'a indi, kaçırma 0/17 kaldı; yalnızca kaydedilmiş girdi için geçerlidir, iddia alarmları değişmedi.
- **Nicel koşul kısıtları (ADR-0013):** koşullar `constraints` alanında doğrusal kısıt bildirebilir (sözleşme şeması 1.1; kısıtsız sözleşmeler 1.0 kalır, özetleri değişmez). `method assumptions` ve `trace assumptions` dayanılan kısıtları birlikte denetler: tek değişkenliler temel kurulumda kesin, çok değişkenliler isteğe bağlı `pip install 'ykn[solver]'` (z3) ile. Çelişen kısıtlar listelenir ve inceleme ister; durum `pass` olamaz.
- **Sınırlı akıl yürütme (P2):** `ykn trace assumptions RUN OUTPUT` ve `ykn method assumptions` bir sonucun ya da yöntemlerin dayandığı koşulları kimliğe göre birleştirir; `ykn method alternatives --without` bir varsayımı bildirmeyen yolları, `ykn method compose` iki yöntemin port uyumunu verir; `ykn evidence audit` her iddia için en küçük eksik kanıt kümelerini (`obligations`) yazar. Hiçbir yanıt kanıt değildir. `--rules` ile koşullar arası gerektirme ve dışlama kuralları verilebilir: gerektirilen koşullar, çelişen dayanaklar ve bilinen denetimlerin yayılımı raporlanır.
- **Deney planlama (P4, deneysel):** `python -m ykn.experimental design plan` ikili hipotezler için beklenen bilgi kazancını (bit) tam hesaplar, kazanç/maliyet ile açgözlü plan kurar ve gereksiz tekrarları ayırır. Her önsel ve hata oranı tek tek ve ikişer ikişer oynatılarak planın duyarlılığı raporlanır; yalnızca birlikte etkili olan çiftler ayrıca listelenir. Önseller ve hata oranları kullanıcınındır.
- **Makale çıktısı (P6):** `ykn export --format paper` `paper.md` yazar: sonuç başına dayanak, varsayım tablosu, V&V matrisi ve gönderim öncesi açık maddeler.

### İlk bakış ve kurulum (13 Aralık 2026)

- **`observe_code`:** işlem başına çalışan proje işlevlerini (`executed`, eksiksizlik bayraklı), işlem dışında çalışanları (`executed_outside`), `executed_functions` ve `change_effect` ile etki kararını kaydeder (`provenance/05_tracing.md`). Küme koşu kapsamlıdır: soy kapsamlı kural `functools.cache` ile dolan önbellekte etkilenen çıktıyı etkilenmemiş sayıyordu (Uncertis E03, regresyon testi var). Önekle eşleşen modül oturumdan önce içe aktarılmışsa kayıt eksiktir. Uncertis pilotunda düzenlenen 11 işlevin hepsi çalıştığından dinamik kayıt yanlış alarmı düşürmedi.
- **`ykn scan`:** yapılandırma ve dekoratör istemeyen depo taraması
  (`ykn.catalog.survey`). Docstring ve `@source` içindeki atıfları, denklem
  izlerini, kaynakça dosyalarını (`*.bib`, `CITATION.cff`, `references.md`) ve
  kaynakçada olmayan anahtarları, testlerin durağan çağrıyla ulaştığı işlevleri,
  ad değiştirmeye kadar özdeş gövdeleri ve çok sayıda genel işlevin dayandığı
  yardımcıları listeler. Kodu içe aktarmaz, çalıştırmaz, projeye yazmaz; her
  öğe `unreviewed`. Uzun koşuda ilerleme satırları stderr'e gider (`--quiet`).
  Uncertis ağacında (1091 dosya, 9351 genel işlev) yaklaşık 50 sn.
  Bulgular depo boşluğu (kod, test) ve kaynakça boşluğu (atıf) olarak ayrılır;
  kanıt boşluğu taramada incelenmez, rapor `ykn evidence audit` komutunu gösterir.
- **`ykn memory sync`:** `drift` raporundaki `missing` not sürümlerini öneri
  kuyruğuna koyar (`--stage`); kabul `review` ile kişide kalır, `conflicting`
  sürümler kuyruğa alınmaz, `workspace_only` sürümler silinmez (ADR-0010).
- **Yerel kanıt tasdiki bağları kapsar:** HMAC iletisi kaydın `[relation,
  target]` çiftlerini de içerir; başka bir iddia için imzalanmış kanıt
  `unverified_trust` kalır.
- **Wheel iş akışı:** `.github/workflows/wheels.yml` elle tetiklenir, `ykn`
  dağıtımını ve üç platformun abi3 `ykn-workspace` wheel'ini çıktı olarak
  bırakır; yayımlamaz (ADR-0001).
- **Belge durumu:** README'deki imzasız kanıt, kurulmamış profil denetleyicisi,
  tek işletim sistemi ve katalogsuz wheel cümleleri güncel CI kanıtıyla
  değiştirildi.

### Durağan çağrı kapanışı (13 Aralık 2026, deneysel)

- **Kanıt:** `[tool.ykn] static-dependencies = true` (varsayılan `false`) konu
  sürümüne uygulamanın durağan çağrı kapanışını ekler (`ykn.catalog.calls`):
  çağrılan proje işlevlerinin, yöntemlerinin, sınıflarının ve modül düzeyindeki
  değerlerinin AST özetleri. Özel bir yardımcının düzenlenmesi çağıran
  yöntemin kanıtını bayatlatır; `x_dependency_files` çalışmaya devam eder.
  Çözülemeyen çağrılar (geri çağrı, hesaplanan `getattr`) gerekçesiyle
  denetim notlarına yazılır. Anahtarı açmak önceki bütün kanıtı bayatlatır.
- **Etki çizgesi:** `GraphBuilder.add_catalog(..., calls=...)` yardımcıları
  `implementation` düğümü yapar ve `calls` kenarıyla bağlar. Uncertis
  pilotunda yalnızca işlev adlı olaylar 17 gerçek etkilenmenin 15'ini
  yakaladı (önce 2); kalan iki kaçırma kaynak kökü dışındaki geri çağrıdır
  ([uncertis_trace.md](adoption/uncertis_trace.md)).

### Denetim düzeltmeleri (13 Aralık 2026)

Bağımsız denetimin yeniden üretilen bulguları kapatıldı; her biri testle korunuyor.

- **Sahip kararları (13 Aralık 2026):** `SE3003` `development` politikasında uyarı, `release` politikasında hata. ADR-0001, 0005, 0006 ve 0009 kabul edildi. P4.2 eşiği ADR-0012'de: kullanıcı listesi olmadan kaçırma en çok yüzde 10, yanlış alarm en çok yüzde 50, yalnız bağımsız ve önceden kaydedilmiş ölçümde; P4.2 o ölçüme kadar `pending`. E1 ön kaydı `proposed` kalır.
- **Kalan ADR'ler ve P4.2 hazırlığı:** ADR-0002, 0003, 0004, 0007 ve 0008 kabul edildi; ADR-0003'ün son adımı da uygulandı: wheel ve sdist `ykn/resources/catalog.json` taşır ve temiz kurulum denetimi onu kurulu koddan üretilenle karşılaştırır. `ykn` ve `ykn-workspace` PyPI'de kayıtlı değil (404). `benchmarks/uncertis_trace.py --edit-file` sahibin yazıp commit ettiği düzenlemeleri okur ve sonucu ADR-0012 eşikleriyle karşılaştırır; şablon `benchmarks/p42_independent_edits.template.json`.
- **Taşınabilirlik:** `loads_strict` JSON iç içeliğini `json` çalışmadan önce `MAX_JSON_DEPTH` (512) ile sınırlar ve aşımda her yorumlayıcıda `RecursionError` verir. Python 3.14 yığın sınırını C yığınından aldığı için aynı aşırı derin not başlığı GitHub'ın Linux 3.14/3.15 ve macOS 3.15 makinelerinde SE1003 yerine SE1001 alıyordu (CI koşusu 49119703125). CI'da başarısız testler artık oturum açmadan okunabilen `::error` notu olarak yazılır. Interop işi doğru paketlerle (`roc-validator`, `prov` 3.3.1) kurulur ve dışa aktarma Process Run Crate profilini grafta tanımlar.
- **Bağlam bütçesi ve E1 kuralı:** `research()` bütçe aşılınca tüm karşılaştırmayı atmak yerine isteğe bağlı alanları sabit sırayla düşürür (`docstring`, `unreviewed`, `notes`, `capabilities_limitations`, `sources`, `claims`, `equations`, `ports`); yöntem kimliği, `conditions` ve `rule` hiçbir zaman düşmez, düşenler `degraded`, `gaps` ve `coverage=partial` ile kaydedilir, asgari paket de sığmazsa eski `omitted` davranışı sürer. E1'de `focused_context.py` bütçeyi zorunlu argüman olarak alır (3200 sabiti kalktı) ve `retrieve()` aynı bütçeyi iki kola da verir. `no_signal` kuralı ön kayıttaki gibi hem doğruluk hem göreli belirteç aralığının sıfırı içermesini ve yarı genişliğinin 0,10'un altında olmasını ister (`decide`, her dal testli); ön kayıt dosyasına dokunulmadı.
- **Yerel kanıtın `release` güveni:** çekirdek `explain`, geçen kanıtı yalnızca çağıranın `trusted` listesindeyse `applicable` sayar (öncesinde hiçbiri sayılmıyordu). `Workspace.explain` bunu `YKN_ATTESTATION_KEY` ile doğrulanan HMAC'e (`ykn_workspace.attest`, ayrı alan dizgesi `ykn-native-evidence-attestation/1`) bağlar; anahtar yoksa ya da kod tutmuyorsa kanıt `unverified_trust` kalır ve `trust_reason` nedenini yazar. Rust CLI `trusted` göndermez; `ask` ve `resume` doğrulama yapmaz. Testler: `native/tests/test_attestation.py`, çekirdekte iki birim testi.
- **Güvenlik, kanıt:** `ci_attested` kayıt yalnızca `CI` ve en az 32 baytlık
  `YKN_ATTESTATION_KEY` birlikte varken yazılır ve denetçi HMAC'i doğrular
  (`SE4012`); koşu dosyasına bağlanmayan kayıt `SE4001`. `independently_reviewed`
  kayıt, inceleyeni yapılandırmada adı geçen ve üreticiden farklı bir inceleme
  belgesi ister (`SE4013`). Kod testi ve kıyaslama kaydı aralık kapsamı beyan
  edemez. Test dosyasının özeti koşu dosyasına yazılır ve değişince kanıt bayatlar.
  Çalışma ağacı okuyucusu `core.autocrlf` ve `.gitattributes` satır sonu
  dönüşümünü uygular.
- **Soy ve sertifika:** parmak izi alınamayan girdi ve kapsama yoluyla takma ad
  soyu eksik sayar (`unfingerprinted_input`, `alias`); rapor `assumptions`
  alanında saflık varsayımlarını listeler. Sertifika denetleyicisi yalnızca
  üçgen eşitsizliğini sağlayan normları kabul eder (`SE6016`), girdi hatası
  kanıtını kapsama ve `formal_proof` kaydını Lean dosyasının özetine bağlar.
  `covariance.psd` toleransı matris ölçeğine göreli ve en çok `1e-6`.
  `formal/Comparison.lean` karşılaştırma kuralını yineleme teoremine bağlar.
- **Sağlamlık:** aşırı büyük tamsayı ve eşsiz vekil kod noktası `SE1002`;
  Windows junction'ları izlenmez; CLI çıktısı her konsolda UTF-8; içe aktarma
  yan etki denetimi `sqlite3` ve `ctypes`'ı kapsar; `method find` kataloğu
  kaynaklardan yeniden üretip özetini karşılaştırır (`--no-rebuild-check`);
  ISBN-10 ve ISBN-13 aynı kitap sayılır.
- **Kullanılabilirlik:** `ykn init` ve `ykn doctor`; kopya `_scimeta.py`
  sürümü yayımlanmış shim'lerle karşılaştırılır (`known_shims.json`), tarayıcı
  shim'in kendi işlevlerini yöntem saymaz. `ykn memory drift` not dosyalarıyla
  çalışma alanını salt okuyarak karşılaştırır.
- **Rust:** çekirdek kapsam ve karar anlamı 210 ortak durumda Python
  başvurusuyla aynı (`native/tests/parity`); panic Python sınırında kod 6;
  bağlam bütçesi `ceil(bayt/4)`.
- **CI:** ruff ve mypy `benchmarks` ve `native/python` dizinlerini de kapsar;
  Python matrisi ADR-0005'e uyar (3.11–3.15, macOS); katalog özeti üç işletim
  sisteminde sabit bir ağaç için aranır; isteğe bağlı `interop` işi.
- **Deney:** E1 için ön kayıt dosyası (`proposed`, sahibi onaylamadan koşulmaz),
  düz depo kolu (`benchmarks/repository_context.py`) ve ön kayıtlı koşucu.

### Added

- `ykn memory research` ve `Workspace.research()` yöntemlerin ortak
  koşullarını tekilleştirir. Ajan aynı kayıt sürümünde yalnızca ihtiyaç
  duyduğu kanıt, denklem, deneme ve bağlantı ayrıntılarını isteyebilir.

- `ykn memory discover` ve `Workspace.discover()` yöntem sözleşmelerinden
  gerekçeli ilişki adayları çıkarıyor. `--stage` inceleme kuyruğuna sanı ekliyor.
- Lean hedefi, kaynak özetleri ve iddia sürümü birlikte denetleniyor.
  SDK, eşlemesi bağımsız incelenmemiş olumlu `formal_proof` kayıtlarını
  geliştirme politikasında da dışlıyor.
- [Uncertis karşılaştırması](research/02_experiments.md#uncertis-ajan-deneyleri)
  iki deneydeki belirteç kullanımını, yanıt doğruluğunu ve tur süresini veriyor.

- [Bağlı projeler](decisions/ADR-0011-linked-workspaces.md) açık proje seçimiyle
  sürüm sabitli bilimsel bağımlılıkları ve ters etki sorgularını destekliyor.
  Bağlamda ilişki türleri, hedefler ve proje adları var. Yerel tokenizer dosyasıyla
  gönderilecek metin sayılabiliyor.
- Rust çalışma alanı notları SDK ile doğruluyor. Lean ve çalışma raporları
  için dosya kontrolleri, Linux CI için Lean derlemesi ve karar sınaması eklendi.

- [Rust çalışma alanı](native/README.md) sürümlü SQLite kayıtlarını, içerik deposunu, inceleme kuyruğunu ve kanıt sorgularını `ykn memory` komutuna bağlar.
- [Uncertis pilotu](adoption/uncertis.md) için dış çalışma kopyası ve aktarım betikleri eklendi. `x_dependency_files` bildirilen yöntemlerin kanıt kimliği yardımcı dosyalar değişince yenilenir.

- **P6.1** H1–H4 altında sonlu çizgede hata yayılımı için Lean teoremi ve aksiyom denetimi eklendi. Python denetleyicisinin ispatı açık kaldığı için sertifika kararları değişmedi.
- **P0 ve P2** Paket işi wheel ve kaynak dağıtımını iki temiz ortama kurup kurulu kaynaklardan üretilen katalogları karşılaştırıyor (VERIFICATION V-109).
- **P2.6** Katalog için dört boyutlu ölçüm betiği ve sonuçları eklendi (VERIFICATION V-107).
- Windows'ta 100 bin karakterli test girdisine kısa bir kimlik verildi. Sembolik bağ oluşturma yetkisi test diskinde sınanıyor (V-108).

- **P7.1 olay modeli ve korumacı etki çözümlemesi** (deneysel; `ykn.experimental.events`, `graph`, `impact`; yalnızca standart kütüphane ile `_core`, `evidence`, `tracing` ve `memory` katmanlarının açık işlevleri): on iki değişiklik türü (`change_kind`) ve varsayılan etkileri (`invalidate`, `review`, `remove`, `policy`); `old` ve `new` eşitse olay etkisiz. Bağımlılık çizgesi düğüm başına `dependencies_complete`, kenar başına `certain` ve çizge için `graph_complete` taşır; `GraphBuilder` onu statik katalogdan, kanıt kayıtlarından, yürütme izinin soy raporundan ve not deposundan kurar. `analyze_impact` belirsiz kenarları izler; çizgede olmayan hedef, eksik çizge ya da eksik düğüme dayanma `unknown` verir, hiçbir zaman `unaffected` vermez. Eleme yalnızca gerekçeli `exclusions` ile ve yalnızca geliştirme profilinde yapılır; sertifikalı profil (`certified=True`) bütün elemeleri yok sayar. Destek alt katmanın `claim_status` işleviyle yeniden değerlendirilir; bağımsız kayıt iddiayı `supported` tutar; nicel sınırlı iddiada `bound_effect: unknown`.
- **P7.2 plan kurucu** (`ykn.experimental.plan`): gereksinim başına (`rerun`, `review`, `new_evidence`, `full_suite`) küme örtme; tamsayı `(human_min, cpu_ms)` maliyetleri sözlük sırasıyla; önkoşul kapanışı; `greedy`, `exact` (açgözlüyle tohumlanan dal-sınır; en çok 40 aday eylem ve 200000 arama düğümü, aşılırsa açgözlü plana döner) ve `full_suite`. Eylem listesinde tam bir `full_suite` eylemi zorunludur; desteklenemeyen gereksinimde tam takım eklenir ve gereksinim `uncovered` kalır. `assess_execution` (G7): yeşil yalnızca her gereksinimi geçen bir eylem karşıladığında; başarısız eylem `red`, gerisi `unknown`.
- **Eklenmiş hata değerlendirmesi** `ykn.experimental.faults` ve `benchmarks/revalidation_faults.py`: üç çeşitlemeli (`complete`, `flagged`, `unflagged`) sentetik dünyalar, yedi hata türü ve zararsız değişiklikler, etiketler araçtan bağımsız; tam takım, dosya düzeyi buluşsal yöntem, statik ters bağımlılık ve dinamik iz taban çizgileriyle karşılaştırma. Sertifikalı profil `complete` ve `flagged` çeşitlemelerinde 0, `unflagged` çeşitlemesinde 83 kritik sonuç kaçırdı (VERIFICATION V-101).
- **Deneysel CLI** `python -m ykn.experimental revalidate impact|plan|assess` (`--graph`, `--changed`, `--certified`, `--actions`, `--strategy`, `--mandatory-full-suite`, `--max-exact-actions`, `--outcomes`, `--json`); çıkış 0, 1 (`assess` için `red` ya da `unknown`), 2, 3. **Karar:** SDK tasarımındaki `impact --changed` biçimi `ykn` komutu olarak eklenmedi, çünkü `ykn impact <kimlik>` M1'den beri not komutudur ve kararlı CLI deneysel ad alanını içe aktaramaz; `ykn impact <kimlik>` değişmedi.
- **Şemalar** `schemas/change_events.schema.json`, `revalidation_graph.schema.json`, `impact_report.schema.json`, `revalidation_actions.schema.json`, `revalidation_plan.schema.json` (çıktı sonuçları ve değerlendirme `$defs` içinde) ve 12 örnek (7 geçerli, 5 geçersiz); **enumlar** `change_kind`, `dependency_node`, `plan_strategy`, `revalidation_verdict` veri modeline ve `ykn._core.enums`'a eklendi; `check_blueprint` bunları ve var olan `impact` enumunu şemalarla karşılaştırır.
- **Testler:** 168 yeni test (1532 → 1700): her olay türü, bilinmeyen hedef ve eksik çizge, iki profil, 300 rastgele çizgede sertifikalı `unaffected` özelliği, açgözlünün en iyi olmadığı karşı örnek, boyut ve bütçe sınırı, 150 rastgele örnekte kesin planın kaba kuvvetle eşitliği, G7 durumları, şema ve elle yazılmış doğrulayıcı uyumu, kurucular, CLI çıkış kodları ve `ykn impact` not komutunun korunması.

- **P6.2 deneysel ad alanı** `ykn.experimental` (kararlılık sözü yok; yalnızca standart kütüphane ve `ykn._core`; hiçbir katman onu içe aktarmaz, katman testine kaydedildi). Sınır üreticisi `ykn.experimental.bounds` (`prototypes/bounds.py`'den taşındı; `compute_bounds`, `check_claims`, yeni `make_certificate`): kesin `Fraction` aritmetiği, ikili kayan nokta reddi, `rational` ya da `outward` (yukarı yuvarlanan ondalık) biçimde sertifika.
- **Sertifika biçimi ve bağımsız denetleyici** `ykn.experimental.certificate` (`check_certificate`, `check_certificate_text`): şemalar `schemas/bound_certificate.schema.json` ve `schemas/certificate_report.schema.json` (sürüm `1.0`, denetleyici sürümü `1`) ve 5 örnek (2 geçerli, 3 geçersiz). Denetleyici üreticiyi içe aktarmaz (içe aktarma çizgesi testi), sınırları kendi içeriğinden kesin aritmetikle yeniden hesaplar, çizge özetini (SE-CJ1) yeniden üretir ve dört karardan birini verir: `rejected` > `unknown` > `heuristic` > `certified`. Her önkoşul (H1, her `ε_v` için H2, her `L_vu` için H3, girdi hatası, H4 dal kapsaması, yineleme ve denetleyici ispatı) raporda adıyla ve durumuyla listelenir. Belirsiz dal, dal aşımı, karar verilemeyen kapsam, bilinmeyen ya da sınırsız değer ve taşma `unknown` verir, hiçbir zaman `certified` vermez.
- **Sertifika politikası** `certified` yalnızca `proof.recurrence` ve `proof.checker` geçmiş `formal_proof` kanıtına dayanınca verilir. İki alan da varsayılan olarak `pending` değerini alır.
- **Tanılar** `SE6003`–`SE6015` veri modeline ve `ykn._core.errors`'a; **enum** `certificate_status` (`certified`, `heuristic`, `unknown`, `rejected`) veri modeline ve `ykn._core.enums`'a eklendi; `check_blueprint` onu rapor şemasıyla karşılaştırır. Komut satırı komutu eklenmedi (tasarım belgeleri tanımlamıyor).
- **Testler:** 191 yeni test (1341 → 1532; `prototypes` içindeki 19 test taşındı): tasarımın bütün olumsuz testleri ve 91 olumsuz durum (62 `rejected`, 16 `unknown`, 13 `heuristic`; her biri belirli bir `SE` koduyla), yanlış yuvarlama yönü, kapsanmayan tanım kümesi, kanıtın söz etmediği boyut, şema ihlali, bilinmeyen sürüm, kurcalanmış sayı ve özet; 400 rastgele değişiklikte istisna yok ve raporlar şemadan geçer; 25 rastgele çizgede doğru sınır kabul, düşürülen sınır reddedilir; denetleyicinin bağımsızlığı (AST içe aktarma kapanışı ve yeni yorumlayıcıda içe aktarma).

- **P5.1 dışa aktarma paketi** (`ykn.reporting`; yalnızca standart kütüphane) ve **CLI** `ykn export --format json|bibtex|markdown|prov|ro-crate --output DIZIN [--profile public|private] [--policy] [--run] [--reference | --all-references] [--generated-at] [--purpose]`: salt okunur anlık görüntüden (katalog bellekte kurulur, kanıt dizini diske yazılmaz, proje kodu çalıştırılmaz) `manifest.json` (dosya başına sha256 ve bayt, gizlilik profili, uygunluk, sınırlar, dışarıda kalanlar), `citations.json`, `methods.json`, `provenance.json`, `evidence.json` (iptal, yerine geçme ve itiraz durumuyla), `error_budget.json` (`not established`), `environment.json`, `references.bib`, `audit.md` (sekiz bölüm, HTML ve Markdown kaçışlı), `prov.jsonld` ve `ro-crate-metadata.json`. Paket önce geçici dizine yazılır, sonra yerine konur; dolu çıktı dizini, bilinmeyen biçim (`unsupported_format`) ve bilinmeyen kaynak çıkış 2 verir. Zaman `--generated-at` ya da `SOURCE_DATE_EPOCH` ile sabitlenince aynı girdi aynı baytları verir. `public` profil değer ve parametre özetlerini siler; ham değer hiç dışa aktarılmaz. `read_package` paketi yeniden okur ve sağlama toplamlarını denetler.
- **PROV ve RO-Crate eşlemesi** (`ykn.adapters.prov`, `ykn.adapters.rocrate`; `ykn` içinden içe aktarma yok): PROV-O JSON-LD (kaynak, yöntem, iddia, kanıt, denetim etkinliği, iptal `prov:wasInvalidatedBy`, yerine geçme `prov:wasRevisionOf`, koşu, işlem ve değer) ve RO-Crate 1.1 ile Process Run Crate profili (`CreateAction` başına araç, girdi ve sonuç). Dış doğrulayıcı kurulu olmadığından üç eşleme de (PROV, RO-Crate, BibTeX) `partial` etiketlenir; elle yazılmış yapısal denetimler (PROV 8, RO-Crate 9 kural) belgelerden gerekçelendirildi ve manifestte listelenir. Yeni şema `schemas/export_manifest.schema.json` dış doğrulayıcı yokken `validated` yazılmasını reddeder.
- **P5.2 soru üretimi** (`ykn.catalog.questions`) ve **CLI** `ykn method questions [ID | --operation OP] [--known DOSYA] [--require] [--limit] [--cursor]`: `conditional` adayların her bilinmeyen koşulu tek bir soru kaydı olur (`affects`, `priority`, `assessment`, `answer_type`); `known` içinde herhangi bir yanıtla bulunan koşul bir daha sorulmaz. Yanıt şeması `schemas/questions_response.schema.json`; imleç sorguya ve katalog özetine bağlı.
- **Elle yazılmış iş akışı şablonları** `src/ykn/resources/workflows/` (veri olarak; `uq.calibration_to_quantity`, `orbit.covariance_frame_propagation`), şema `schemas/workflow_template.schema.json`, elle yazılmış çizge kuralları (kapılar yalnızca kesin `semantic`, `unit`, `frame` eşleşmesiyle; değişim yalnızca açık `conversion` adımında; her girdi tam bir kez bağlı; döngüsüz) ve **CLI** `ykn workflow list|show|plan`: plan adım başına aday yöntemleri ve değerlendirme düğümlerini verir, hiçbir adımı çalıştırmaz.
- **Enumlar** `assessment`, `workflow_step`, `plan_status`, `privacy_profile`, `conformance` veri modeline ve `ykn._core.enums`'a eklendi; `check_blueprint` dördünü yeni şemalarla karşılaştırır.
- **Testler:** 82 yeni test (1259 → 1341): dışa aktarma gidiş-dönüşü (kimlikler, `"1e-12"` gibi ondalık dizgiler, iptal ve yerine geçme), düzenli ifade kullanmayan bağımsız BibTeX okuyucusuyla gidiş-dönüş, bayt belirlenimciliği, gizlilik profilleri, kurcalama tespiti, PROV ve RO-Crate yapısal kurallarının her birinin ihlal örneği, bilinen girdinin yeniden sorulmadığı (her soru için `pass`, `unknown` ve gerekçeli `not_applicable`), şablonların iki doğrulayıcıdan geçtiği ve bozuk çeşitlemelerin reddedildiği, `CITATION.cff` zorunlu anahtarları; katman testine dışa aktarma modülleri için yalnızca standart kütüphane ve ağ yasağı eklendi.

- **P4 yürütme izi** (`ykn.tracing`; yalnızca standart kütüphane ve `ykn.catalog`): isteğe bağlı, varsayılan olarak kapalı `ScientificSession` bağlam yöneticisi; değişmez `ValueHandle`; `input`, `apply`, `output`, `boundary`, `read` ve `branch` ile açık işlem kaydı. Oturum `contextvars` ile görev başına yalıtılır, başka oturumun tutamacı `SE5002` verir. Saflık katalogda `spec.capabilities.pure: true` ile bildirilir; bildirilmemiş, katalogda olmayan ya da katalogsuz işlem izi eksik kılar. Yerinde değişim sha256 parmak iziyle denetlenir; ham değer yalnızca `store_raw` ile saklanır, `sensitive` değerin özeti tutulmaz.
- **Olay şemaları** `schemas/trace_event.schema.json`, `schemas/trace_run.schema.json`, `schemas/lineage_report.schema.json` ve 10 örnek; elle yazılmış doğrulayıcılar ve çizge kuralları (sarkan kenar, çift üretim, döngü, üst işlem sırası).
- **Çıktıya özgü soy ve eksiksizlik etiketi** (`lineage_report`, `structure`): `executed` ve `output_lineage` kapsamları; `trace_complete`, `reason` ve `reasons`, bilinen ve olası kaynaklar, bilinmeyen bağımlılıklar, `SE5001` tanısı. Kaydedilmemiş Python akışı (`.value` ile okunan değer) `unrecorded_flow` ile `incomplete` olur.
- **Koşu dosyaları** `.science/runs/<run_id>.json` (atomik yazım, `.gitignore`'da; yapılandırma anahtarı `runs`) ve **CLI** `ykn trace show RUN --json`, `ykn trace lineage RUN [OUTPUT] [--scope] --json` (eksik izde çıkış 3).
- **Ölçüm betiği** `benchmarks/tracing_overhead.py` (P4.3, dört kip); bu makinedeki sonuç VERIFICATION V-83'te.
- **Testler:** 144 yeni test (1115 → 1259): kabul durumları için elle yazılmış beklenen çizgeler, şema ve doğrulayıcı uyumu, G4 sayıları, parmak izi, CLI; katman testine `tracing` için standart kütüphane, ağ ve kod çalıştırma yasağı eklendi.

- **P3 kanıt kayıtları** (`ykn.evidence.records`; yalnızca standart kütüphane): `Claim`, `Evidence`, `EvidenceEvent` ve elle yazılmış doğrulayıcılar. Yeni şemalar `schemas/claim.schema.json` ve `schemas/evidence_event.schema.json`; testte üç şema ile doğrulayıcılar 9 örnek ve 45 değişiklikte aynı kararı verir, belgelenmiş yerlerde (`re.fullmatch`, `2.0` tamsayı sayılmaz, takvim tarihi) daha katıdır. `evidence_id` ve `event_id` içerikten türetilir; `pass`, `fail` ve `inconclusive` kaydı dosya adresi ve özeti olmadan reddedilir; dosya yolu göreli kalır ve `..` içeremez.
- **Yalnızca eklemeli kanıt günlüğü** (`ykn.evidence.store`): `.science/evidence/events/EE-*.json` (olay başına bir dosya), içerik adresli `artifacts/` ve türetilmiş `index.json`. Yazım geçici dosya, `fsync` ve `os.replace` ile atomiktir; geçici ve yabancı dosyalar okunmaz; var olan dosyanın üstüne başka içerik yazılmaz (`SE4001`); adı içeriğine uymayan olay sayılmaz; durum olay sırasından bağımsızdır; dizin günlük özeti değişince yeniden kurulur. Elle yazılan kayıt her zaman `self_declared` olur.
- **Kapsam cebiri ve türetilmiş destek** (`ykn.evidence.scope`, `ykn.evidence.support`): `prototypes/scope.py` ve `prototypes/claims.py`'den taşındı. Eklenen kısıtlar: yarı açık sürüm aralığı `version_range` ve birimli aralık `quantity` (geçersiz birim `SE4008`; birim dönüşümü yok). Sürümü bilinmeyen kanıt `unknown`dır. Açık itirazı olan `pass` iddiayı `review_required` yapar. Konu sürümü (`ykn.evidence.subject`) yöntem kimliği, sözleşme `revision` değeri ve her uygulamanın AST özetinden hesaplanır; ikisinden birinin değişmesi kanıtı `stale` yapar.
- **pytest eklentisi** (`ykn.evidence.pytest_plugin`, `pytest11` giriş noktası `ykn.evidence.pytest_plugin`; kurulumsuz `-p ykn.evidence.pytest_plugin`): `ykn_claim(claim_id, kind=, scope=, oracle=)` işareti; `--ykn-evidence[=DIZIN]` ile gerçek koşudan ham çıktı dosyası (aşama sonuçları, iddia, kapsam, konu sürümü, commit, çalışma ağacı, ortam) ve onu özetiyle gösteren kayıt yazılır. Hatalı işaret test hatasıdır. `CI` ortam değişkeni doğruysa `ci_attested`, değilse `self_declared`; kayıtlar imzalanmaz. Ham dosyayla uyuşmayan kayıt (`ykn.evidence.runs.mismatch`) denetimde `SE4001` verir.
- **Kanıt denetimi** (`ykn.evidence.audit`) ve **CLI** `ykn evidence audit [--policy development|release] [--output DOSYA] [--config]`: iddialar sözleşmelerin `required_claims` alanından ve `[tool.ykn] claims` dosyalarından okunur; SDK tasarımındaki iki politika tablosu satır satır uygulanır; çıkış `2` şema hatası, `1` politika ihlali, `3` okunamayan girdi. `release` için çalışma ağacı `.git` okunarak denetlenir (`ykn.evidence.worktree`; süreç başlatılmaz; dizin v2–4, gevşek ve paketlenmiş nesneler, `.gitignore`, `info/exclude`, bağlı çalışma ağaçları; okunamayan durum `unknown` sayılır ve `release`'te hatadır).
- **Yapılandırma anahtarları** `evidence`, `claims` ve `reviewers`; **tanı kodları** `SE2007` (sürüm iddia kümesinde `review: pending`), `SE4006` (oracle sürümü), `SE4007` (iptal), `SE4008` (geçersiz birim), `SE4009` (bilinmeyen inceleyici ya da üreten), `SE4010` (olumlu ve olumsuz kanıt çatışması), `SE4011` (`release`'te temiz olmayan çalışma ağacı).
- **Testler:** `tests` altında 253 yeni test (843 → 1096; toplam 1115, `prototypes` 52 → 19): taşınan kapsam ve iddia testleri, şema ve doğrulayıcı uyumu, günlük, `git` ile kurulan örnek depolarla çalışma ağacı okuyucusu, `pytester` ile eklenti (süreç içinde ve yeni yorumlayıcıda `-p` ile), politika tablosunun her satırı iki politikada, on durumun her biri ayrı tanıyla, CLI çıkış kodları; katman testine `evidence` için ağ ve kod çalıştırma yasağı eklendi.

- **P2 yöntem sözleşmesi** (`ykn.contracts`; yalnızca standart kütüphane ve `_core`): `MethodSpec` kaydı ve elle yazılmış doğrulayıcı (`schema_problems`, `cross_field_problems`, `validate_method`). Testte `schemas/method.schema.json` ile 96 örnekte aynı karar; dört belgelenmiş yerde daha katı (`re.fullmatch`, `1.0` tamsayı sayılmaz, kayan noktalı eksen, 32 düzeyden derin gereksinim). Alanlar arası kurallar: `claim_id` yönteme ait, kimlik, sembol ve port adları tekil, aynı kaynak ve konum için ikinci bağlantı yinelenme ya da çelişki (`SE2002`), çalıştırılamaz koşul denetleyici adlandırmaz.
- **Üç değerli mantık ve denetleyici listesi** (`ykn.contracts.logic`, `ykn.contracts.checkers`): `prototypes/logic3.py`'den taşındı; `ConditionResult` gerekçesiz `not_applicable` kabul etmez. Değişmez izin listesi (`shape.compatible` ucuz, `covariance.psd` pahalı), `off`/`boundary`/`audit` kipleri; listede olmayan denetleyici sözlükten aranır ve reddedilir, koşul `unknown` kalır; sözleşme metni hiçbir zaman çalıştırılmaz. `assess` çağıranın bildirdiğini çalışan denetleyiciyle birleştirir; bildirim başarısız denetimi geçirmez.
- **Statik tarayıcı** (`ykn.catalog.scan`): `prototypes/scan.py`'den taşındı. `from ykn import ...`, `ykn.citations.scimeta` ve `[tool.ykn] decorator-modules` tanınır; `from . import _scimeta as sm`; sabit kayıt nesnesine başvuru, kayan noktalı sayı, koşullu içe aktarma ve tanım, birden çok bağlanan ad ve `typing.overload` saplamasındaki bildirim `unsupported` (`SE3002`); `__all__`, yeniden dışa aktarma kayıtları; ham metin özeti ve konum, `ctx` ve yorumdan bağımsız normalleştirilmiş AST özeti (yalnızca Python 3.13 ile koşuldu).
- **Katalog kurucu** (`ykn.catalog.build`) ve **CLI** `ykn catalog build [--root] [--output]`, `ykn catalog check [--catalog | --digest]`: dekoratör ve yan bildirim birleştirmesi, `exports` ile yeniden dışa aktarma zincirleri, sembolik bağ ve kök dışı yol `SE1003`, çakışmada (`SE3005`, `SE2002`) dosya yazılmaz; derleme zamanı yazılmaz, aynı ağaç aynı baytları verir; bayat ya da elle düzenlenmiş katalog `SE3006`, çıkış 1. Varsayılan yol `.science/catalog.json` (`.gitignore`'da), `[tool.ykn] catalog` anahtarı eklendi.
- **Keşif** (`ykn.catalog.query`) ve **CLI** `ykn method find --operation ... [--require] [--known] [--include-conditional] [--include-incompatible] [--limit] [--cursor]`, `ykn method show ID --detail ...`, `ykn method compare A B`: `find --json` yanıtı tam olarak `find_response.schema.json` biçimindedir; varsayılan yalnızca `compatible`; imleç sorguya ve katalog özetine bağlı; P3'ten önce bütün iddialar `unsupported`; bayat katalogda `catalog_stale` uyarısı.
- **M2 bağı:** `ykn show` ve `ykn search --method-id` notun `method_id` değerini katalog bulunduğunda katalogda çözer (`code_link`: `found` ya da `not_declared`, simge ve konum); katalog yoksa `pending` kalır. Çözüm CLI'dadır; `memory` hâlâ yalnızca `_core` içe aktarır.
- **Testler:** `tests` altında 230 yeni test (585 → 815; toplam 867, `prototypes` 74 → 52): taşınan mantık ve tarayıcı testleri, G2 için bütün birleşimler üzerinde özellik testleri (`match_status`, `assess`, `method find`), şema ve doğrulayıcı uyumu, kod çalıştırma yerleşikleri tuzaklanmış denetleyici testleri, Windows yolu, karışık sıra ve CRLF ile belirlenimcilik benzetimi, sembolik bağ, bayat ve elle düzenlenmiş katalog, `find_response` şemasıyla doğrulanan CLI yanıtları ve sayfalama; katman testine `contracts` ve `catalog` için ağ ve kod çalıştırma yasağı eklendi.

- **P1 dekoratörler** (`ykn.citations.scimeta`; yalnızca standart kütüphane, `ykn` içinden içe aktarma yok): `source`, `scientific_method`, `infrastructure` ve `metadata_of`. Kök paket üç dekoratörü dışa aktarır (`from ykn import source`). Dekoratör aynı nesneyi döndürür, iliştirdiği üstveri salt okunurdur (`MappingProxyType`, demet), bildirim değerleri JSON benzeri ve kayan noktasız olmalıdır (SE-CJ1). Destek matrisi: metot, `staticmethod`/`classmethod` (iki sıra), `property`, sınıf (alt sınıf miras almaz), `async` işlev ve üreteçler, `functools.partial`, çağrılabilir örnek, `__slots__` örneği (`TypeError`), `@overload` taslağı (`TypeError`), modülün yeniden yüklenmesi, eşzamanlı içe aktarma. Aynı dosya M1 kipinde `_scimeta.py` olarak kopyalanır.
- **Kaynak deposu** (`ykn.citations.store`): `[tool.ykn] references` dosyalarındaki JSON kaynak dizileri; şemanın elle yazılmış karşılığı (testte `jsonschema` ile aynı kabul ve ret; üç belgelenmiş yerde daha katı), DOI karşılaştırması önek atılarak ve büyük-küçük harfsiz; boyut, derinlik, kayıt sayısı ve sembolik bağ sınırları (SSS-SEC-004).
- **Çevrimdışı denetim** (`ykn.citations.check`) ve **CLI** `ykn check --offline [--policy] [--config] [--store]`: M0 yan bildirimlerindeki bağlantılar kaynak deposuna karşı denetlenir; isteğe bağlı olarak not deposu da. Bayraksız `ykn check` not deposu denetimi olarak kalır. Tanılar ve iki politikadaki ağırlıkları [atıf katmanı](provenance/01_citations.md) belgesinde.
- **Çevrimiçi doğrulama** (`ykn.citations.verify`, aktarım `ykn.adapters.http`) ve **CLI** `ykn refs verify --online --cache DIZIN [--max-age] [--timeout]`: Crossref, sonra DataCite; tarihli önbellek; `confirmed`, `conflict` (`SE2004`), `unresolved`, `unavailable`, DOI'siz kaynakta `skipped`. Yalnızca `https` ve iki izinli ana makine, yönlendirme denetimli, yanıt 2 MiB ile sınırlı; depo dosyaları yeniden yazılmaz.
- **Yapılandırma** (`ykn._core.config`): `pyproject.toml` içindeki `[tool.ykn]` tablosu `tomllib` ile okunur; bilinmeyen anahtar, yanlış tür ve projeden çıkan yol kullanım hatasıdır. `notes` anahtarı eklendi. Ortak tanı kaydı `ykn._core.diagnostics.Diagnostic`.
- **Tanı kodları** `SE2005` (yinelenen kaynak kaydı) ve `SE2006` (çelişen kaynak kayıtları) veri modeline ve `ykn._core.errors`'a eklendi.
- **Ölçüm betiği** `benchmarks/decorator_overhead.py` (G1): sıcak yol, dekoratör uygulama ve içe aktarma süreleri; bu makinedeki sonuç VERIFICATION V-60'ta.
- **Testler:** `tests` altında 221 yeni test (364 → 585; toplam 659, `prototypes` 84 → 74): prototipin dekoratör testleri ve destek matrisi, yapılandırma, depo şema uyumu ve tanıları, çevrimdışı denetim, sahte aktarımla doğrulama ve önbellek, sahte açıcıyla `urllib` aktarımı, CLI bütünleşmesi ve ağ, süreç ve yazma olaylarını reddeden denetim kancası altında `check --offline`; katman testine `citations` için ağ ve kod çalıştırma yasağı, kök paketin yalnızca `citations.scimeta`yı içe aktardığı denetimi eklendi.

- **M3 bağlam paketi** (`ykn.memory.bundle`; yalnızca standart kütüphane): bir hedef not için önce zorunlu dayanak (hedef ve sabitlenen sürümleriyle dayanak kapanışı, en yakın önce; her öğe `gaps` ve türetilmiş `standing` taşır), sonra sabit öncelik sırasıyla denemeler, gözlemler, açık sorular, dayananlar ve soru verilmişse tam metin aramasının adayları. Bütçe birimi tahmini belirteçtir: her öğenin kanonik JSON baytlarının `ceil(bayt/4)` değeri; bir modelin belirteç sayısı olduğu ileri sürülmez. Dayanak sığmazsa paket `partial` olur ve dışarıda kalan her öğeyi gerekçesiyle listeler. Kaynak olarak dosya özeti ve `git` çalıştırılmadan okunan HEAD commit'i (`commit_check: pending`) kaydedilir; paket dizini okumaz, aynı girdi aynı baytları verir. Kararlar [depo ve erişim](memory/03_store_and_retrieval.md) belgesine yazıldı.
- **CLI:** `ykn bundle <kimlik>[@sürüm] --budget N` (`--question`, `--candidates` 0–25, `--body`, `--store`, `--json`); `partial` paket `0` döner.
- **Şema:** `schemas/bundle.schema.json` (`ykn bundle --json` yanıtı), kabul edilen iki örnek (`complete`, `partial`) ve reddedilen bir örnek (dayanağı dışarıda kalmayan `partial`). Paket kendi elle yazılmış denetimini (`check_bundle`) kullanır; bu denetim tahminleri, toplamı, kapanış sırasını ve özeti de yeniden hesaplar. Veri modeline ve `ykn._core.enums`'a `bundle_scope` ve `bundle_role` enumları eklendi; `check_blueprint` onları şemayla karşılaştırır.
- **Testler:** 67 yeni test. Her bütçe için seçim bir başvuru modeliyle (dayanakta ön ek, isteğe bağlı bağlamda açgözlü atlama) karşılaştırılır; bütçe 0, tam dayanak bütçesi ve bir eksiği, sabitlenmiş eski sürüm, dosya yaratma sırası, dizinin kurulup silinip yeniden kurulması, okuma sırasında değişen dosyalar, sahte `.git` dizinleriyle HEAD okuma; şema ve elle yazılmış denetim örnekleri ve gerçek CLI çıktısını aynı biçimde kabul ya da reddeder; `bundle` ağ, süreç, yazma, `exec` ve `sqlite3.connect` olaylarını reddeden denetim kancası altında koşar.

- **M2 dizin ve arama** (`ykn.memory.search`, `ykn.memory.index`; yalnızca standart kütüphane): not dosyalarından yeniden kurulan SQLite dizini (`<depo>/.ykn/index.sqlite`, `.gitignore`'da) ve tam metin araması. Sözcükleme, önek eşleşmesi, tamsayı puan, sıra ve sayfalama Python'da tanımlı; SQLite yalnızca terim tablosunu saklar, FTS5 kullanılmaz. Her sorgu dosyaları yeniden özetler: dizin bayatsa `index_stale` (yoksa `index_missing`, açılamıyorsa `index_unreadable`) uyarısı verir ve yanıtı dosyalardan hesaplar. Kararlar [depo ve erişim](memory/03_store_and_retrieval.md) belgesine yazıldı.
- **CLI:** `ykn index build` ve `ykn search <metin>` (`--kind`, `--namespace`, `--method-id`, `--limit` 1–25, `--cursor`, `--index`); `--json` yanıtı sayfa sürüyorsa `truncated: true` ve depo özetine ve sorguya bağlı kararlı `next_cursor` taşır.
- **`method_id` (not tarafı):** `method` notu isteğe bağlı `method_id` taşır; dilbilgisi ve tür denetimi `SE1001`, güncel notlar arasında yinelenen `method_id` `SE1004`. `note.schema.json` güncellendi. `ykn show` bağı `code_link` (`"catalog": "pending"`) olarak verir; statik katalog (P2) yazılmadığı için kod tarafı denetlenmez.
- **Testler:** dizin silinip kurulunca bütün sorguların JSON yanıtlarının aynı kaldığı, dosyalardan hesaplanan yanıtla eşit olduğu, değişen, eklenen ya da silinen dosyanın `index_stale` verdiği, sayfaların birleşince tam listeyi verdiği ve imlecin başka sorguda ya da değişen depoda reddedildiği, sıralamanın dosya sırasından bağımsız olduğu sınanır; `search` ağ, süreç, yazma ve `exec` olaylarını reddeden denetim kancası altında koşar.

- **M1 not katmanı** (`ykn.memory`, yalnızca standart kütüphane ve `_core`): `prototypes/notes.py` pakete taşındı (`check_store`, `standing`, `footprint`, `dependents`, `attempts_for`; sorgular tek dizinlemeyle çalışan `NoteStore` üzerinden). Not dosyası ayrıştırıcısı: `<kimlik>@<sürüm>.md`, iki `---` satırı arasında JSON başlık, serbest Markdown gövde; `proposed/` ve nokta ile başlayan yollar depoya girmez; 256 KiB sınırı, sembolik bağ izlenmez. Biçim kararları [depo ve erişim](memory/03_store_and_retrieval.md) belgesine yazıldı. Her kusur dosya yolunu ve bulunabildiğinde satırı taşır.
- **CLI:** `ykn check`, `ykn show`, `ykn why`, `ykn impact`; `--store DIR` (varsayılan `notes`), insan çıktısı ve P0 zarfıyla `--json`. Çıkış kodları: kusursuz `0`, kusurlu depo, bilinmeyen kimlik ya da hatalı hedef `2`, okunamayan dosya `3`.
- **Tanı kodu `SE1004`:** notlar arası kural bozuk (tanımsız ya da kaydı olmayan sürüme dayanak, yinelenen sürüm, denemeye dayanan türetilmiş not, döngü). Tek not ve biçim kusurları `SE1001`, yinelenen anahtar `SE1002`, sınırlar `SE1003`.
- **Örnek not deposu** `examples/notes/`: README'deki i.i.d. örnek ortalama zinciri yedi dosya olarak (sentetik); `schemas/examples/notes.example.json` ile birebir aynı olduğu sınanır.
- **Testler:** prototipin 44 not testi `tests/unit/test_memory_notes.py`ye taşındı ve pakete karşı koşar; ayrıştırıcı testleri, CLI bütünleşme testleri (örnek depo ve bozuk kopyaları; ağ, süreç, yazma ve `exec`/`compile` olayını reddeden denetim kancası altında komutlar), katman testine `memory` için yalnızca `_core` içe aktarma ve kod çalıştırma ya da ağ modülü yasağı eklendi.

- **P0 paket iskeleti:** `pyproject.toml` (dağıtım `ykn`, setuptools `>=77.0.3`, `license = "BSD-3-Clause"`, `license-files`, `requires-python >=3.11`, `ykn = ykn.cli:main`, `dev` bağımlılık grubu; ruff, `mypy --strict` ve pytest ayarları), `src/ykn/__init__.py` (yan etkisiz; `__version__` kurulu üstveriden), `py.typed`, `python -m ykn`.
- **`ykn._core`** (yalnızca standart kütüphane): SE-CJ1 kanonik JSON (`prototypes/canon.py`'den taşındı; ayrıştırma ret hataları artık `SchemaError`/`SE1002`, yine `ValueError`), veri modelindeki kimlik dilbilgisi (`re.fullmatch` ile), 20 enum (`StrEnum`), tanı kodlu hata sınıfları.
- **CLI iskeleti** (`ykn.cli`): `main(argv) -> int`, `--version`, `0/1/2/3` çıkış kodları, `schema_version`, `truncated`, `next_cursor`, `warnings` alanlı JSON yanıt zarfı.
- **Testler** (`tests/`): 115 test; `_core` birim testleri veri modeli ve SDK tasarımındaki tablolarla karşılaştırır. `tests/architecture/`: AST tabanlı katman denetimi (`memory` katmanı dahil) ve soket, dosya yazımı, süreç başlatma denetim kancasıyla (PEP 578) engellenmiş alt süreçte içe aktarma testi; ikisinin de kasıtlı ihlalleri yakaladığı ayrıca sınanır.
- **CI:** her matris hücresinde düzenlenebilir kurulum, `ruff check`, `ruff format --check`, `mypy --strict src`, `pytest`, `check_blueprint`; ayrı bir iş sdist ve wheel derleyip wheel'i temiz sanal ortama kurar ve içe aktarır.
- **Ad:** depo ve ürün **YKN (You Know Nothing)** oldu ([ADR-0007](decisions/ADR-0007-product-scope.md)); README, `CITATION.cff` ve depo adresi güncellendi; `assets/banner.svg` eklendi.
- **Bellek katmanı** (`memory/`): [aksiyomatik notlar](memory/01_axiomatic_notes.md) ve altı kural (`SSS-MEM-001`–`006`), [kayıt alışkanlığı](memory/02_capture.md), [depo ve erişim](memory/03_store_and_retrieval.md), [ertelenenler](memory/04_deferred.md).
- **Not çekirdeği:** `prototypes/notes.py`, `schemas/note.schema.json` ve örnek bellek; 29 yeni test (toplam 115). Veri modeline `note_kind`, `basis` ve `standing` enumları eklendi ve denetleyiciye bağlandı.
- **Kararlar:** [ADR-0008](decisions/ADR-0008-notes-as-files.md) (notlar dosyadır), [ADR-0009](decisions/ADR-0009-python-first.md) (önce Python). Yol haritasına M0–M3 bellek fazları eklendi.
- **Lisans:** BSD-3-Clause ([LICENSE](LICENSE)); ADR-0001'in lisans kısmı karara bağlandı.
- **Depo dosyaları:** `.gitignore`, `.gitattributes`, `.editorconfig`, `requirements-dev.txt`, `CITATION.cff`.
- **CI** (`.github/workflows/ci.yml`): prototip testleri ve tutarlılık denetimi; Python 3.11–3.13, Ubuntu ve Windows.
- **Katkı belgeleri:** [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), issue ve PR şablonları.

### Changed

- Rust çekirdeğinin kapsam içermesi ve destek kararı Python başvurusuyla aynı
  ortak tabloya bağlandı (`native/tests/parity`, ADR-0009 fark testi). Kapsam
  içerme üç değerli (`true`/`false`/`unknown`), `version_range` ve `quantity`
  destekleniyor, bozuk kapsam hata veriyor. `explain` kapsam dışı kanıtı
  `out_of_scope` olarak gösteriyor; `decide` ve `evaluate` çıktısına Python'un
  sıralı açıklamalarıyla `reasons` alanı eklendi, `missing` alanı korunuyor.

- `tests/architecture/test_layers.py`: `experimental` artık `_core`, `evidence`, `tracing` ve `memory` katmanlarını içe aktarabilir; `bounds` ve `certificate` yalnızca `_core`a dayanır ve P7 modülleri onları içe aktarmaz (yeni testler). `architecture/01_repository.md`, `02_sdk_design.md`, `03_data_model.md`, `provenance/07_revalidation.md` (uygulama bölümü) ve `README.md` P7'ye göre güncellendi.

- `pyproject.toml` `testpaths` artık yalnızca `tests`; `tools/check_blueprint.py` yalnızca paket ve şemalarla karşılaştırır. `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `standards/01_python.md`, `templates/03_agent_prompts.md`, `architecture/01_repository.md`, `02_sdk_design.md`, `03_data_model.md` ve `provenance/06_quantitative.md` P6.2'ye ve `prototypes/` dizininin kaldırılmasına göre güncellendi.

- `provenance/05_tracing.md` tanı örneğinde `reason` değeri şemadaki adla `opaque_call` yapıldı (önceden `opaque_native_call`); belgeye uygulama bölümü eklendi. `architecture/01_repository.md`, `02_sdk_design.md` ve `03_data_model.md` P4'e göre güncellendi.
- `schemas/evidence.schema.json`: kapsam `$defs/scope` olarak ayrıldı; `interval` ve `points` sayıları JSON tamsayısıdır (kanonik JSON kayan nokta taşımaz); `version_range` ve `quantity` kısıtları eklendi. `evidence.not_run.example.json` örneğinin kimliği içerikten türetilen değere çevrildi; sentetik `evidence.pass.example.json` eklendi.
- `provenance/04_evidence.md`, `architecture/01_repository.md`, `02_sdk_design.md`, `03_data_model.md` ve `memory/01_axiomatic_notes.md` P3 uygulamasına göre güncellendi.

- `tools/check_blueprint.py` `check` enumunu `src/ykn/contracts/logic.py` ile karşılaştırır ve `match` enumunu da denetler.
- `ykn show` insan çıktısındaki `method_id` satırı katalog bağını gösterir (`-> simge at yol:satır` ya da `(no code catalog; link unchecked)`).
- `provenance/02_contracts.md`, `provenance/03_registry.md` (tarayıcı tablosu ve eksikler listesi kapatıldı, `[tool.scievidence]` yerine `[tool.ykn]`), `architecture/01_repository.md`, `02_sdk_design.md` ve `03_data_model.md` P2 uygulamasına göre güncellendi.

- Kök paket `ykn.__version__` değerini ilk erişimde okur (PEP 562 `__getattr__`): `importlib.metadata` içe aktarımı bu makinede `import ykn` süresinin büyük kısmıydı (VERIFICATION V-60). Kök paket artık üç dekoratörü de dışa aktarır; katman tablosunda kök `citations`ı içe aktarabilir.
- `tools/check_blueprint.py` `review` ve `relation` enumlarını artık `src/ykn/citations/scimeta.py` ile karşılaştırır.
- Not çekirdeğinde kimlik, sabitleme ve kaynak kimliği denetimi artık bütün dizgeyle eşleşir (`re.fullmatch`): prototip `re.match` ve `$` kullandığı için `"a.b\n"` gibi sonu satır sonlu değerleri kabul ediyordu; gerileme testi eklendi.
- Not çekirdeği `schemas/note.schema.json` içindeki uzunluk sınırlarını (kimlik 128, ifade 4000, `uses` 64, `gaps` 32 × 1000, `sources` 32) uygular; önceden yalnızca şema reddediyordu.
- `tools/check_blueprint.py` not enumlarını `ykn.memory`den okur; `examples/` altındaki not dosyalarını belge saymaz.
- Belgelerdeki `prototypes/notes.py` başvuruları pakete çevrildi (`memory/01`–`04`, ADR-0007, README).

- 10 Aralık 2026 tarihli ayrı bellek tasarım paketi depoya tek veri modeli üzerinden taşındı: kimlikler, enum değerleri, çıkış kodları ve ADR numaraları depodakilere bağlandı; ölçek odaklı kısımlar ertelendi.
- [README.md](README.md) depo ana sayfası olarak yeniden düzenlendi: hızlı başlangıç, çalıştırılmış örnek, depo haritası.
- `tools/check_blueprint.py` nokta ile başlayan dizinleri (`.git`, `.github`, araç önbellekleri) belge saymaz.
- `prototypes/test_prototypes.py` şema testlerinde `loads_strict`i `ykn._core.canonical`dan alır; kanonik JSON testleri `tests/unit/test_canonical.py`ye taşındı. `requirements-dev.txt` `ruff` ve `mypy` içerir.

### Removed

- `prototypes/` dizini: `bounds.py`, `conftest.py` ve `test_prototypes.py`. Son prototip testleri `tests/unit/test_bounds.py` ve `tests/unit/test_schema_examples.py`'ye taşındı (ROADMAP P6.2).
- `prototypes/scope.py` ve `prototypes/claims.py` ile prototip testlerindeki karşılık gelen 33 test: davranış ve testler pakete taşındı (ROADMAP P3.2, P3.3).
- `prototypes/logic3.py` ve `prototypes/scan.py` ile prototip testlerindeki karşılık gelen testler: davranış ve testler pakete taşındı (ROADMAP P2.2, P2.4).
- `prototypes/scimeta_shim.py` ve prototip testlerindeki dekoratör testleri: davranış ve testler pakete taşındı (ROADMAP P1.1).
- `prototypes/notes.py` ve `prototypes/test_notes.py` (M1 uyarınca, bütün testleri `tests/` altına taşındıktan sonra).
- `prototypes/canon.py` (P1.1 kabulü uyarınca, testleriyle birlikte pakete taşındıktan sonra).

### Fixed

- pytest eklentisi: `pytest11` giriş noktasının adı modül adıyla aynı (`ykn.evidence.pytest_plugin`) yapıldı. Paket kurulu olduğunda (CI) giriş noktası eklentiyi `ykn.evidence` adıyla yüklüyor, testlerdeki `-p ykn.evidence.pytest_plugin` aynı modülü ikinci kez kaydetmeye çalışıyordu; P3 commit'inde CI'daki altı test işi bu yüzden kaldı. Ad aynı olunca pytest ikinci kaydı atlar.
- `tests/unit/test_worktree.py`: değişikliği boyut ve zamanla gizlenmiş dosya testi okuyucunun Git ile birebir aynı yanıtı vermesini bekliyordu; Windows CI'da Git bazen temiz dediği için zaman zaman kalıyordu. Modülün sözü yalnızca korumacı yöndür (Git değişiklik görürse okuyucu asla temiz demez); test artık bunu sınar.
- `tests/unit/test_certificate.py`: rastgele çizge testi düşürülmüş sınırı `Fraction` biçim belirteciyle (`:.6f`) yazıyordu; bu belirteç Python 3.12'den önce yoktur ve 3.11'de CI'daki 25 test kalıyordu. Değer artık altı ondalığa elle aşağı yuvarlanır.
- `tests/unit/test_worktree.py`: kip değişikliği testi Windows'ta atlanır; Windows'ta çalıştırılabilirlik biti yoktur ve git `core.filemode=false` ayarlar, okuyucu da bu ayara uyarak ağacı doğru biçimde temiz sayıyordu. `core.filemode=false` iken kip değişikliğinin yok sayıldığını sınayan bir test eklendi (POSIX).

- `citations/scimeta.py`: `reference_id`, `method_id` ve `operation` veri modelindeki desenlerle `re.fullmatch` kullanılarak denetlenir; değerler kırpılmaz (önceden boşluklu ya da desen dışı kimlik kabul ediliyordu). Desenler dosyanın tek başına kopyalanabilmesi için dosyanın içindedir; `ykn._core.identifiers.PATTERNS` ile eşitliği testle korunur.
- `citations/scimeta.py`: sınıf olmayan nesnelerin üstverisi de yalnızca nesnenin kendi `__dict__`'inden okunur; işaretlenmiş bir sınıfın örneği sınıfın üstverisini devralmaz. Regresyon testleri eklendi.

Dış kaynak kodu incelemesinin altı tespiti kaynakta doğrulandı ve her biri için önce kalan bir test yazıldı (14 yeni test, toplam 49):

- `bounds.py`: sertifikada beyan edilen sınır artık girdi katsayılarıyla aynı kurala tabidir; kayan noktalı, negatif ya da sayı olmayan beyan reddedilir.
- `scope.py`: `{"any": false}` bütün kapsamı temsil ediyordu. Biçimi bozuk kısıt artık hata verir; kısıtlar yanıt üretilmeden önce iki tarafta da doğrulanır.
- `claims.py`: boş `all_of` hiç kanıt olmadan karşılanmış sayılıyordu; boş `all_of` ve `any_of` reddedilir.
- `scan.py`: sonradan yeniden bağlanan dekoratör ve modül adlarına güvenilmez; kayıt `SE3002` ile `unsupported` olur.
- `scimeta_shim.py`: `metadata_of` derin kopya döndürür ve bildirimdeki değişebilir değerler kopyalanarak saklanır.
Üçüncü dış incelemenin not çekirdeğine ilişkin altı tespiti çalıştırılarak doğrulandı (15 yeni test, toplam 130):

- `notes.py`: sürüm artık değişmez bir kayıttır ve eski sürümler bellekte kalır. Kaydı olmayan sürüme sabitleme reddedilir; önceden güncel sürümden küçük her sayı kabul ediliyordu.
- `notes.py`: `footprint` ve `standing` sabitlenen sürümün kaydını izler; önceden eski sürüme sabitlenmiş dayanak için güncel kayıt okunuyordu.
- `notes.py`: `result`, `method`, `definition` ve `observation` bir `attempt` notuna dayanamaz; başarısız bir denemeye dayanan sonuç `grounded` çıkıyordu.
- `notes.py`: liste ya da sözlük verilen `kind`, `basis` ve `outcome` ile karışık tipli anahtarlar `TypeError` yerine kusur verir.
- `notes.py`: döngü denetimi açık yığınla yürür; `dependents` ters çizgede tek geçiş yapar (2000 notluk zincirde 20 s sürüyordu).

İkinci dış incelemenin beş tespiti çalıştırılarak doğrulandı (37 yeni test, toplam 86):

- `claims.py`: bir gereksinim düğümü tek biçim taşır; `kind` ile `all_of` birlikte yazıldığında `all_of` sessizce yok sayılıyordu.
- `scope.py`: `NaN`, sonsuz, `bool` ve iç içe değerler reddedilir; `True` artık `1` ile eşleşmez.
- `bounds.py`: eksik anahtar, sözlük olmayan düğüm ve sıfır payda `KeyError`, `AttributeError` ve `ZeroDivisionError` olarak dışarı sızıyordu; artık denetimli kusurdur.
- `scan.py`: niteliği değiştirilen ya da düz nitelik okuması dışında kullanılan modül takma adına güvenilmez.
- `scimeta_shim.py`: kod değişmedi. `_scimeta` özniteliğinin doğrudan değiştirilmesi engellenemez; güven sınırı belgelendi ([provenance/01_citations.md](provenance/01_citations.md)).

- [VERIFICATION.md](VERIFICATION.md): CI sonuçlarıyla çelişen dört satır güncellendi; ilk commit'ten beri bozuk olan V-25 satırı onarıldı.
- İlk CI koşusu kırmızıydı: `pytest` sonrasında oluşan `.pytest_cache/README.md` denetleyicide "README'de listelenmemiş belge" kusuru veriyordu.

## 0.2 (2026-12-10)

v0.1 paketinin (26 Markdown dosyası) bütünü okunarak hazırlanmıştır. v0.1'in dürüstlük ilkeleri, iki ürün ayrımı, faz sırası ve bilimsel içeriği korunmuştur.

### Added

- **Veri modeli** ([architecture/03_data_model.md](architecture/03_data_model.md)): kimlik dilbilgisi, 17 enum, durum makinesi, tanı kodları. v0.1'de bu değerler belgelere dağılmıştı.
- **JSON şemaları** (`schemas/`): yöntem, kanıt, kaynak ve keşif yanıtı; dört geçerli ve bir bilerek geçersiz örnek.
- **Çalıştırılmış belirtim** (`prototypes/`): üstveri dekoratörleri, üç değerli mantık, kapsam içerme, türetilmiş destek, kesin rasyonel sınır yayılımı ve sertifika denetimi, kanonik JSON, içe aktarmasız tarayıcı; 35 test.
- **Tutarlılık denetimi** (`tools/check_blueprint.py`).
- **Kural dizini** ([standards/00_rule_index.md](standards/00_rule_index.md)): 59 kural; düzey, denetim biçimi ve faz.
- **Altı ADR** (`decisions/`).
- **Tehdit modeli** ([architecture/04_threat_model.md](architecture/04_threat_model.md)).
- **Doğrulama defteri** ([VERIFICATION.md](VERIFICATION.md)), sözlük ([GLOSSARY.md](GLOSSARY.md)).
- Yol haritasına iş paketleri, G5 kapısı, durdurma ölçütleri ve risk tablosu.
- Kapsam cebiri ve türetilmiş destek tablosu ([provenance/04_evidence.md](provenance/04_evidence.md)).
- Hata yayılım yinelemesinin hipotezleri (H1–H4) ve ispat taslağı ([provenance/06_quantitative.md](provenance/06_quantitative.md)).
- Geçiş için sekiz adımlı ortak yordam ([adoption/01_migration.md](adoption/01_migration.md)).
- Test–iddia bildirimi biçimi ve teslim kaydı şablonu ([templates/02_records.md](templates/02_records.md)).

### Changed

- **Dil.** Belgeler tutarlı Türkçeye çevrilmiş ve telgraf biçimindeki paragraflar tam cümlelerle yazılmıştır. Ajan istemleri, alan adları ve enum değerleri İngilizce kalmıştır.
- **Tek sıralı `maturity` alanı kaldırıldı.** Yerine `lifecycle` ile türetilmiş kaynak incelemesi, doğrulama ve geçerleme durumları geldi. v0.1 bu boyutların bağımsız olduğunu söylüyor ama tek enum tanımlıyordu.
- **`verified` benzeri hiçbir alan yok.** Destek durumu her zaman türetilir.
- **Kimlikler birleştirildi.** Koşul kimlikleri `C.` ve `A.` önekini alır (v0.1'de `A.local_linearization_valid` ile `A-linearization` birlikte kullanılıyordu). İşlem adı `uq.covariance.propagate` olarak sabitlendi (v0.1'de `uq.propagate` de geçiyordu). `revision` tamsayıdır.
- **Atıf inceleme durumu.** Dekoratör örneğindeki `read`/`pending` ile inceleme bölümündeki beş değerli liste tek enumda birleşti; inceleyenin bağımsızlığı ayrı alandır.
- **Ajan keşif sorguları P5'ten P2'ye alındı**; E1 pilotu P2'nin sonuna eklendi.
- **Python matrisi** 3.11–3.13'ten 3.11–3.15'e genişletildi.
- **`pyproject.toml` şablonu**: setuptools alt sınırı `77.0.3`; `benchmark` işareti; `xfail_strict`; `twine` çıkarıldı; `jsonschema` eklendi.
- **CI şablonu**: eylem sürümleri v4/v5'ten v7'ye; ayrı temiz kurulum işi.
- **Kanonik JSON**: "JCS ya da kısıtlı kodlama" seçeneği kısıtlı profil lehine karara bağlandı (öneri).
- Güvenlik notları tehdit modelinde, kayıt örnekleri `schemas/examples/` altında toplandı; belgelerdeki yinelenen örnekler kaldırıldı.

### Fixed

- **noWorkflow makalesinin yılı.** v0.1 "2026" yazıyordu; Crossref kaydında sayı tarihi 2027-04'tür ([REFERENCES.md](REFERENCES.md)).
- **G5 kapısı** v0.1'de tanımlı değildi.
- **Standart–SDK bağımsızlığı çelişkisi.** v0.1 hem çalışma zamanı bağımlılığı gerekmediğini söylüyor hem dekoratörleri SDK'dan içe aktarıyordu; üç kiple çözüldü.

### Doğrulanmadan aktarılanlar

Hedef kütüphanelerin (Kozmos, Uncertis, RPL, Toporlogy) betimlemeleri, ilgili çalışmaların "katkı" özetleri ve dört kaynağın bibliyografik kaydı v0.1'den olduğu gibi alınmıştır. Ayrıntı: [VERIFICATION.md](VERIFICATION.md).

## 0.1 (2026-12-10)

İlk tasarım paketi.
