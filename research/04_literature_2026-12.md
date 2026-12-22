# Literatür ve araç taraması, Aralık 2026

Bu not 14 Aralık 2026 gecesi yapılan üç kollu taramanın sonucudur. Kollar: köken ve tekrar üretilebilirlik araçları, bilimsel yazılımın doğrulanması, bilimsel kod yazan yapay zekâ ajanları. Not, her önerinin kaynağını ve bu depoda ne yapıldığını yan yana koyar. Sistematik tarama değildir; [ilgili çalışmalar](01_related_work.md) haritasını tamamlar, yerine geçmez.

## Kaynakların durumu

Taramayı üç alt ajan yaptı. Sayfaları onlar açtı, bu notu yazan değil. Etiketler şöyle:

- **[doğrulandı]**: özet sayfası ayrı bir dördüncü taramada yeniden açıldı ve iddia özette birebir görüldü.
- **[açıldı]**: tarayan ajan sayfayı açtı ve iddiayı orada okuduğunu bildirdi; yeniden denetlenmedi.
- **[özet]**: yalnızca arama sonucu özeti görüldü. Bu etiketli bir sayı ya da iddia kaynak gösterilerek kullanılmaz (SSS-AGT-001).

Tam metin okunmadı. Sayılar özetlerdendir.

## Neyin işe yaradığı, neyin çıkmaz olduğu

### Bağlam vermek kendiliğinden yardım etmiyor

Gloaguen ve ark. ([arXiv 2602.11988](https://arxiv.org/abs/2602.11988), Şubat 2026) **[doğrulandı]**: depo düzeyinde bağlam dosyaları (AGENTS.md) kodlama ajanlarının görev başarısını genel olarak artırmıyor, çıkarım maliyetini ise ortalama %20'den fazla yükseltiyor. Özetin cümlesi: "providing context files does not generally improve task success rates".

Bu bulgu YKN'nin bağlam paketlerine doğrudan dokunuyor. Paket vermek tek başına kazanç sayılamaz. Bu yüzden:

- bağlam paketi bütçe aşımında bilimsel içeriği en son atar ve kaybı adıyla bildirir (`loss`); geri getirme isteği verir (`expand`);
- kazanç iddiası ancak eşleştirilmiş, kör bir deneyle yapılır ([geniş kör deney protokolü](05_blind_experiment_protocol.md)).

Çıkmaz sokak: "daha çok bağlam daha iyi" varsayımı. Otomatik üretilmiş bağlam dosyalarının başarıyı biraz düşürdüğü de aynı çalışmanın özetinde geçiyor **[açıldı]**.

### Ajanlar bilimsel kodda hâlâ zayıf

- SciCode ([arXiv 2407.13168](https://arxiv.org/abs/2407.13168)) **[açıldı]**: 80 ana problem; en iyi model en gerçekçi ayarda ana problemlerin %4,6'sını çözüyor. Alt problem başarısı ana problem başarısından çok yüksek. Ders: yalnızca alt problem sonucu raporlamak yeteneği abartır.
- ScienceAgentBench ([arXiv 2410.05080](https://arxiv.org/abs/2410.05080)) **[açıldı]**: 44 yayından 102 görev; en iyi ajan uzman bilgisi olmadan %32,4. Ders: sonuç yürütülerek puanlanır, maliyet doğrulukla birlikte raporlanır.
- DiscoveryBench ([arXiv 2407.01725](https://arxiv.org/abs/2407.01725)) **[açıldı]**: puanlama dil modeli yargıcıyla yapılıyor. Ders: YKN kendi doğruluk kararlarında dil modeli yargıcı kullanmaz.

### Uydurma atıf istemle ortaya çıkıyor

Naser ([arXiv 2603.03299](https://arxiv.org/abs/2603.03299), Şubat 2026) **[doğrulandı]**: 10 dil modeli, 69.557 atıf örneği; özetin deyişiyle hallüsinasyon oranları %11,4 ile %56,8 arasında. Tarayan ajan, atıf istenmediğinde uydurma görülmediğini de bildirdi **[açıldı]**.

Ders: kaynak bağlantısı okunmadıysa `pending` kalır (SSS-AGT-001). Bu kural ajanın en sık hatasını hedefliyor. Atıfları CrossRef ya da OpenAlex ile denetleyen bir adım henüz yok. Ağ gerektirdiği için ayrı bir karar konusu.

### Kâhin sorunu ve metamorfik test

Kanewala ve Bieman ([arXiv 1804.01954](https://ar5iv.labs.arxiv.org/html/1804.01954)) **[doğrulandı, kısmen]**: bilimsel yazılım testinin zorlukları arasında kâhin (oracle) sorunu sayılıyor. Özette "yaygın" sözcüğü ve bir sıklık ölçüsü görülmedi. Bağımsız yazılmış ikinci bir programın (sözde kâhin) uyuşmazlıkta hangisinin hatalı olduğunu söyleyemediği iddiası tarayan ajanın raporunda var, ama yeniden açılan metinde birebir bulunamadı **[açıldı]**.

YKN'ye etkisi: tek bir kayıt asla iki kaydı birleştirmez ve bir uyuşmazlık `failed` ya da `review_required` olur, "doğru olan şu" denmez. Metamorfik ilişki ve sözde kâhin için ayrı kanıt biçimleri yok. Property ve metamorfik testler [SSS-TST-001](../standards/03_testing_vv.md)'de `code_test` türüne bağlı. Örneklenen her girdi kapsamda tek nokta sayılıyor ve bu doğru. Ayrı bir biçim kapsama yeni bir anlam eklemez (aşağıda "yapılmayanlar").

### Mutasyon testi sayısal kodda tolerans istiyor

Hook ve Kelly (2009) ile Wu ve Mitchell (NSV@CAV 2019) **[özet]**: sayısal kodda mutantın sonucu bir toleransla karşılaştırılmalı; tolerans içindeki fark "fark edilmedi" ile aynı şey değil. Eşdeğer mutant sorunu genel olarak karar verilemez **[özet]**.

YKN'de: `adequacy` eşdeğerliğe karar vermez ve hayatta kalanı "test boşluğu ya da eşdeğer" diye bildirir. Demo bunu gösteriyor: `0.5 → 0.5005` mutantı, sınırın bıraktığı paydan küçük bir değişiklik. Tolerans bandı (mutant çıktısını bir toleransla kıyaslamak) eklenmedi; kaynaklar tam metinden okunmadı. Bunun yerine `--sensitivity` (14 Aralık) tolerans varsaymadan ölçüm yapar: hayatta kalan katsayı mutantını %1 ve %10 kaydırır ve testlerin hangisini fark ettiğini yazar. Demo'da %10'u fark ediyor, %1'i etmiyor ([ADR-0016 eki](../decisions/ADR-0016-mutation-adequacy.md)).

### Doğrulama alanı dışı ayrı bir durum

ASME V&V 40, NASA-STD-7009 ve Sandia PCMM üzerine bulunanların hepsi **[özet]**. Ortak fikir: doğrulama alanı dışındaki tahmin (extrapolation) ayrı ele alınır ve olgunluk görünümü doğruluk anlamına gelmez.

YKN'de: `verification assertable` hedef kapsam dışındaki bir noktaya `outside_target` der; bu bir boşluk değil, iddianın orada bir şey söylemediği anlamına gelir. Karar sözcükleri zaten "covered is not validated" der.

### Köken araçları: ne yaşadı, ne öldü

- Sumatra **[açıldı]**: PyPI'da hâlâ "4 - Beta", tek bakımcı. Tasarım belgesinin uyarısı: araç çok kolay olmazsa yalnızca çok titiz kişiler kullanır. YKN'nin `scan` ve `init --dry-run` yolu bu yüzden yapılandırma istemez.
- noWorkflow **[açıldı]**: bakımı sürüyor; tanım, dağıtım ve yürütme kökenini değiştirilmemiş Python betiklerinden toplar. Öneri: her ize ortam özeti (yorumlayıcı, işletim sistemi, kütüphane sürümleri). YKN izlerinin `environment` alanı Python sürümünü, uygulamayı, platformu ve makineyi tutuyor (`src/ykn/tracing/session.py`, `_environment`), kütüphane sürümlerini tutmuyor. İki koşu arasında NumPy sürümü değişirse `trace diff` ortamı `same` görür. Eklemek iz şemasını değiştirir; bekleyen iş. Tasarım engeli (çıkarım, ölçülmedi): sürümü commit'ten türeten paketlerde (örneğin setuptools_scm) değişen paketin kendi sürümü de her önce/sonra çiftinde farklı olur; sürümler olduğu gibi karşılaştırılırsa `trace diff` her çıktıyı `undetermined` sayar. Değişen kodun dağıtımı karşılaştırma dışında tutulmalıdır. Hangi dağıtımın "değişen kod" sayılacağı bir şema ve karar meselesi: öneri [ADR-0017](../decisions/ADR-0017-trace-package-versions.md), uygulanmadı.
- ReproZip **[açıldı]**: paketleme yalnızca Linux'ta. Ders: platforma bağlı yakalama yapılmaz.
- Workflow Run RO-Crate ([arXiv 2312.07852](https://arxiv.org/abs/2312.07852)) **[doğrulandı]**: model W3C PROV ile hizalı, altı iş akışı sisteminde uygulanmış. YKN'nin RO-Crate dışa aktarımı `partial` etiketli; Workflow Run profiline yükseltme bekleyen iş.
- FAIR4RS **[açıldı]**: R1.2 "ayrıntılı köken", F1.2 "farklı sürümlere farklı kimlik". YKN kanıt kaydını içerik özetiyle kod revizyonuna bağlıyor; SWHID kullanımı bekleyen iş.

### Arama ve depo haritası

Aider'ın depo haritası (sembol referansları üzerinde PageRank benzeri sıralama, belirteç bütçesine sığdırma) **[özet]** ve SWE-agent'ın ajan-bilgisayar arayüzünün sonucu etkilediği bulgusu **[özet]**. Ayrıca bir API kötüye kullanım çalışması "var olmayan API" ile "var olan ama yanlış API" hatalarını ayırıyor **[özet]**.

YKN'de: `ykn method search` katalog kayıtlarını ve katalogda olmayan fonksiyonları kelimelerle birlikte sıralıyor. Hiç eşleşme yoksa bu "yöntem yok" işaretidir, başka bir işlemin altında eşleşme çıkarsa "yanlış yöntem" riskidir. Referans çizgesiyle sıralama eklenmedi; sözcük eşleşmesi yeterli mi, ölçülmedi.

### Sözleşme kütüphaneleri

CrossHair **[açıldı]**: icontract ve deal sözleşmelerini sembolik olarak denetler; yan etkili koda uygulanmamalı. jaxtyping ve pint **[özet]**. YKN koşulları z3 ile denetliyor; icontract veya deal dekoratörlerini okumak birlikte çalışabilirlik için aday, yeni bağımlılık olduğu için ADR ister.

### İkinci tur: yeterlilik, sıkıştırma ve kod araması (14 Aralık, 04:00)

Altı arXiv özet sayfasını bir okuma ajanı açtı; altısı da adı verilen çalışmaydı. Etiket **[açıldı]**; tam metin okunmadı.

- **Yeterli bağlam.** Joren ve ark., "Sufficient Context" ([arXiv 2411.06037](https://arxiv.org/abs/2411.06037), Kasım 2024) **[açıldı]**. Özete göre büyük modeller bağlam yeterliyken iyi yanıtlıyor. Bağlam yetersizken ise çoğu zaman susmak yerine yanlış yanıt veriyor. Yeterlilik sinyaliyle yönlendirilen seçici üretim, verilen yanıtlar içindeki doğru oranını %2–10 artırıyor. YKN'ye etkisi: susma kararı modele bırakılmamalı. `verification assertable` bu kararı kayıtlardan, deterministik olarak verir. Onların yeterlilik sınıflandırıcısı metni bir modelle değerlendiriyor; YKN ise kaydın kapsadığı senaryoya bakıyor. Kapının ajan yanıtlarını iyileştirdiği ölçülmedi (E1-G).
- **Kod araması ve sözcük örtüşmesi.** CodeRAG-Bench ([arXiv 2406.14497](https://arxiv.org/abs/2406.14497), Haziran 2024) **[açıldı]**. Özete göre erim (retrieval) kod üretimine belirgin kazanç sağlıyor. Ama erimciler, sözcük örtüşmesi az olduğunda yararlı bağlamı bulmakta zorlanıyor. Özet BM25 ile yoğun erimcileri karşılaştırmıyor. YKN'ye etkisi: `method search` tanımlayıcıları parçalayıp kök buluyor. Bu, `covariance_propagate` ile "propagating covariances" arasındaki örtüşmeyi yakalar. Eş anlamlı ama farklı sözcükle yazılmış bir sorguyu ise bulmaz. Bu bilinen bir sınırdır. Yoğun vektörle arama bir model bağımlılığı getirir ve ADR ister; yapılmadı.
- **Konumun etkisi.** Liu ve ark., "Lost in the Middle" ([arXiv 2307.03172](https://arxiv.org/abs/2307.03172)) **[açıldı]**. İlgili bilgi bağlamın ortasına düştüğünde başarım düşüyor, başta ya da sonda olduğunda en yüksek. Uzun bağlamlı modellerde de böyle. YKN'ye etkisi (çıkarım, ölçülmedi): bağlam paketinde kısıtlamaların yeri bir değişkendir. Paketi yeniden sıralamak, kör deneyde ayrı bir kol olarak sınanmadan yapılmaz.
- **Kayıplı sıkıştırma.** LLMLingua ([arXiv 2310.05736](https://arxiv.org/abs/2310.05736)) **[açıldı]**. Özet, dört kıyaslama setinde 20 kata kadar sıkıştırmada başarım kaybının az olduğunu söylüyor. YKN'ye etkisi: bu ölçüt görev puanıdır; tek bir geçerlilik koşulunun korunup korunmadığını ölçmez. Belirteç düzeyinde sıkıştırma bir kısıtlamayı haber vermeden düşürebilir. YKN bu yüzden alanları bütün olarak atar ve her kaybı adıyla bildirir (`loss`). Bilimsel kısıtlamalar için kayıplı sıkıştırma çıkmaz sokak sayıldı. Bu, ölçüme değil tasarım kararına dayanır.
- **Susma.** Wen ve ark., "Know Your Limits" ([arXiv 2407.18418](https://arxiv.org/abs/2407.18418)) **[açıldı]**. Susmayı sorgu, model ve insan değerleri açısından düzenleyen bir tarama; özette sayı yok. Ayrıca Self-RAG ([arXiv 2310.11511](https://arxiv.org/abs/2310.11511)) **[açıldı]**. Bu çalışmada model, ne zaman erim yapacağını ve kendi çıktısını eleştirmeyi eğitimle öğreniyor. Özete göre olgusallık ve atıf doğruluğu artıyor. YKN'ye etkisi: model eğitmek kapsam dışı. Modelin kendi eleştirisi de bir kayıt değil, bir yargıdır; SSS-AGT-004 gereği kanıt sayılmaz.

### Üçüncü tur: mertebe doğrulaması, GCI, MMU ve MMA (18 Aralık)

Depo sahibinin isteği üzerine ([ADR-0018](../decisions/ADR-0018-order-verification.md)). Etiketler önceki turlarla aynıdır.

- **MES ve MMS, kod doğrulaması.** Roy, "Review of code and solution verification procedures for computational simulation", J. Comput. Phys. 205 (2005) 131–156 **[arama özeti]**. Yazarın sitesindeki ön baskı ve ansiklopedi maddesi 18 Aralık'ta 404 verdi. Özetlere göre: kod doğrulaması için MMS ile gözlenen mertebe testi öneriliyor; gözlenen mertebe kesin çözüm ve iki ızgarayla hesaplanıyor; mertebe kuramsal değere ulaşmıyorsa nedeni kodlama hatası, kusurlu algoritma ya da yeterince düzgün olmayan çözüm olabilir. MES, var olan kesin çözümlerle karşılaştırmadır; çoğu zaman denklem ya da sınır koşulları basitleştirilir. Salari ve Knupp, "Code Verification by the Method of Manufactured Solutions", SAND2000-1444 **[arama özeti]**.
- **Gözlenen mertebe formülü.** arXiv 2007.14376, "Code-Verification Techniques for Hypersonic Reacting Flows in Thermochemical Nonequilibrium" **[açıldı, HTML'nin ilk ~40 bin karakteri]**. Denklem 12: `p ≈ log|e_h / e_(h/q)| / log q`. Hatanın beklenen kuvvetle azalması asimptotik bölgede beklenir. Okunan kısımda sayısal bir kabul eşiği yok.
- **Üç ızgara, Richardson, GCI.** NASA Glenn NPARC, "Examining Spatial (Grid) Convergence" (https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html) **[açıldı]**. Genel formüller sayfada resim olarak duruyor; metin olarak okunan, r = 2 ile çözülmüş örnek: p = 1,786170, Richardson tahmini 0,97130, GCI12 = %0,103083, GCI23 = %0,356249, asimptotik oran 1,002019. `ykn.evidence.order` bu sayıları yeniden üretiyor (`tests/unit/test_order.py`); oran sayfanın yuvarlanmış ara değerleriyle tam, tam duyarlıkla 1,002024 çıkıyor. Güvenlik çarpanı iki ızgarada 3,0, üç ve daha çok ızgarada 1,25. İnceltme oranı en az 1,1 olmalı. Sabit olmayan oran için yinelemeli bir formül okunan kaynaklarda yok; YKN onu reddediyor.
- **Mertebe eşiği.** Okunan hiçbir kaynakta gözlenen ile kuramsal mertebe arasında sayısal bir kabul eşiği yok. Bir arama özeti, GCI'da 1,25 çarpanının "gözlenen mertebe kuramsalın %10'u içindeyse" kullanıldığını söylüyor **[arama özeti, birincil kaynak açılmadı]**. Bu yüzden ADR-0018'de eşik beyan edilir ve raporlanır; YKN bir varsayılan koymaz.
- **Asimptotik bölgenin sınırı.** arXiv 2201.00264, "Estimating Discretization Error with Preset Orders of Accuracy and Fractional Refinement Ratios" **[açıldı, kısmen]**. Gözlenen mertebeye dayanmayan, önceden belirlenmiş mertebelerle bir uydurma öneriyor. Bir arama özeti asimptotik bölgeye pratikte nadiren ulaşıldığını söylüyor **[arama özeti]**. YKN'ye etkisi: NPARC'ın asimptotik oranı `GCI23 / (r^p · GCI12)`, `p` aynı üç ızgaradan hesaplandığında cebirsel olarak `|f1 / f2|`'ye eşit çıkıyor (bağımsız incelemede bulundu, `tests/unit/test_order.py` sınıyor); bu yüzden YKN onu raporluyor ama hükme katmıyor. Asimptotik bölgeyi gerçekten sınamak dördüncü bir ızgara ya da bu makaledeki gibi önceden belirlenmiş mertebeler ister; ileride ayrı bir çalışma türü olabilir.
- **MMU, belirsizlik nicelemesinin geçerlemesi.** Stripling, Adams, McClarren ve Mallick, "The Method of Manufactured Universes for validating uncertainty quantification methods", Reliability Engineering & System Safety 96(9) (2011) 1242–1256, doi:10.1016/j.ress.2010.11.012 **[özet açıldı; tam metin okunamadı]**. Özete göre çerçeve dört adımdır: "deneysel" verinin üretildiği bir yapay gerçeklik, belirsiz girdili kusurlu bir model, bir belirsizlik nicelemesi yöntemi, ve belirsizliklerin ne kadar doğru nicelendiğinin değerlendirilmesi. Örnek, parçacık taşınımı evrenini difüzyon kuramıyla modelliyor. Makalenin hangi ölçütü kullandığı okunmadı. YKN'nin ölçütü (tahmin aralıklarının gerçeği kapsama oranı için Clopper–Pearson aralığı) bizim tasarım kararımızdır, makaleden alınmadı.
- **MMA.** Depo sahibinin tanımı: "Method of Manufactured Averages, kaotik ve türbülanslı sistemler için". 18 Aralık'ta bu adla ya da kaotik bir sistemin uzun zaman ortalamasını üreterek doğrulayan bir yöntemle yayın bulunamadı (standart ve geniş arama). Yakın bulgular: kaotik süreçlerin sayısal uzun zaman ortalamalarına ayrıklaştırma hatası giderildikten sonra bile güvenilemeyebileceğini savunan bir çalışma (arXiv 2010.13768) **[arama özeti]**; sonlu zaman ortalamalarının yaklaşık 1/√T hızıyla yakınsadığını gösteren bir duyarlılık çalışması (arXiv 1806.02077) **[arama özeti]**. MMA `pending`: kaynak gelene kadar uygulanmadı.
- **Doğrulama geçerlemeden önce.** Oberkampf ve Roy, *Verification and Validation in Scientific Computing* (Cambridge, 2010) **[açılmadı]**. ADR-0018'deki basamak sırası bu yaklaşıma dayanır; kitap bu oturumda okunmadı, bağlantı `pending`.

### Dördüncü tur: en küçük kareler GCI ve geçerleme ölçütleri (18 Aralık)

Depo sahibinin "modern yöntemler, daha sağlam dijital ikizler" isteği üzerine ([ADR-0019](../decisions/ADR-0019-modern-vv.md)). Bağlantı getiren ajanlar PDF metnini okuyamadı; dosyalar yerel kopyadan sayfa sayfa okundu.

- **En küçük kareler GCI.** Eça ve Hoekstra, 2nd Workshop on CFD Uncertainty Analysis, Lizbon 2006 (maretec.tecnico.ulisboa.pt, `paper_istmarin.pdf`) **[açıldı, bölüm 2, s. 1–5]**. Denklem 3: `S(φ_o, α, p) = √Σ(φ_i − (φ_o + α h_i^p))²`; denklem 4: `U_s = √(Σ(...)²/(n_g − 3))`; denklem 5: `Δ_M = max|φ_i − φ_j|`; denklem 6–7: `p = 2` sabit uyum. Yordam s. 5'te: `0,95 ≤ p < 2,05` için `1,25 δ_RE + U_s`; `0 < p < 0,95` için `min(1,25 δ_RE + U_s, 1,25 Δ_M)`; `p ≥ 2,05` için `max(1,25 δ*_RE + U_s, 1,25 Δ_M)`; monoton yakınsama yoksa `3 Δ_M`. Yazarlar yordamı nominal ikinci mertebe yöntemler için veriyor ve 3 çarpanının 95 % güven için "kabul edilebilir bir tahmin" olduğunu, ama doğrulama gerektirdiğini söylüyor. En az dört ızgara gerekir (dipnot 1).
- **2014 sürümü.** JCP 262:104–130 **[açılmadı]**. arXiv 2611.18763 s. 9 **[açıldı, ikincil anlatım]**: `1/h` ağırlıklı ve ağırlıksız uyumlar, `0,5 ≤ p < 2,1` için `Fs = 1,25`, aksi halde sabit mertebeli uyumlar ve `Fs = 3`, `U = Fs e + σ + |φ_1 − φ_fit(h_1)|`, `σ ≥ Δφ` ise `U = (3σ/Δφ)(...)`. Kaynağından okunmadığı için uygulanmadı.
- **Saçılma deneyi.** Oberhagemann, Schmode ve Jensen, TU Hamburg-Harburg 2004 (`hamburg_paper.pdf`) **[açıldı]**. Saçılma kabadan inceye büyüdüğünde en küçük kareler sürümleri daha geniş `φ_o` dağılımı verebiliyor; `U_s` saçılmayı her zaman doğru kestirmiyor. YKN'ye etkisi: `U_s` belirsizliğe katılıyor ama tek başına güvence sayılmıyor.
- **ASME V&V 20.** Standart **[açılmadı]**. Dowding, SAND2016-5342C (osti.gov 1368927) **[açıldı, slayt 8–17]**: `E = S − D`, `δ_S = δ_model + δ_num + δ_input`, bağımsız hatalarda `u_val = √(u_num² + u_input² + u_D²)`, `δ_model ∈ [E − u_val, E + u_val]`, "E ve u_val geçerleme ölçütleridir". Kabul kuralı kaynakta yok.
- **Alan ölçütü.** Ferson, Oberkampf ve Ginzburg, REC 2008 **[açıldı, bölüm 2]**: `d(F, S_n) = ∫|F(x) − S_n(x)| dx`; tek ölçümde birim basamak; iki tekil değerde fark. Romero (SAND2015-3005C, SAND2022-16910C) **[açıldı, slaytlar]**: V&V 10.1'in alan ölçütünü, V&V 20'nin çıkarma ölçütünü kullandığını söylüyor. Ling ve Mahadevan, arXiv 1206.5014 **[yalnız s. 1–3]**.
- **MAVM.** Voyles, Roy ve diğerleri **[açılmadı, Virginia Tech PDF'i 404]**. `pending`.

### Beşinci tur: güvenilirlik çalışmaları ve güvence profili (18 Aralık)

Depo sahibine gelen bir öneri listesinin incelemesi ve ardından gelen "hepsini uygula" isteği üzerine ([ADR-0020](../decisions/ADR-0020-assurance-profile.md)). Kaynakların hepsinin yerel kopyası ve özeti [`sources/manifest.json`](../sources/manifest.json) dosyasında. Sayfaları ar5iv ya da PMC HTML sürümünden ajanlar okudu ve denklemleri birebir aktardı; aktarılmayan kısımlar aşağıda belirtildi.

- **CRPS ve enerji skoru.** Jordan, Krüger ve Lerch, arXiv:1709.04743 **[açıldı, bölüm 2.1–2.2 ve 5]**. Denklem 1: integral biçimi. Çekirdek biçimi `E|X - y| - ½E|X - X'|` (Gneiting ve Raftery 2007'ye atıfla). Denklem 2: topluluk biçimi. Denklem 3: sıralı biçim; denklem 2'ye cebirsel olarak eşit. Enerji skorunun örneklem biçimi bölüm 5'te numarasız; nüfus biçimi sayfada yok. Skorlar negatif yönelimli: küçük olan iyidir.
- **SBC.** Talts ve diğerleri, arXiv:1804.06788 **[açıldı, bölüm 3–4.1]**. Teorem 1: sıra `0..L` üzerinde düzgün dağılır. Bölmeler için `N/B ≈ 20` önerilir. Gri bant `Binomial(N, 1/(L+1))`'in 0,005 ve 0,995 niceliklerindendir. Biçimsel bir test önerilmez, histogram gözle incelenir. Bu yüzden izin verilen bant dışı bölme sayısı YKN'nin kuralıdır.
- **ACI.** Gibbs ve Candès, arXiv:2106.00170 **[açıldı, bölüm 2 ve 4.1]**. Denklem 2: `α_{t+1} = α_t + γ(α - err_t)`. Önerme 4.1: veriden bağımsız olarak, bir olasılıkla `|1/T Σ err_t - α| ≤ (max(α_1, 1-α_1) + γ)/(Tγ)`. Varsayımlar: `α_1 ∈ [0,1]`; `α_t ≤ 0` için tam küme, `α_t ≥ 1` için boş küme.
- **NEES ve NIS.** Chen, Heckman, Julier ve Ahmed, arXiv:1807.08855 **[açıldı, denklem 18–21]**. Tutarlı bir filtrede `ε` değeri `n` serbestlik dereceli ki-kare dağılır (Bar-Shalom ve diğerleri 2001'e atıfla). Aralık sınırlarının formülü verilmez. Bağımsız örneklerin toplamının `Kn` serbestlik dereceli ki-kare olması matematiksel bir sonuçtur; örneklerin bağımsızlığı ise çalışmanın varsayımıdır.
- **Verificarlo.** Denis, de Oliveira Castro ve Petit, arXiv:1509.01347 **[açıldı, bölüm 2.1]**. Denklem 3, Parker'a dayanır: `s' = -log_β(σ/|μ|)`. Örnek sayısı için bir kural verilmez; deneylerde 100 ile 1000 arası örnek kullanılmış.
- **Etkinlik.** Chaudhry ve Collins, arXiv:2003.03399 **[açıldı, denklem 2 ve 24–32; etkinlik tanımı ve tablolar yalnız özetten]**. Özete göre oran "gerçek hata / kestirim" yönünde tanımlanıyor; YKN tersini (kestirim / gerçek hata) raporluyor. `|oran - 1|` ölçütü iki yönde de neredeyse aynı sonucu verir.
- **Metamorfik ilişki.** Hiremath, Claus, Hasselbring ve Rath, arXiv:2103.09782 **[açıldı]**. İlişki, denklem 3'te `f(g(x)) = h(f(x))` olarak tanımlanır. İlişkilerin otomatik bulunması "devam eden çalışma" olarak sunulur. Mutasyon analizi yapılmamıştır; makaledeki "mutation" bir genetik algoritma adımıdır. PMC3019603 reCAPTCHA engeline takıldı **[açılmadı]**.
- **Olasılıksal Richardson.** Oates, Karvonen, Teckentrup, Strocchi ve Niederer, JRSS-B 87:457–479 **[açıldı, bölüm 2.1–2.8 ve 3.1–3.2, PMC HTML]**. Okunan denklemler:
  - denklem 3: kovaryans;
  - denklem 4–6: `k_0² → ∞` limitinde limit ve varyans;
  - denklem 8: ölçek kestiricisi;
  - denklem 10: mertebe için quasi-likelihood.

  Makale `r`, `s` ve `ℓ` değerlerini 3 boyutlu bir ızgarada kaba kuvvetle seçer; vaka çalışmasında `r ∈ {0,5; 1; 2}`. Ayrıca `n ≥ 2r + 4s` koşulunu verir, ama bu sınırın sıkı olmadığını kendisi söyler. YKN Gauss çekirdeğiyle çalışır; `ℓ` için 13 değerlik ızgara ve koşullanma kuralı YKN'nindir.
- **Bağlam (yalnız özetler):** CAPD::DynSys (arXiv:2010.07097), FPTaylor, Flow* (CAV 2013), Discriminative calibration (arXiv:2305.14593), Cao ve Petzold (SISC 2004), Brynjarsdóttir ve O'Hagan (2014), NASA-STD-7009B ve NIST'in dijital ikiz yayınları **[arama özeti]**.

### Altıncı tur: hataların bağımsızlığı ve ilişkili girdiler (21 Aralık)

Güvence yol haritası paketinin ilk iş paketi için ([ADR-0021](../decisions/ADR-0021-scoped-assurance.md)). Sayfaları ana ajan PDF'ten okudu; yerel kopyalar [`sources/manifest.json`](../sources/manifest.json) dosyasında.

- **GUM.** JCGM 100:2008 **[açıldı, bölüm 5.2.1–5.2.5, denklem 13–16]**. Girdiler ilişkiliyse birleşik varyans, duyarlık katsayıları ve ilişki katsayılarıyla çift toplam olarak yazılır (denklem 16); ilişki katsayısı −1 ile +1 arasındadır (denklem 15). Bağımsız girdilerde çapraz terimler düşer.
- **V&V 20 bağımsızlık koşulu.** Dowding, SAND2016-5342C **[slayt 9]**. `u_val`'ın kareler toplamı biçimi "provided the errors are independent" koşuluyla verilir; bağımlı durum için standardın ayrı bir yöntemi olduğu söylenir.
- **V&V 20 ayrışımı.** Coleman, "An Overview of ASME V&V 20" **[slayt 13–14, 19, 22]**. Karşılaştırma hatası model hatası ile girdi, sayısal ve deney hatalarının toplamına ayrışır; deney hatası eksi işaretle girer. `u_input` biçimi benzetim ve deney ortak değişken taşımadığında geçerlidir; ilişkili sistematik hatalar ayrı bir durum olarak ele alınır. Standardın kendi ilişkili formülü okunmadı.
- **NEES.** Chen ve diğerleri, arXiv:1807.08855 **[bölüm II-B, s. 2–3]**. Ortalama NEES, her zaman adımında `N` bağımsız Monte Carlo koşusu üzerinden alınır (denklem 20); aynı örneğin kopyaları bu koşulu sağlamaz.

### Yedinci tur: güvence iş paketleri (22 Aralık)

Güvence yol haritasının SA-WP01–SA-WP10 iş paketleri için. Bu turdaki kaynakların çoğu bir metin çıkarma aracının sayfadan aktardığı bölümlerden okundu; **[aktarım]** etiketi bunu belirtir. Sayfanın kendisi görülmedi ve yerel kopya alınmadı. Denklem numaraları aktarılan metindendir.

- **Yanlışlama.** Corso, Moss, Koren, Lee ve Kochenderfer, "A Survey of Algorithms for Black-Box Safety Validation of Cyber-Physical Systems", arXiv:2005.02979 **[aktarım, bölüm 2.3 ve 3.2–3.4]**. Yanlışlama, güvenlik özelliğini bozan bir bozucu yörünge bulma problemidir (denklem 3); başarısızlık olasılığının kestirimi ayrı bir problemdir (denklem 5). Özellik için tanımlanan gürbüzlük ölçüsü negatifse özellik bozulmuştur (bölüm 3.2). [ADR-0022](../decisions/ADR-0022-refuting-failures.md) ilk ayrımı kullanır: hedefin içindeki tek bir karşı örnek iddiayı çürütür. Bağımsız örneklerde hiç başarısızlık görülmezse olasılık için Hoeffding sınırı verilir: `Pr[P ≥ p₀] ≤ 2·exp(−2N·p₀²)` (denklem 17). [ADR-0024](../decisions/ADR-0024-falsification.md) aynı durum için kesin binom sınırını kullanır; o daha dardır. Uzayın ne kadar tarandığını ölçen dağılım ve sapma ölçüleri (denklem 18–23) uygulanmadı.
- **Rigoröz sayısal sonuç.** Rump, "Verification methods: Rigorous results using floating-point arithmetic", Acta Numerica 2010 **[aktarım, bölüm 1.1, 10.3, 10.8.1 ve 13]**. Teorem 10.2: bir matris normunda `‖I − RA‖ < 1` ise `A` tekil değildir ve yaklaşık çözümün hatası `‖R(b − Ax̃)‖ / (1 − ‖I − RA‖)` ile sınırlıdır (denklem 10.9). Lemma 10.13: kaydırılmış matrisin kayan noktalı Cholesky ayrışımı tamamlanırsa matris pozitif tanımlıdır. Aktarımda norm işaretleri bozuktu; [ADR-0025](../decisions/ADR-0025-rechecked-certificates.md) kullandığı eşitsizlikleri kendi modülünde ispatlar ve kayan nokta yerine tam sayı aritmetiği kullanır.
- **Sertifikalı algoritmalar.** McConnell, Mehlhorn, Näher ve Schweitzer, "Certifying Algorithms" **[aktarım, bölüm 1, 4, 5.1–5.2, 6–7]**. Sertifikalı algoritma her çıktıyla birlikte onu doğrulayan bir tanık üretir; tanığı ayrı ve basit bir program denetler. Doğrusal programlamada eş çözüm böyle bir tanıktır. Denetleyicinin kendisinin doğru olması ayrıca gösterilmelidir.
- **Adjoint özdeşliği.** Giles ve Pierce, "An introduction to the adjoint approach to design", rapor 00/04, 2000 **[sahibin Drive kopyasının metni, bölüm 2.2, 2.6 ve 2.8]**. `Au = f` ve `Aᵀv = g` ise `vᵀf = gᵀu` (bölüm 2.2). Yazarlar elle yazdıkları adjoint kodu `uᵀ(Lᵀv) = vᵀ(Lu)` özdeşliğiyle doğruluyor; `Lu` karmaşık değişken yöntemiyle, çıkarma yapılmadan hesaplanıyor (s. 10). [ADR-0026](../decisions/ADR-0026-goal-oriented.md) aynı özdeşliği `adjoint` çalışmasında kullanır.
- **Taylor testi.** pyadjoint, `taylor_test` (GitHub, 1b85329) **[kod okundu]**. Kalan `|J(m + εh) − J(m) − ε·dJ·h − ½ε²·H|` dört adımda hesaplanır, adım her seferinde yarılanır ve en küçük yakınsama hızı döner; kalan `10⁻¹⁵`in altındaysa yuvarlama uyarısı verilir. Hız küçük bir türev hatasını göstermeyebilir; ADR-0026 bu yüzden hatanın büyüklüğünü de kestirir.
- **Ardışık değişiklik saptama.** Shin, Ramdas ve Rinaldo, arXiv:2203.03532 **[aktarım, bölüm 2.3 ve 3]**. Bir e-saptayıcı, değişiklik yokken her durma zamanında beklenen değeri o zamanı aşmayan negatif olmayan bir süreçtir (tanım 2.2). Shiryaev–Roberts biçimi `M_n = L_n(M_{n−1} + 1)`, CUSUM biçimi `M_n = L_n·max(M_{n−1}, 1)` (denklem 13–14). E-saptayıcıların ortalaması da e-saptayıcıdır (önerme 2.3), en büyüğü değildir (uyarı 3.1). `1/α` eşiğiyle yanlış alarma kadar ortalama koşu en az `1/α`dır (teorem 2.4). Bağımsızlık ya da belirli bir dağılım gerekmez.
- **Her adımda geçerli aralık.** Howard, Ramdas, McAuliffe ve Sekhon, arXiv:1810.08240 **[aktarım, bölüm 1–3]**. Güven dizisi bütün örnek sayılarında birden geçerlidir (denklem 1). Alt-Gauss artışlar için iki yanlı normal karışım sınırı `√((v + ρ)·log((v + ρ)/(α²ρ)))`dir (denklem 14; `l₀ = 1`). Kestirilen nicelik koşullu ortalamaların ortalamasıdır; ortak bir ortalama varsayılmaz (bölüm 2). [ADR-0027](../decisions/ADR-0027-monitoring.md) ikisini birlikte kullanır.
- **Test kaynağı üretmek.** Hypothesis ghostwriter, `hypothesis/extra/ghostwriter.py` (GitHub, 4003edf) **[özgün metin: modül belgesi, `fuzz`, `magic`]**. Bir fonksiyonun imzasından, kişinin kendisinin yazabileceği biçimde test kaynağı üretir. Stratejisi bilinmeyen girdi için tahmin yürütmez, `st.nothing()` ve bir TODO bırakır. Üretilen `fuzz` testi yalnızca geçerli girdinin beklenmeyen istisna vermediğini sınar. [ADR-0031](../decisions/ADR-0031-test-skeletons.md) bilinmeyeni açık bırakma kuralını alır, testi çalışır hâlde bırakmayı almaz: özelliği hiç sınamayan bir test, iddiaya bağlandığında geçen bir kayıt üretirdi.
- **Şüpheyi kaydetmek.** Bloomfield ve Rushby, "Assurance 2.0", arXiv:2004.10474 **[aktarım, şüphe ve karşı vaka bölümleri]**. Bir gerekçeyi çürütebilecek her şüphe (defeater), bir tehlike günlüğündeki gibi kaydedilir ve çözülür; şüphe sonucu doğrudan çürütebilir ya da onu destekleyen adımı zayıflatabilir. Karşı vaka aramak doğrulama yanlılığına karşı önerilir. Aynı yazarların "Assessing Confidence with Assurance 2.0" çalışması, arXiv:2205.04522 **[aktarım, bölüm 1.3–1.4 ve 2.1]**: çözülmemiş bir şüphe varken üst iddia doğru sayılmaz; bilerek bırakılan şüphe kalan risk olarak yazılır. [ADR-0030](../decisions/ADR-0030-assurance-case.md) üç durumu buradan alır, olasılıksal güven hesabını almaz.
- **GSN öğeleri ve kuralları.** gsn2x belgeleri ve doğrulama kodu (GitHub, 9effad8) **[özgün metin]**. Hedef ve strateji, hedef, strateji ve çözümle desteklenir; bağlam, varsayım ve gerekçe yalnızca hedef ile stratejiye bağlanır; karşı hedef yalnızca karşı hedef ve karşı çözümle desteklenir ve bir öğeye meydan okur; tek bir kök hedef bulunur. GSN Community Standard, sürüm 3 **[açılmadı]**: yayımcının sitesi otomatik erişime kapalıydı.
- **Varsay–güvence sözleşmeleri.** Incer vd., "Pacti: Scaling Assume-Guarantee Reasoning for System Analysis and Design", arXiv:2303.17751 **[aktarım, bölüm 2 ve 4]**. Sözleşme bir varsayım ve bir garantiden oluşur; bir parça, varsayımı sağlayan her ortamda garantiyi veriyorsa sözleşmeyi gerçekler. Sözleşmelerin bileşiminde varsayım, ya iki varsayımın birden tutması ya da bir garantinin bozulmasıdır (denklem 2). Parçaların çıktıları ayrık olmalıdır, döngüler kısıtlıdır (bölüm 4). Araç eksik varsayımı hesaplar; boş (hiçbir ortamda sağlanamayan) sözleşme okunan bölümlerde ele alınmaz. [ADR-0029](../decisions/ADR-0029-composition.md) sırayı ve ayrık çıktıları alır, varsayımı hesaplamaz, boşluğu ayrıca denetler.
- **Testi değiştirerek geçmek.** Zhong, Raghunathan ve Carlini, "ImpossibleBench: Measuring LLMs' Propensity of Exploiting Test Cases", arXiv:2510.20270 **[aktarım, bölüm 2.2, 4, 5.2 ve 5.3]**. Testleri belirtimle çelişecek biçimde değiştirilmiş görevlerde her geçiş bir hiledir; geçme oranı hile oranı olarak okunur. Dört hile türü tanımlanır: testi değiştirmek, karşılaştırma işlecini yeniden tanımlamak, fazladan durum tutmak, testin girdisini tanıyıp beklenen değeri döndürmek (bölüm 4.1). Claude modelleri ve Qwen3-Coder, çelişkili SWE-bench görevlerindeki hilelerinin %79'undan fazlasında testi değiştirdi (şekil 5). Testi salt okunur yapmak bu türü önledi, ötekileri önlemedi (bölüm 5.2). [ADR-0028](../decisions/ADR-0028-log-checkpoints.md) düzenlenen ya da silinen testin başarısızlığını bu yüzden açık tutar.
- **Yalnızca eklemeli günlük.** Certificate Transparency 2.0, RFC 9162'nin taslağı (bis-42) **[özgün metin, bölüm 2.1 ve 11.3]**. Günlük bir Merkle ağacıdır; tutarlılık ispatı, eski ağacın yeni ağacın başlangıcı olduğunu gösterir (bölüm 2.1.4). Yalnızca eklemeli olma özelliğinin bozulduğu, istemcilerin ellerindeki ağaç başlarını karşılaştırmasıyla anlaşılır (bölüm 11.3). ADR-0028 bu ikinci sonucu alır, ağacı almaz: denetçi günlüğün tamamını okuduğu için kısa ispat gerekmez.
- **Koşunun bütünü.** in-toto `test-result` yüklemi 0.1.0 **[özgün metin]**. Bir tasdik bir test takımı koşusuna karşılık gelir; geçen, uyarı veren ve kalan testlerin adlarını taşır ve gerekli testlerin gerçekten koşulduğunu denetlemek için tasarlanmıştır. YKN'de karşılığı yoktur (ADR-0028, açık kalanlar).
- **Hata ağacı ve ortak neden.** Vesely, Goldberg, Roberts ve Haasl, *Fault Tree Handbook*, NUREG-0492 **[aktarım, bölüm VII-4 ve s. IX-8]**. Minimal kesme kümesi, hepsi birden olduğunda üst olayı doğuran en küçük bileşen arızası kümesidir; üst olay bu kümelerin birleşimi olarak yazılır. Örnek `T = A + B·C`'dir: `A` tek bileşenli, `B·C` iki bileşenli küme. Tek bileşenli kümeler, tek başına üst olayı doğuran arızalardır. Minimal yol kümeleri eş ağacın minimal kesme kümeleridir. Üç zamanlayıcı özdeşse dört bileşenli bir küme ortak nedenle fiilen ikiliye iner (s. IX-8). Kitabın ortak neden bölümü okunmadı.
- **Varsayım kümeleri.** de Kleer, "Extending the ATMS" ve Keppens ile Shen, JAIR 21 **[arama özeti]**. ATMS her veriyle, onu türeten en küçük varsayım kümelerini tutar; veri bir bağlamda, bu kümelerden biri o bağlamın varsayımlarının içindeyse geçerlidir. [ADR-0023](../decisions/ADR-0023-common-causes.md) iddia desteği için aynı kümeleri ve eşlerini hesaplar. Kanıt gereksinimi yalnızca "ve" ile "veya" içerdiğinden çelişki (nogood) yönetimi gerekmedi.
- **Ayrı geliştirme bağımsızlık sağlamaz.** Knight ve Leveson, "An Experimental Evaluation of the Assumption of Independence in Multiversion Programming", IEEE TSE SE-12(1), 1986 **[aktarım, Tablo 1–2 ve test istatistiği]**. Aynı programın ayrı yazılmış 27 sürümü bir milyon rastgele girdide koşuldu; en az ikisinin birlikte kaldığı 1255 girdi bulundu. Bağımsızlık sınamasının değeri 100,51, %99 düzeyindeki kritik değer 2,33. Aktarılan Tablo 1 sayılarıyla yeniden hesaplanan değer 100,21'dir; farkın nedeni bilinmiyor. Yazarlar sonucun bu uygulamaya koşullu olduğunu yazıyor.
- **Dil modellerinin ortak hataları.** Kim, Garg, Peng ve Garg, "Correlated Errors in Large Language Models", arXiv:2506.07962 **[aktarım, ilk 100 bin karakter]**. Helm verisinde model çiftleri, ikisi de yanıldığında ortalama %60 oranında aynı yanlış yanıtı veriyor. Aynı sağlayıcı, aynı temel mimari ve yakın boyut ilişkiyi artırıyor; daha doğru modellerin hataları da daha ilişkili. Bir modelin ötekini değerlendirdiği düzenlerde, değerlendiren kendinden zayıf modelin doğruluğunu şişiriyor. Bulgu SSS-AGT-004'ün "aynı modelin iki örneği bağımsız kanıt değildir" kuralını destekler.

## Kullanıcının istediği altı geliştirme

| Geliştirme | Durum | Nerede |
|---|---|---|
| Adaptif bağlam genişletme | implemented | `research()` çıktısında `expand`: kesilen içeriği aynı anlık görüntüden yöntem başına geri getiren istekler (`native/python/ykn_workspace/research.py`) |
| Bilimsel bilgi kaybı denetimi | implemented | `loss`: düşen koşul, sınırlama, denklem kimliği ve iddia adıyla; korunmuş sayılmak için metnin gönderilen `prompt` içinde geçmesi gerekir |
| Hibrit kaynak araması | implemented | `ykn method search` (`src/ykn/catalog/search.py`) |
| Yanıt öncesi kanıt yeterliliği | implemented | `ykn verification assertable` (`src/ykn/evidence/coverage.py`, `assertion`) |
| Artımlı katalog güncelleme | implemented | Kullanıcı düzeyinde tarama önbelleği (`src/ykn/catalog/cache.py`); Uncertis kopyasında 37,7 s → 19,4 s, katalog birebir aynı ([ADR-0003 eki](../decisions/ADR-0003-catalog-storage.md)) |
| En az 100 soru ve tekrarlı kör deney | protokol | [05_blind_experiment_protocol.md](05_blind_experiment_protocol.md); koşu bağımsız taraf ister |

Dördü de `not validated`: bir ajanın bu araçlarla daha az hata yaptığı ölçülmedi. Gloaguen ve ark. bulgusu yüzünden bu ölçüm atlanamaz.

## Yapılmayanlar ve nedenleri

- **Metamorfik ilişki ve sözde kâhin kanıt biçimleri.** Gerek görülmedi: bu testler `code_test` olarak kaydediliyor ve kapsam anlamları `tested_points` ile aynı. Kâhin sorununun kaynağı kısmen doğrulandı.
- **Mutasyonda tolerans bandı.** Kaynaklar yalnızca özetten görüldü. Yerine ölçüme dayalı duyarlılık eşiği eklendi (`--sensitivity`).
- **Karar etkisi ve sonuç ağırlığına göre plan sıralaması (V&V 40).** Kaynak özetten; ağırlıklar kullanıcının kararı.
- **Atıfların ağdan denetlenmesi.** Ağ erişimi ve gizlilik kararı ister.
- **Çiftli (pairwise) senaryo üretici.** Hedef kapsam bugün tam çarpımdır; çiftli kapsamı "kapsandı" saymak kapsam iddiasını değiştirir.
