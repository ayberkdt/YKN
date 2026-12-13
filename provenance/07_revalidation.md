# Kanıtın geçersizleşmesi ve yeniden doğrulama

Kanıt bir sürüm ve kapsam için üretilir; kaynak, kod, bağımlılık ya da veri değişince bir kısmı geçerliliğini yitirir. Bu belge değişikliğin hangi iddia ve sonuçları etkilediğini korumacı biçimde bulmayı ve eksilen kanıtı en düşük maliyetle yeniden üretmeyi planlamayı tanımlar. Planlama kısmı araştırma kapsamındadır (P7).

## Değişiklik olayları

| Olay | Varsayılan etki |
|---|---|
| Uygulama kodu değişti | O uygulamaya ait kanıt `stale`; aktarım gerekçesi onaylanırsa geri kazanılır |
| Bağımlılık ya da arka uç sürümü değişti | Yöntem kaynağı değişmese de sayısal kanıt `stale` |
| Kaynak düzeltildi ya da geri çekildi | Bağlı iddialar `review_required`; matematiksel yanlışlık anlamına gelmez |
| Denklem düzeltildi | Denklem-kod incelemesi geçersiz; bağlı iddialar `review_required` |
| Veri kümesi ya da kalibrasyon değişti | O veriye dayanan geçerleme kanıtı `stale` |
| İspatın varsayımı değişti | İspat kanıtı yeni önerme için geçersiz |
| Kanıt dosyası bozuldu | Kayıt sayılmaz (`SE4001`) |
| Politika sürümü değişti | Bütün iddialar yeni politikayla yeniden değerlendirilir |

Her olay eski ve yeni sürümü, türü, etkilenen kapsamı ve gerekçeyi taşır.

## Korumacı etki algoritması

1. Etkilenen varlıktan iddialara, uygulamalara, koşulara ve çıktılara giden ters kenarlar kurulur. Bilinmeyen ya da dinamik bağımlılık daha geniş geçersiz kılmaya yol açar.
2. Erişilebilen aday sonuçlar toplanır. Bir aday yalnızca kapsam ayrıklığı ya da bağımlılığın ilgisizliği gerekçelendirilirse elenir. Gözlenen çizge tek başına yetmez: değişiklik dallanmayı değiştirebilir.
3. İddiaların kanıt gereksinimleri yeni uygulanabilirlik altında yeniden değerlendirilir. Çelişen bulgular korunur. Bağımsız bir alternatif kanıt iddiayı destekli tutabilir; nedeni kaydedilir.
4. Nicel sınırı olan değişiklikte yeni QoI sınırı yalnızca geçerli yeni sertifikayla hesaplanır. Sınır yoksa etki `unknown`dur, sıfır değildir.
5. Her sonuç için durum ve gerekçe üretilir: `unaffected`, `supported`, `stale_evidence`, `review_required`, `unsupported`, `violated`, `unknown`. Eski sonuç tarihsel kayıt olarak kalır; üzerine yazılmaz.

Yeşil durum, bir iddianın belirli bir politika ve kapsam altındaki durumudur; gelecekteki bütün kullanımları kapsamaz. Kod değiştikten sonra eski iz yalnızca eski koşunun soyunu verir; yeni koşu yeni iz ister. Aday kümesi üst yaklaşıklık olabilir: gereksiz yeniden koşu, kaçırılmış bir etkiden daha az zararlıdır.

## Örnek

Yerçekimi düzeltmesi `M` yöntemini değiştirir. Son konum ve yayılmış kovaryans `M`ye bağlıdır; bağımsız bir modelden hesaplanan başlangıç enerjisi bağlı değildir. İlk ikisi `stale_evidence` olur. Üçüncüsü yalnızca çizge eksiksizse ve girdisi ile kaynağı bağımsızsa `unaffected` sayılır.

Eski geçerleme `M`ye dayanıyorsa ve yeni `M2` için bağımsız kanıt varsa, iddianın aktarımı açık bir eşdeğerlik kapsamı ister; kendiliğinden olmaz. İvmedeki değişimin sayısal sınırı QoI etkisine ancak geçerli bir dinamik duyarlılık ya da kapsama kanıtıyla çevrilir; kaynak düzeltmesinin kendisi büyüklük taşımaz.

## Yeniden doğrulama planı

Gereksinim kümesi `R`, eylem kümesi `J` (test takımı, bağımsız inceleme, yeni sertifikalı sınır), tahmini maliyetler `c_j` ve kapsama matrisi `A_rj` verilsin. `A_rj = 1`, `j` eyleminin `r` gereksinimi için kanıt üretebileceğini gösterir; geçeceğini göstermez.

$$\min \sum_j c_j z_j \quad \text{öyle ki} \quad \sum_j A_{rj} z_j \ge 1 \;\; \forall r \in R, \qquad z_j \le z_k \;\; (j,\ k\text{'yi gerektirir}), \qquad z_j \in \{0,1\}.$$

`any_of` gereksinimleri Boole kısıtlarıyla yazılır. Maliyet CPU süresi, duvar saati ve insan emeğini içerir; ortak birime çevrilemeyen ölçütler ayrı raporlanır. `B_Q ≤ τ_Q` gibi bir hedef kısıtı yalnızca geçerli sertifikalı sınır varsa eklenir: test koşturmak bir sınırı daraltmaz.

Plan bir adaydır. Yalnızca yetkilendirilmiş eylemler koşar, sonuçlar geldikten sonra kanıt yeniden değerlendirilir; bir eylem başarısız olursa plan yeniden kurulur ya da durum `unknown` raporlanır. Küme örtme problemi genel hâlinde NP-zordur; taban çizgisi açgözlü seçimdir, küçük örnekler tamsayılı programlamayla kesin çözülür. Bağımlılık çizgesinin eksiksizliği bilinmiyorsa tam takım ya da elle inceleme gerekir. Sürüm için zorunlu tam testler hiçbir planla atlanamaz ([SSS-REL-003](../standards/04_release_security.md)).

## Uygulama (P7, deneysel)

`ykn.experimental` altındaki `events`, `graph`, `impact`, `plan`, `faults` ve `cli` modülleri bu belgeyi uygular. Kararlılık sözü yoktur; modüller yalnızca standart kütüphaneyi, `_core`, `evidence`, `tracing` ve `memory` katmanlarının açık işlevlerini kullanır ve hiçbir katman onları içe aktarmaz. P6.2'nin `bounds` ve `certificate` modülleri bu modülleri içe aktarmaz.

- **Olaylar** ([`change_events`](../schemas/change_events.schema.json)): `change_kind` enumunun on iki türü yukarıdaki tablonun satırlarıdır; sözleşme değişikliği (`contract_changed`), not düzeltmesi (`note_revised`) ve kanıt iptali (`evidence_revoked`) eklendi. Her tür bir çizge düğümü türünü hedefler (politika değişikliği hiçbirini) ve varsayılan bir etki taşır: `invalidate` (kanıt `stale`), `review`, `remove` (kayıt sayılmaz) ya da `policy`. `old` ve `new` ikisi de verilip eşitse olay etkisizdir (yorum değişikliği AST özetini korur); eksik sürüm hiçbir zaman "değişmedi" sayılmaz; geri çekme, iptal ve bozulma her zaman etkilidir.
- **Bağımlılık çizgesi** ([`revalidation_graph`](../schemas/revalidation_graph.schema.json)): düğüm türleri `dependency_node` enumudur. Her düğüm `dependencies_complete`, her kenar `certain` taşır, çizgenin tamamı `graph_complete`. Çizge elle yazılabilir ya da `GraphBuilder` ile alt katmanlardan kurulur: statik katalog (yöntem, uygulama, kaynak, denklem ve gerekli iddialar; katalog yöntemler arası çağrıları ve kütüphaneleri listelemediği için yöntem düğümleri varsayılan olarak eksiktir), kanıt kayıtları (uygulanabilirlik yalnızca konu sürümünden; kapsamdaki `version_range` bir kütüphane düğümü verir), yürütme izi (`lineage_report`: olası yöntem ve kaynaklar belirsiz kenar, eksik iz eksik düğüm) ve not deposu (sabitlenmiş bağımlılıklar; bir notun ulaştığı notlar `NoteStore.dependents` ile aynıdır).
- **Korumacı algoritma** (`analyze_impact`): değişen düğümden ileri doğru bütün kenarlar, belirsiz olanlar da izlenir. Çizgede olmayan hedef ya da `graph_complete: false`, etkili bir olay varken bütün sonuçları en az `unknown` yapar; aksi hâlde bağımlılıkları eksik bir düğüme dayanan her sonuç, ulaşılmasa da `unknown`dur. `unknown` hiçbir zaman `unaffected` sayılmaz; geçersiz kılan bir olaydan sonra `full_suite`, yalnızca inceleme isteyen bir olaydan sonra `review` gerektirir. Aday eleme yalnızca olaydaki `exclusions` ile (gerekçe `scope_disjoint` ya da `irrelevant_dependency`) ve yalnızca geliştirme profilinde yapılır; **sertifikalı profil bütün elemeleri yok sayar**, çünkü denetleyici bir gerekçeyi doğrulayamaz. İddia gereksinimi alt katmanın `claim_status` işleviyle yeni uygulanabilirlik altında yeniden değerlendirilir; değişikliğin ulaşmadığı bağımsız bir kayıt iddiayı `supported` tutar ve neden yazılır. Nicel sınırı olan iddiada etki `bound_effect: unknown`dur. Rapor ([`impact_report`](../schemas/impact_report.schema.json)) hiçbir dosyaya yazılmaz; eski sonuçların üstüne yazılmaz.
- **Tablodan sapmalar:** düzeltilmiş denklem denklem-kod incelemesini `stale` yapar; iddia o inceleme olmadan desteklenemiyorsa durum `stale_evidence` (gereksinim `review`), desteklenmeye devam ediyorsa `review_required` olur. Kod değişikliğinden sonra aktarım gerekçesiyle kanıtın geri kazanılması ve kapsam içerme denetimi (eski ve yeni kapsamın karşılaştırılması) yazılmadı.
- **Plan** ([`revalidation_actions`](../schemas/revalidation_actions.schema.json), [`revalidation_plan`](../schemas/revalidation_plan.schema.json)): gereksinim, bir sonucun bir ihtiyacıdır (`rerun`, `review`, `new_evidence`, `full_suite`). Eylem listesinde tam olarak bir `full_suite` eylemi bulunmalıdır; tam takım her `rerun` ve `full_suite` ihtiyacını karşılar, hiçbir incelemeyi karşılamaz. Maliyet tamsayı `(human_min, cpu_ms)` çiftidir ve sözlük sırasıyla karşılaştırılır (insan dakikası önce); duvar saati ayrı modellenmez. Önkoşullar (`requires`) kapanışıyla seçilir ve ödenir. `greedy` maliyet/kazanç oranıyla seçer; `exact` açgözlü planla tohumlanan dal-sınır aramasıdır ve en çok 40 aday eylem ile 200000 arama düğümüyle sınırlıdır; sınır aşılırsa açgözlü plan `optimal: null` ve nedeniyle döner. `any_of` gereksinimleri plan düzeyinde ayrı Boole kısıtı olarak yazılmaz: bir eylem bir sonucun bir ihtiyacını karşılar. Hiçbir eylemin karşılayamadığı gereksinim varsa tam takım eklenir ve gereksinim `uncovered` kalır. Tam takım sürüm için `--mandatory-full-suite`, etki raporu istediğinde ya da `full_suite` stratejisinde her zaman seçilir.
- **G7** (`assess_execution`): yeşil yalnızca plan bütün gereksinimleri kapsıyorsa, her gereksinimi geçen bir eylem karşılıyorsa ve seçilen her eylem geçtiyse verilir; başarısız eylem `red`, geri kalan her durum `unknown`dur. Geçen testler desteklenmeyen bir gereksinimi hiçbir zaman yeşile çevirmez.
- **CLI:** `python -m ykn.experimental revalidate impact|plan|assess`. [SDK tasarımındaki](../architecture/02_sdk_design.md) `scievidence impact --changed` biçimi kullanılmadı, çünkü `ykn impact <kimlik>` M1'den beri not komutudur ve kararlı `ykn` CLI'ı deneysel ad alanını içe aktaramaz. Çıkış kodları: `0` başarı (`assess` için yalnızca `green`), `1` `red` ya da `unknown`, `2` kullanım ya da şema hatası, `3` okunamayan girdi. `--json` yanıtı `schema_version`, `truncated`, `next_cursor` ve `warnings` taşır.
- **Eklenmiş hata kümesi** (`ykn.experimental.faults`, `benchmarks/revalidation_faults.py`): tohumdan üretilen sentetik dünyalar; gerçek bağımlılıklar önce yazılır, araca verilen çizge onlardan türetilir. Üç çeşitleme yalnızca gizli bağımlılıklarda ayrılır: `complete` (gizli bağımlılık yok), `flagged` (gizli bağımlılığı olan düğüm eksik işaretli) ve `unflagged` (aynı gizli bağımlılıklar, işaret yok: aracın sağlamlık varsayımı bozuk). Etiketler araçtan ve test takımından bağımsız, gerçek bağımlılıklar üzerinde ayrı bir erişilebilirlik yürüyüşüyle üretilir. Ölçülen sayılar [VERIFICATION.md](../VERIFICATION.md) V-101 kaydındadır.

## Deney planlama (deneysel)

`python -m ykn.experimental design plan TASARIM.json [--budget N]` (`ykn.experimental.design`) hangi deneyin önce koşulacağını beklenen bilgi kazancı / maliyet oranıyla sıralar. Model küçüktür ve bütün sayılar kullanıcınındır: ikili hipotezler, önsel olasılıkları ve önsel bağımsızlık; her deney için pozitif bir maliyet ve sınadığı her hipotez için `P(geçer | doğru)` ile `P(geçer | yanlış)`; hipotezler verildiğinde sonuçlar bağımsızdır. Bir deney kümesinin değeri hipotezlerle bütün sonuçlar arasındaki karşılıklı bilgidir (bit); bu varsayımlar altında hipotez başına `I(H; o hipotezin sınamaları)` toplamıdır ve sonuç vektörleri sayılarak tam hesaplanır (hipotez başına en çok 12 sınama). Aynı hipotezi ikinci kez sınamak ilkinden az ekler; kazançlar bu yüzden ortak hesaplanır. Plan açgözlüdür ve en iyi olduğu iddia edilmez. Tek başına kazancı 1e-9 bitin altında kalan (önseli 0 ya da 1 olan, doğruyu yanlıştan ayıramayan) ya da `done` işaretli deney gereksiz tekrar olarak listelenir. Duyarlılık: her önsel ve planda ya da sıralamanın ilk beşinde kullanılan her hata oranı tek tek `--sensitivity` kadar (varsayılan 0,1; `[0, 1]` içinde kırpılır) iki yöne oynatılır, en çok 64 değişken; ardından iki farklı parametre dört yön birleşimiyle birlikte oynatılır, en çok 512 çift. Seçilen deney kümesi ya da ilk adım değişirse değişiklik parametresiyle listelenir; bir çift `joint_changes` altına yalnızca iki hareketten hiçbiri planı tek başına değiştirmiyorsa girer, yani liste etkileşimi gösterir. Planın toplam kazancının aralığı verilir; sınır aramayı kestiyse `truncated` doğrudur. Üç ya da daha çok parametrenin birlikte değişmesi denenmez. Önselleri ya da hata oranlarını tahmin etmez; ilişkili hipotezleri modellemez; bilgi kazancı kanıt değildir. Testler değerleri bağımsız bir formülle (önsel entropi eksi beklenen sonsal entropi) karşılaştırır (`tests/unit/test_experiment_design.py`).

## P7 kabul ölçütleri

Etkilenen iddiaları bilinen, eklenmiş hatalardan oluşan bir veri kümesi kurulur; hatalar kod, kaynak, veri, şema, ortam, dal ve birim türlerini kapsar ve zararsız değişiklikler de içerir. Ölçütler: kesinlik ve duyarlılık, kaçırılan kritik ihlal sayısı, gereksiz yeniden koşu, CPU ve duvar saati, insan maliyeti, sonuç düzeyinde tolerans uyumu.

Sertifikalı profilde "yeniden hesaplama gerekmez" kararının yanlış negatifi kabul edilmez. Taban çizgileri: zorunlu tam takım, statik ters bağımlılık, dinamik ize dayalı seçim. Tam yeniden koşu da bilimsel bir kusuru kaçırabildiğinden gerçek etiketler test takımından bağımsız üretilir. Olumsuz sonuçlar ve çözümsüz örnekler raporlanır. Özgünlük, biçimsel anlambilim ve karşılaştırmalı kanıta bağlıdır; gerileme testi seçimi ve güvence vakası literatürüyle karşılaştırma [research/01_related_work.md](../research/01_related_work.md) içindeki tarama protokolüne göre yapılır.
