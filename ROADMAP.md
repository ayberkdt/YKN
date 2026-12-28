# Yol haritası

Fazlar bağımlılık sırasına göre dizilmiştir; takvim ya da tamamlanma taahhüdü içermez. Her faz, kabul testleri önceden yazılmış iş paketlerinden oluşur ve bir kapıyla kapanır. Bir fazın testlerinin geçmesi başka bir fazın tamamlandığını göstermez.

## Rust çalışma alanı ve pilot

Kullanıcının seçtiği ilk pilot Uncertis. [Özgün iş paketleri ve güncel durum](native/README.md)
WP00–WP15 numaralarını korur. Aşağıdaki P0–P8 numaraları Python SDK planına aittir.
[Pilot raporunda](adoption/uncertis.md) P3.6 denetimleri, kalan kapsam ve tekrarlama adımları bulunur.

## Dış değerlendirme (13 Aralık 2026)

Bir dış değerlendirme F0 acil sorunlarını, P0–P6 geliştirmelerini ve ürünleştirme adımlarını önerdi; kod bulgularını kendisi yeniden üretmediğini yazıyordu. Sekiz F0 bulgusunun sekizi kaynakta doğrulandı. Durum sözcükleri [AGENTS.md](AGENTS.md) ile aynıdır.

| Madde | Durum | Kanıt ya da açık koşul |
|---|---|---|
| F0-1 Rust `release` güveni | verified in scope | Çekirdek `trusted` listesini alır; HMAC `meta`, kanıt dosyası özeti ve bağlantıları kapsar (`native/tests/test_attestation.py`) |
| F0-2 Bütçe aşımında karşılaştırmanın düşmesi | verified in scope | Sabit sırayla alan düşürme, `degraded` kaydı; bilimsel içerik (sınırlama, iddia, denklem kimliği) en son düşer, kaybı `loss` içinde adıyla ve gönderilen metne karşı denetlenir, `expand` aynı anlık görüntüden geri getirir (`native/tests/test_linked.py`). Ajanın `expand` isteklerini kullanıp kullanmadığı ölçülmedi |
| F0-3 E1 bütçesi 3200 sabit | verified in scope | İki kola aynı bütçe (`tests/unit/test_e1_replay.py`); gerçek E1 koşusu yapılmadı |
| F0-4 `no_signal` iki aralık koşulu | verified in scope | `decide()` iki aralığı ister; ön kayıt dosyası değişmedi |
| F0-5 Statik bağımlılıkta yanlış alarm | not validated | Öngörüde 53/60 kaldı: dinamik kayıt (`observe_code`) eklendi, ama Uncertis setinde düzenlenen 11 işlevin hepsi çalıştı. Yeniden koşuyla doğrulamada (`ykn trace diff`, `revalidate confirm`) çıktı alarmları 0/60, iddia alarmları (kayıtlı testlerin JUnit karşılaştırması) 0/97, kaçırma 0; çıktılar yalnızca kaydedilmiş girdi için, iddialar testlerinin denetlediği kadar temizlenir. Gerçek etki de yeniden yürütmeyle tanımlandığından bu bir öngörü başarımı değildir; ölçüm bağımsız değil ([pilot](adoption/uncertis_trace.md)). Soy kapsamlı daraltma `functools.cache` yüzünden sağlam değil ([izleme](provenance/05_tracing.md)). ADR-0012 bağımsız ölçümü bekliyor |
| F0-6 Notlar ve çalışma alanı eşitlemesi | verified in scope | `ykn memory sync`: yalnızca eksik sürümler kuyruğa, kabul kişide (ADR-0010) |
| F0-7 Tek komutla kurulum | pending | Elle tetiklenen `wheels.yml` üç platform wheel'i üretir; PyPI yayımı sahibin adımı (ADR-0001) |
| F0-8 Eski README durumları | verified in scope | CI çalıştırması 49124483154'e göre güncellendi |
| P0 `ykn scan` | verified in scope | Uncertis ağacında yaklaşık 50 sn; her öğe `unreviewed` |
| P1 Statik + dinamik etki | not validated | `change_effect` üç sonuç verir; kazanç ölçülmedi (yukarıda F0-5) |
| P2 Koşul akıl yürütme motoru | implemented | Sınırlı sürüm: `ykn trace assumptions`, `ykn method assumptions`, `method alternatives`, `method compose`, audit'te `obligations`, `--rules` ile gerektirme ve dışlama kuralları, çelişki ve yayılım ([sözleşme](provenance/02_contracts.md)); koşullarda nicel doğrusal kısıtlar: tek değişkenliler temel kurulumda kesin, çok değişkenliler isteğe bağlı z3 ile ([ADR-0013](decisions/ADR-0013-condition-solver.md)); değişken kimliği bildirilen nicelikten, `integer` tanım kümesi ([ADR-0014](decisions/ADR-0014-quantity-identity.md)); Datalog ve Lean yükümlülüğü yok |
| P3 Boşluk ayrımı | implemented | `ykn scan` depo ve kaynakça boşluklarını ayırır; kanıt boşluğu `ykn evidence audit` ile, birleşik rapor yok |
| P4 Deney planlama (bilgi kazancı / maliyet) | implemented | Deneysel: `python -m ykn.experimental design plan`, ikili hipotezlerde tam karşılıklı bilgi, açgözlü plan, gereksiz tekrar ([yeniden doğrulama](provenance/07_revalidation.md)); tek ve iki değişkenli duyarlılık analizi var (üç ve üstü yok); önseller kullanıcının, ilişkili hipotez yok; gerçek bir araştırmada kullanılmadı |
| P5 Ajan entegrasyonu | implemented | [Ajan becerisi](agents/skills/ykn/SKILL.md) var olan komutlarla döngüyü kurar ve yalnızca öneri yazar; `ykn mcp` salt okunur araçları sunar ([ADR-0053](decisions/ADR-0053-connections.md)) |
| P6 Yayın yardımcısı | implemented | `ykn export --format paper` → `paper.md`: sonuç başına dayanak, varsayım tablosu, V&V matrisi, gönderim öncesi eksikler ([birlikte çalışabilirlik](provenance/08_interop.md)); LaTeX çıktısı yok |
| İngilizce hızlı başlangıç, demo depo, Jupyter | implemented | README hızlı başlangıcı İngilizce; [`examples/demo`](examples/demo/README.md): tek yöntemli kuadratür kütüphanesi, iddia, etiketli test ve [defter](examples/demo/walkthrough.ipynb); dört senaryonun birini koşmayan testi ve dört hayatta kalan mutantı gösterir; `tests/integration/test_demo.py` her değişiklikte koşar. Yeni kullanıcıyla denenmedi |

## Doğrulama kapsamı değerlendirmesi (13 Aralık 2026, gece)

İkinci bir dış değerlendirme "Scientific Verification Coverage" katmanını (F1–F7) ve öncesinde beş doğruluk ve güven bulgusunu (F0.1–F0.5) önerdi. Beş bulgunun beşi karşı örnekle yeniden üretildi (geçici proje, katalog derlemesi, `assumptions` ve `compose` çağrıları; Rust için kaynak okuması) ve düzeltildi.

| Madde | Durum | Kanıt ya da açık koşul |
|---|---|---|
| F0.1 Değişken kimliği ve kapsamı | verified in scope | [ADR-0014](decisions/ADR-0014-quantity-identity.md) (kabul edildi): kimlik bildirilen nicelikten, birim ve `integer` tanım kümesi; bildirilmemiş ortak ad yalnızca `possible_conflict`. Koordinat çerçevesi değişken düzeyinde yok; nicelik sözlüğü yok (`tests/unit/test_constraints.py`, `tests/integration/test_constraint_reasoning.py`) |
| F0.2 Aynı koşul kimliğinin farklı tanımları | verified in scope | Her tanımın kısıtları sayılır; tür, denetleyici, kısıt ya da değişken farkı `conflict` ve `differs_in`, durum `pass` olamaz |
| F0.3 Kontrollü yeniden hesaplama | verified in scope | Veri girdisi, üst düzey parametre, ortam ve bildirilen bağlam eşleşmedikçe `undetermined` (`tests/integration/test_rerun_confirm.py`); fonksiyon girdisi kod sayılır ve karşılaştırılmaz. Uncertis pilotu yeni kuralla yeniden koşuldu (13 Aralık): 11 düzenlemenin hepsinde çıktı ve iddia sayıları `benchmarks/uncertis_trace_rerun_20261213.json` ile aynı, yalnızca süreler farklı (makine yüklüydü, süreler yeni ölçüm sayılmaz). Fonksiyon girdisini de karşılaştıran ilk sürümde hiçbir çıktı temizlenmemişti. Bit eşitliği dışındaki eşdeğerlik türleri (tolerans, istatistiksel) uygulanmadı; bağımlılık sürümleri ortamda yok |
| F0.4 Bileşim kararları | verified in scope | Girdi başına karar; tek `fail` girdi `incompatible`; `partial`; koşul ve kısıt çatışması `compatible`'ı engeller; simgesel eksen bağlama (`tests/integration/test_reasoning.py`). `alternatives` yanıtı artık bir koşulu bildirmeyen yolun o koşuldan bağımsız gösterilmediğini yazar |
| F0.5 Kanıt güveni ve politika tutarlılığı | verified in scope | `ykn-cli` dışarıdan `trusted` kabul etmez (`ykn-service` testi); `ask` release'te `explain` ile aynı kararı verir (`native/tests/test_attestation.py`); karara bağlanamayan nicel kısıt `pass` vermez. Rust tasdiki kendisi doğrulamaz; süreç içi Python çağıranına güvenir |
| F1 Doğrulama kapsamı katmanı | implemented | İlk katman ([ADR-0015](decisions/ADR-0015-verification-coverage.md), kabul edildi): `ykn verification coverage\|gaps\|matrix` hedef kapsamı senaryolara böler, her senaryoyu kapsayan tek kaydı ve kanıt biçimini (`proof`, `certified_region`, `physical_validation`, `convergence`, `tested_points`) verir; kayıtlar birleştirilmez, noktalar aralığı kapsamaz (`tests/integration/test_verification_coverage.py`). Senaryo başına gereksinim (`requirement_met`, `missing`); beyan edilen ile gözlenen kapsam: pytest `observe()` kayıt kapsamını gözlenen beyan değerlerine daraltır (`tests/unit/test_pytest_plugin.py`). Uncertis'te koşuldu ([F7 sonuçları](adoption/uncertis_verification_results.md)); orada hiçbir iddia `supported` olmadığından audit'e bilgi katıp katmadığı sınanamadı |
| F2 Test yeterliliği (bilimsel mutasyon) | implemented | [ADR-0016](decisions/ADR-0016-mutation-adequacy.md), kabul edildi: `ykn verification adequacy --method ID -- KOMUT` yöntemin fonksiyonunu kopyada mutasyona uğratır (aritmetik, karşılaştırma, sabit, işaret), taban koşu ve kanarya ile ölçülemeyen durumu `baseline_failed`/`not_exercised` diye ayırır; eşdeğer mutant ayırt edilmez (`tests/integration/test_mutation_adequacy.py`). Uncertis'te 7 yöntemde koşuldu; 10 hayatta kalan mutant ve düzeltilmiş araçla yeniden koşudan 2 yenisi sahibin incelemesinde ([F7 sonuçları](adoption/uncertis_verification_results.md)) |
| F3 Doğrulama çizgesi | implemented | `ykn verification graph [--dot]`: yöntem, iddia, senaryo, kayıt; `asserts`, `targets`, `covers`, `contradicts`, `may_cover`, `supports_method`. Yeniden doğrulama çizgesi (`experimental/graph.py`) ayrı kaldı |
| F4 Boşluk keşfi | implemented | Kısmen: `ykn verification gaps` kanıt boşlukları (eksik senaryo, belirsiz uygulanabilirlik, çelişen kanıt, hedef kapsamı yok); `ykn scan` depo ve kaynakça boşluğu; literatür boşluğu iddia edilmez |
| F5 Akıllı test planlama | implemented | `ykn verification plan`: boşluktan adıma (başarısızlığı incele, kapsamı yaz, yeni kanıt, inceleme); senaryolar en az kapsama birleştirilir, aralığa genişletilmez. `design plan` (bilgi kazancı/maliyet) ayrı; ikisi bağlanmadı, sonsal güncelleme yok |
| F6 `ykn verification ...` arayüzü | implemented | `coverage`, `gaps`, `matrix`, `explain`, `plan`, `graph`, `adequacy`, `assertable`; hepsi `--json` |
| E1-G Geniş kör deney | pending | [Protokol](research/05_blind_experiment_protocol.md) sonuçlardan önce yazıldı: en az 100 yeni soru, 3 tekrar, rol ayrımı; [çözümleyici](benchmarks/blind_analysis.py) sınandı. Soruları ve anahtarları sahip ya da bağımsız biri yazar |
| Gerçek hatalarla karşılaştırma | pending | [Kural](research/07_real_errors_protocol.md) koşudan önce yazıldı: başka paketlerin geçmişinden düzeltilmiş hatalar, aynı iş YKN ile ve YKN'siz, puanı betik verir ([`benchmarks/real_errors/`](benchmarks/real_errors/)). 2.758 aday toplandı. YKN tek başına iki kez ölçüldü: kurayla çekilen 57 gerçek hatanın hiçbirini görmedi ([ilk](research/09_comparison_results.md)); geliştirildikten sonra görülmemiş paketlerdeki 59 hatanın birini soruyor ([ikinci](research/11_second_measurement_results.md)). Ajan bölümü sahibin iznini bekliyor. E1-G'nin yerine geçmez: kanıt kaydını değil, kod okuyan komutları sınar |
| Kurayla konan hatalarla karşılaştırma | pending | [Kural](research/08_drawn_slips_protocol.md): aynı iş, hataları betik kurayla koyar |
| F7 Gerçek deney (Uncertis, Toporlogy) | pending | Uncertis: protokol sonuçlardan önce sabitlendi (8fdb700), [sonuçlar](adoption/uncertis_verification_results.md): araç çalıştı, `src/` değişmedi; 11 iddianın hepsi `unsupported` (kanıt `stale`), bu yüzden bilgi kuralı uygulanamadı; 10 hayatta kalan mutant ve düzeltilmiş araçla iki yöntemin yeniden koşusundan 2 yenisi sahibin incelemesinde; ölçüm sıfır ondalık sabitte araç kusuru buldu, düzeltildi. Bağımsız değil. Toporlogy kaynağı bu makinede yok |

İkinci dış inceleme (13 Aralık 2026 gece, fe0639d üzerinde):

| Bulgu | Durum | Kanıt |
|---|---|---|
| Kare matris `[2, 3]` → `[n, n]` `compatible` | verified in scope | Aynı simgenin eksenleri tek boyut alır (`test_a_square_input_does_not_take_a_rectangular_output`) |
| `compose` kararı çıktı sırasına bağlı | verified in scope | Atamaların hepsi (≤ 4096) birlikte denenir (`test_the_decision_does_not_depend_on_the_order_of_the_outputs`) |
| Tekrar koşusunda eksik çıktı `nondeterministic` | verified in scope | `undetermined` (`test_an_output_the_repeat_did_not_record_is_undetermined_not_nondeterministic`); fe0639d'de yeniden üretildi |
| Döngülü test birlikte koşmayan senaryoları kapsıyor | verified in scope | Üçüncü inceleme: eşleşmesi bilinmeyen boyutlar düşer; `observe_scenario` (`test_a_loop_records_the_scenarios_it_ran_not_their_combinations`) |
| `compose` 4096 atamanın üstünde kesin `fail` | verified in scope | Üçüncü inceleme: benzer adaylar birleşir, sınırda çakışma `unknown` (`test_a_search_cut_short_never_reports_a_failure_it_did_not_find`); z3 ile tam çözüm yapılmadı |
| Kanarya zaman aşımı `complete` | verified in scope | Üçüncü inceleme: `canary_inconclusive` (`test_a_canary_that_times_out_measures_nothing`) |
| Eski `focused_replay.py` bütçe argümanı vermiyor | verified in scope | Sahibin kararıyla odaklı kola çalışmanın bütçesi (3200) verilir, E1 kuralı korunur (`test_focused_replay_budget.py`); kayıtlı çalışmanın betik özeti artık eşleşmez |

## Gece çalışması (14 Aralık 2026)

Sahibin altı maddelik listesi ve [Aralık literatür taraması](research/04_literature_2026-12.md). Değişiklikler `demo` dalında; ölçümler tek bir Windows makinesinde, Uncertis ağacının kopyasında (1084 dosya) alındı.

| Madde | Durum | Kanıt ya da açık koşul |
|---|---|---|
| Adaptif bağlam genişletme | verified in scope | Kesilen her yöntem için `expand` isteği aynı anlık görüntüye bağlı; isteği izlemek kısıtlamayı geri getirir (`native/tests/test_linked.py::test_research_names_lost_science_and_how_to_get_it_back`) |
| Bilimsel bilgi kaybı denetimi | verified in scope | Paketin `loss` alanı düşen koşul, sınırlama, denklem ve iddiayı adıyla verir ve gönderilen metne karşı denetlenir (aynı test; F0-2 satırı) |
| Hibrit kaynak araması | implemented | `ykn method search`: katalogdaki yöntemler ve katalogda olmayan fonksiyonlar BM25 ile birlikte sıralanır; katalogda olmayan sonuç `CODE` diye işaretlenir, kanıt sayılmaz (`tests/unit/test_search.py`). Ajanın daha az yeniden yazdığı ölçülmedi (E1-G) |
| Yanıt öncesi kanıt yeterliliği | verified in scope | `ykn verification assertable`: yalnızca `established` ve `established_here` 0 ile çıkar; herhangi bir audit hatası izni kaldırır ([ADR-0015](decisions/ADR-0015-verification-coverage.md) eki; `tests/unit/test_assertion.py`, `test_the_answer_gate_allows_only_what_the_records_show`) |
| Artımlı katalog güncelleme | verified in scope | Kullanıcı düzeyinde tarama önbelleği, anahtarında yorumlayıcı ve tarayıcı özeti; katalog önbellekle ve önbelleksiz bayt bayt aynı (`tests/unit/test_scan_cache.py`, [ADR-0003](decisions/ADR-0003-catalog-storage.md) eki, önerildi). Süre (süreç CPU, üç koşunun ortancası): sıcak derleme 9,5 → 6,5 s, `method search` 34,1 → 10,6 s |
| Daha geniş kör deney | pending | [Protokol](research/05_blind_experiment_protocol.md), [çözümleyici](benchmarks/blind_analysis.py) ve [koşu adımları](benchmarks/blind_study.py) (mühür, tohumlu sıra, kör paket, eşleme; `tests/unit/test_blind_study.py`) hazır; sorular ve anahtarlar sahipte ya da bağımsız bir kişide (SSS-AGT-004) |
| Test duyarlılığı (literatürden) | implemented | `adequacy --sensitivity`: hayatta kalan ondalık sabit mutantı %1 ve %10 kaydırılarak yeniden denenir; demoda testler `0.5 -> 0.55`'i görür, `0.505`'i görmez ([ADR-0016](decisions/ADR-0016-mutation-adequacy.md) eki, önerildi) |
| Kütüphane sürümleri izde | pending | [ADR-0017](decisions/ADR-0017-trace-package-versions.md) önerildi; izleme katmanının `importlib` yasağı yüzünden sahibin kararını bekliyor |

Bağımsız inceleme (aynı gece, ayrı bir ajan; aynı modelin iki örneği bağımsız matematiksel kanıt değildir):

| Bulgu | Durum | Kanıt |
|---|---|---|
| `assertable` audit hatasında izin veriyordu | verified in scope | Okunamayan başarısız olay düşüyor, kapı 0 veriyordu; artık 1 (`test_the_answer_gate_allows_only_what_the_records_show`) |
| Önbellek anahtarında yorumlayıcı yoktu | verified in scope | 3.14 taraması 3.12'de yeniden kullanılıyordu (`test_another_python_does_not_reuse_a_scan`) |
| İkinci inceleme: budama başka dosyaları siliyordu | verified in scope | Yalnızca anahtar adlı `.json` ve `tmp*.tmp` silinir (`test_old_entries_are_pruned_at_most_once_a_day`) |
| İkinci inceleme: yanıt başına `may_assert` denetim hatasında `true` kalıyordu | verified in scope | Her yanıt `not_established` (`test_the_answer_gate_allows_only_what_the_records_show`) |
| İkinci inceleme: NaN ya da sonsuz `--at` kapıyı çökertiyordu | verified in scope | Ret (`test_a_value_that_cannot_be_compared_is_refused_not_raised`) |

## Gelişmiş doğrulama yöntemleri (18 Aralık 2026)

[ADR-0018](decisions/ADR-0018-order-verification.md), kabul edildi (25 Aralık 2026). Kaynaklar ve okunma dereceleri [literatür notunun](research/04_literature_2026-12.md) "Üçüncü tur" bölümünde.

| Madde | Durum | Kanıt ya da açık koşul |
|---|---|---|
| MES ve MMS ile gözlenen mertebe | verified in scope | `observe_order`; denetim mertebeyi ham hatadan yeniden hesaplar, tutmayan `pass` `SE4014` alır (`tests/unit/test_order.py`, `tests/integration/test_verification_studies.py`, demo: `test_an_order_study_raises_the_demo_claim_to_code_verified`) |
| Üç ızgara, Richardson, GCI | verified in scope | `observe_grids`; NASA NPARC çözümlü örneği yeniden üretilir (`test_three_grids_reproduce_the_nparc_worked_example`). Salınımlı yakınsama reddedilir; sabit olmayan oran [ADR-0034](decisions/ADR-0034-varying-refinement.md) ile eklendi |
| MMU ile belirsizlik nicelemesi | implemented | `observe_coverage`, Clopper–Pearson aralığı. Ölçüt bizim tasarımımız; makalenin ölçütü okunmadı |
| MMA | pending | Bu adla kaynak bulunamadı; sahibin kaynağı bekleniyor |
| V&V basamağı ve teşvik | implemented | `verification coverage` basamağı, `plan` boşluk kalmayınca `raise_level` verir. Basamağın ajanları ya da ekipleri daha çok doğrulamaya yönelttiği ölçülmedi |
| Mertebe eşiği | implemented | Kaynaklarda sayı yok; eşik beyan edilir. Sahip bu kuralı ADR-0018 ile kabul etti (25 Aralık 2026) |

### Modern doğrulama ve geçerleme (18 Aralık 2026)

[ADR-0019](decisions/ADR-0019-modern-vv.md), kabul edildi (25 Aralık 2026). Kaynaklar [literatür notunun](research/04_literature_2026-12.md) "Dördüncü tur" bölümünde.

| Madde | Durum | Kanıt ya da açık koşul |
|---|---|---|
| En küçük kareler GCI (4+ ızgara) | verified in scope | `observe_lsq_grids`; elle türetilmiş dört dal ve numpy ile bağımsız kaba kuvvet uyumu (`tests/unit/test_order.py`); altı yapay formül hatasının altısı da yakalandı |
| ASME V&V 20 karşılaştırması | implemented | `observe_validation`; `E`, `u_val`, model hatası aralığı. Kabul kuralı (`\|E\| + u_val ≤ required`) bizim tasarımımız |
| Alan ölçütü | implemented | `observe_area`; iki deneysel dağılım arasında tam alan. Sınır beyan edilir |
| `validated` basamağı ölçüm ister | verified in scope | `test_a_measured_comparison_reaches_validated`, `test_an_experimental_validation_without_a_study_does_not_validate` |
| 2014 sürümü, MAVM, V&V 20.1 | pending | Kaynaklar açılmadı ya da okunmadı. İlişkili hatalar ADR-0021 ile, güvenilirlik düzeyi ADR-0038 ile eklendi |

### Güvenilirlik çalışmaları ve güvence profili (18 Aralık 2026)

[ADR-0020](decisions/ADR-0020-assurance-profile.md), kabul edildi (25 Aralık 2026). Kaynaklar [`sources/manifest.json`](sources/manifest.json) ve literatür notunun "Beşinci tur" bölümünde.

| Madde | Durum | Kanıt ya da açık koşul |
|---|---|---|
| On üç çalışma türü (`observe_study`) | verified in scope | `tests/unit/test_reliability.py`: elle türetilmiş değerler, SciPy ki-kare ve binom nicelikleri, NumPy ile NEES ve olasılıksal Richardson; on üç yapay formül hatasının on üçü de yakalandı; bağımsız incelemenin on bulgusu düzeltildi, 18 regresyon testi eski kodda düşüyor |
| Güvence profili | verified in scope | `assurance_profile`; `tests/unit/test_vv_level.py`, uçtan uca `test_any_reliability_study_runs_end_to_end` |
| Rigoröz araçlar (CAPD, FPTaylor, Flow*) | implemented | Yalnızca `enclosure` kaydı; aracın rigörü yeniden denetlenmez |
| Discriminative calibration, Bayesçi model uyumsuzluğu | pending | Denetimin yeniden hesaplayamadığı yöntemler; ADR-0020 "Uygulanmayanlar" |
| Kaynak arşivi | verified in scope | `python tools/sources.py verify`: 27/27 uyuşuyor; eksik bir dosyanın yeniden indirilmesi denendi |
| Dış incelemenin A–C açıkları (19 Aralık) | verified in scope | Üç karşı örnek yeniden üretildi; artık `not_verified`, `invalid` ya da `claimed` (ADR-0020 "Dış inceleme") |
| Gerçek zamanlı sürekli geçerleme (sapma, zamanla güven kaybı, kendiliğinden yeniden geçerleme, koşul izleme) | implemented | Sapma, süre sonu ve koşul izleme [ADR-0027](decisions/ADR-0027-monitoring.md) ile eklendi (22 Aralık). Kendiliğinden yeniden geçerleme yok |

### Kapsamlı güvence ve deney tasarımı (21 Aralık 2026)

Depo sahibinin verdiği "Scientific Assurance Roadmap v1.0" paketinin ilk iş paketi (SA-WP00). Paketin iş paketleri SA-WP00–SA-WP10 diye anılır; yerel WP00–WP15 numaralarıyla karışmaz. Taban incelemesi [research/06](research/06_assurance_baseline_2026-12.md), karar [ADR-0021](decisions/ADR-0021-scoped-assurance.md), kabul edildi (25 Aralık 2026).

| Madde | Durum | Kanıt ya da açık koşul |
|---|---|---|
| Kayıt kapsamlarının tam birleşimi | verified in scope | `tests/unit/test_regions.py`: bitişik ve delikli kapsamlar, uç noktalar, birim farkı, hücre sınırı; 300 rastgele kapsamda bağımsız nokta oracle'ıyla karşılaştırma |
| Kapsamlı güvence profili (`assurance_scoped`) | verified in scope | `tests/unit/test_scoped_assurance.py`: A01 artık `partial`, A02 `full`; sıra ve yinelemeye karşı özet değişmez. v1 profili ve merdiven değişmedi |
| Sürüm kapısı `--require` | verified in scope | Kapı testleri `--at` noktasında hem izin hem ret |
| V&V 20 bağımsızlık ya da ilişki beyanı, `SE4016` | verified in scope | `tests/unit/test_study_design.py`, uçtan uca `test_a_validation_silent_on_independence_is_conditional`; ilişkili durum NumPy ile `cᵀ diag(u) R diag(u) c` olarak bağımsız hesaplandı. V&V 20'nin kendi formülü okunmadı (`pending`); Coleman'ın sunumu (slayt 22) yalnızca durumu tarif ediyor |
| NEES bağımsız koşular | verified in scope | 100 kopya artık `conditional`; 50 ayrı koşu `verified` |
| Tek duyarlıkta tarama | verified in scope | `invalid` |
| Etkin örnek boyutu, metamorfik tasarım alanları, onaylı eşik sürümü, Rust eşdeğeri | pending | ADR-0021 "Kapsam dışı" |
| SA-WP01–SA-WP10 | implemented | Her biri ayrı karar; ADR-0027 dışındakileri sahip 25 Aralık 2026'da kabul etti; aşağıdaki bölüm. Paketin kendi iş paketi dosyaları okunmadan yazıldı; onlarla karşılaştırma `pending` |

### Güvence iş paketleri (22 Aralık 2026)

Her satır ayrı bir ADR'dir. Sahip 25 Aralık 2026'da kabul etti; yalnızca ADR-0027 ve ADR-0045–0047 bekliyor. Açıklar b19c44a üzerinde betikle yeniden üretildi. Kaynaklar [literatür notunun](research/04_literature_2026-12.md) "Yedinci tur" bölümünde.

| Madde | Durum | Kanıt ya da açık koşul |
|---|---|---|
| Hedefin içindeki karşı örnek iddiayı çürütür ([ADR-0022](decisions/ADR-0022-refuting-failures.md)) | verified in scope | `tests/unit/test_refutation.py`: `refutes` 600 rastgele kapsam çiftinde bağımsız bir sayımla karşılaştırıldı; Rust çekirdeği aynı tabloyla. Denetim testlerinin sekizi b19c44a'da kalıyor |
| Oracle bağımsızlığı ve ortak nedenler, `SE4017`, `SE4018` (SA-WP01, [ADR-0023](decisions/ADR-0023-common-causes.md)) | verified in scope | `tests/unit/test_assumptions.py`: NUREG-0492'nin örneği, 400 rastgele formülde alt küme sayımı; denetim testleri `tests/unit/test_evidence_audit.py` |
| Varsayım bakımı: `verification assumptions`, `withdrawn-assumptions` (SA-WP10, ADR-0023) | verified in scope | `tests/integration/test_assumptions_command.py`. Bağımlılıklar kaydın bildirdikleridir; içe aktarmalar incelenmez |
| Yanlışlama koşucusu `falsify` (SA-WP03, [ADR-0024](decisions/ADR-0024-falsification.md)) | verified in scope | `tests/unit/test_falsification.py`, `tests/integration/test_falsification_records.py`. Marjlar testin bildirdiği sayılardır; oran örnekleme dağılımına göredir |
| Kesin aritmetikle yeniden denetlenen sertifikalar (SA-WP04, [ADR-0025](decisions/ADR-0025-rechecked-certificates.md)) | verified in scope | `tests/unit/test_certificates.py`: Cramer, Leibniz ve kapalı biçimli özdeğerlerle karşılaştırma. Yalnızca verilen sayılar için; denetleyici Lean'de ispatlanmadı |
| Adjoint, Taylor ve hedef nicelik çalışmaları (SA-WP06, [ADR-0026](decisions/ADR-0026-goal-oriented.md)) | verified in scope | `tests/unit/test_goals.py`: türevi ve hatası bilinen fonksiyonlar. Bileşen başına kestirim ve ızgara uyarlama yok |
| Kanıt boşluğundan test iskeleti, `ykn verification compile` (SA-WP05, [ADR-0031](decisions/ADR-0031-test-skeletons.md)) | verified in scope | `tests/integration/test_compile_command.py`; Uncertis kopyasında üç fonksiyonla [denendi](adoption/uncertis_full_audit.md) |
| Kayıtlı şüpheler, `ykn verification case` (SA-WP07, [ADR-0030](decisions/ADR-0030-assurance-case.md)) | verified in scope | `tests/unit/test_doubts.py`, `tests/integration/test_case_command.py`. Çıktı gsn2x 4.3.2 ile okundu ve çizildi (V-152); insan için sayfa Chromium'da görüldü (V-155) |
| İddiaların bileşimi, `ykn verification compositions` (SA-WP02, [ADR-0029](decisions/ADR-0029-composition.md)) | verified in scope | `tests/unit/test_linear.py`, `tests/unit/test_composition.py`, `tests/integration/test_composition_command.py`. Uncertis kopyasında iki fonksiyonla [denendi](adoption/uncertis_full_audit.md). Geri besleme ve doğrusal olmayan garanti `pending` |
| Silinen başarısızlık, günlüğün kontrol noktaları, `--expect-head`, `ykn evidence revoke` (SA-WP08, [ADR-0028](decisions/ADR-0028-log-checkpoints.md)) | verified in scope | `tests/unit/test_checkpoints.py`, `tests/unit/test_evidence_audit.py`, `tests/unit/test_pytest_plugin.py`. Kayıt kapalı koşu iz bırakmaz (ADR-0037). CI'da karşılaştırma [şablon](templates/04_evidence_ci.md) olarak durur, hiçbir projede kurulu değildir |
| Kullanımdaki modelin izlenmesi, süre sonu, `--as-of` (SA-WP09, [ADR-0027](decisions/ADR-0027-monitoring.md)) | verified in scope | `tests/unit/test_monitoring.py`, `tests/integration/test_monitoring_records.py`: benzetilmiş artıklarla. Gerçek bir sistemde denenmedi |
| İlk iddia, `ykn start` ve `ykn test` ([ADR-0043](decisions/ADR-0043-first-claim.md)); [ilk adımlar rehberi](adoption/00_first_steps.md) ve [örnek proje](examples/orbits/README.md) | verified in scope | `tests/unit/test_first_claim.py`, `tests/integration/test_start_and_test.py`: boş projeden gösterilmiş iddiaya, ayrı süreçlerle; `tests/integration/test_first_steps.py`: belgelerdeki her komut ve çıktı. Gerçek bir yeni kullanıcı denemedi |
| Projenin çizgesi, `ykn graph` ([ADR-0044](decisions/ADR-0044-dependence-graph.md)) | verified in scope | `tests/unit/test_layout.py`, `tests/unit/test_graph.py`: rastgele çizgelerde tanımla ve en iyi sıralamayla karşılaştırma; yayımlanmış yedi pakette ve Uncertis'te denendi (V-161). Yalnızca Chromium'da bakıldı |
| Kuramlar: sonucun gerektirdiği varsayımlar, karşı örnek, kesin düzeltme, `ykn theory check\|needs\|page` ([ADR-0045](decisions/ADR-0045-theories.md)); [rehber](adoption/03_theories.md) | verified in scope | `tests/unit/test_theory_proofs.py`, `test_theory_search.py`, `test_theory_needs.py`: bütün alt kümelerin sayımı, bozulmuş türetimler, Python'un kendi aritmetiği; rastgele kuramlar (V-163, V-164). `test_theory_identities.py`: toplam ve kat kuralları (V-181). Uncertis'in Lean ile ispatlanmış 49 teoreminde denendi ([not](adoption/uncertis_theories.md)); aracı geliştirenden başkası kullanmadı |
| Kod formül olarak, `ykn read` ([ADR-0050](decisions/ADR-0050-reading-code.md)); [rehber](adoption/05_reading_code.md) | verified in scope | `tests/unit/test_reading_functions.py`, `test_reading_arrays.py`, `test_reading_compare.py`, `test_reading_vectors.py`, `test_reading_kinds.py`, `test_reading_choices.py`, `test_reading_lengths.py`, `test_reading_special.py`: okunan adımlar çalışan kodla, bulunan vektör satırları testin kendi hesabıyla karşılaştırılır; yayımlanmış altı pakette denendi (V-171, V-176, V-179, V-180, V-184). Okuyucu ispatlanmadı |
| Açıklamadaki formül ile kod, `ykn docs` ([ADR-0055](decisions/ADR-0055-docstring-formulas.md)); [rehber](adoption/05_reading_code.md) | verified in scope | `tests/unit/test_docstring_check.py`, `test_docstring_formulas.py`, `test_enough.py`, `tests/integration/test_docs_command.py`: yanıtı elle yazılmış örnekler, her formüle konan tek hata; yayımlanmış altı paket ve Uncertis (V-185). Görmediği 267 pakette otuz "farklı"dan sekizi doğruydu (V-186); nedenleri düzeltildi. Hiç görmediği 200 başka pakette formüllerin %7'sini karşılaştırabildi, üç "farklı"dan biri doğruydu (V-189) |
| Okunamayanı adıyla bırakıp gerisini okumak, `ykn read --in-part`, süre sınırı ([ADR-0056](decisions/ADR-0056-reading-in-part.md)) | verified in scope | `tests/unit/test_reading_partly.py`, `test_reading_partly_random.py`: rastgele programlar çalıştırılıp okunanla karşılaştırılıyor (V-187). Görülmemiş paketlerde karşılaştırılabilen formüllerin payını %4,7'den %7,1'e çıkardı (V-189). Formüllerin çoğunun kodda karşılığı olmaması bununla değişmedi |
| Kendisiyle çelişen kod, `ykn slips` ([ADR-0057](decisions/ADR-0057-slips.md)); [rehber](adoption/05_reading_code.md) | verified in scope | `tests/unit/test_slips.py`, `tests/integration/test_slips_command.py` (V-188). Görülmemiş 200 pakette bağımsız okura göre 100 sorunun 26'sı gerçek yanlış, 40'ı zararsız artık; geçmişteki 59 hatanın yalnız biri soruluyor (V-189). Ölçümden sonra daraltılan kurallar: `not validated` |
| Yuvarlama hatasının sınırı, `ykn.rounding` ([ADR-0049](decisions/ADR-0049-rounding-bounds.md)) | verified in scope | `tests/unit/test_rounding_*.py`; FPBench ile karşılaştırma `benchmarks/rounding_fpbench.py` (V-170). C kitaplığının doğruluğu ölçülmüş bir varsayımdır |
| Bir aralığın tamamı için iddia, `prove_formula` ([ADR-0052](decisions/ADR-0052-formula-study.md)) | verified in scope | `tests/unit/test_formula_study.py`, `tests/integration/test_formula_records.py`; Uncertis kopyasında üç işlev (V-173) |
| Varsayımdan koda zincir: `ykn theory code`, `why`, `impact` ([ADR-0051](decisions/ADR-0051-theory-code-chain.md)) | verified in scope | `tests/unit/test_chain_code.py`, `test_chain_graph.py`: doğru ve yanlış işlevler, küçük değişiklikler, elle çözülen çizgeler (V-172, V-177). Başka birinin projesinde denenmedi |
| `ykn mcp`, `ykn lsp`, GitHub eylemi ([ADR-0053](decisions/ADR-0053-connections.md)); [bağlantılar](adoption/04_connections.md) | verified in scope | `tests/integration/test_mcp_server.py`, `test_lsp_server.py`, `test_reference_clients.py`; eylem CI'da koşar (V-175). Ajanlara yararı ölçülmedi: `not validated` |
| Kuramlarda vektörler ve alanlar, kaybolmayan yoğunluklar ([ADR-0054](decisions/ADR-0054-vectors-and-fields.md)) | verified in scope | `tests/unit/test_theory_vectors.py`, `test_theory_fields.py`: ayrı bir polinom aritmetiği, 32 özdeşlik, bilinen yoğunluklar; SymPy ile kesin çözümler (V-178). Gerçek bir projede denenmedi |
| Türetimlerin Lean teoremleri, `ykn theory lean` ([ADR-0046](decisions/ADR-0046-lean-export.md)) | verified in scope | [`formal/Theories.lean`](formal/Theories.lean) CI'da derlenir; aksiyom listesi denetlenir; binlerce rastgele teorem Lean'e verildi (V-165). Yalnızca eşitlikler |
| Başka ne çıkıyor, ne eksik, ne sabit: `ykn theory laws\|missing\|constant` ([ADR-0047](decisions/ADR-0047-new-results.md)) | verified in scope | `tests/unit/test_theory_laws.py`; AI-Noether'ın on iki sistemi (V-166). Literatürde bilinmediği gösterilmiş bir sonuç yok: `not validated` |
| YKN'nin kendi iddiaları, CI'da `ykn test --strict` | verified in scope | `claims/`, `tests/claims/`: çalışmaları yargılayan on bir işlev; beklenen değerler tablolardan, elle hesaptan ve SciPy'den (V-162). Bağımsız inceleme değildir |
| Durumlarını adlandırmayan iddia, `SE4025` ([ADR-0041](decisions/ADR-0041-claims-name-their-cases.md)); kapsamda ondalık sayı ([ADR-0042](decisions/ADR-0042-decimals-in-scopes.md)) | verified in scope | `tests/integration/test_claims_name_their_cases.py`: gerçek pytest koşularıyla; `tests/unit/test_decimals.py`: kesin kesirlerle karşılaştırma; Rust ile 200.000 rastgele soruda aynı yanıt (V-156). Uncertis'in tam kaydında hiçbir destek durumu değişmedi |
| Ağ yakınsamasında limitin aralığı ([ADR-0040](decisions/ADR-0040-extrapolated-limit.md)) | verified in scope | `tests/unit/test_extrapolation.py`: kaynağın Şekil 2'si, kesin kesir aritmetiği, sayısal integral, SciPy; `benchmarks/extrapolation_coverage.py`: gerçeği bilinen 18 tür veri. Gerçek bir çözücünün ağlarıyla denenmedi |
| Monte Carlo aritmetiğinde basamak sayısının alt sınırı ([ADR-0039](decisions/ADR-0039-stochastic-arithmetic.md)) | verified in scope | `tests/unit/test_reliability.py`: kaynağın Tablo 3 ve 4'ü, benzetim, özdeş örnekler. Gerçek bir Verificarlo, Verrou ya da CADNA koşusuyla denenmedi |
| Geçerlemede güvenilirlik düzeyi ([ADR-0038](decisions/ADR-0038-confidence-level.md)) | verified in scope | `tests/unit/test_expanded.py`: GUM Tablo G.1 ve G.2, sınırları tutturan dağılımlar, benzetilmiş tekrarlı ölçümler; `tests/integration/test_verification_studies.py`: testten cümleye. Dağılım beyanı denetlenmez; gerçek bir ölçümle denenmedi |
| Koşu bildirimi, `SE4024` ([ADR-0037](decisions/ADR-0037-run-manifest.md)) | verified in scope | `tests/integration/test_run_manifests.py`: gerçek pytest koşularıyla dışarıda bırakma, atlama, bozuk dosya, yarıda kesme, bölünmüş takım, üzerinden geçilen dosya, hiç kaydedilmemiş test, silinen başarısızlık; `tests/unit/test_marks.py`: metinden okunan işaretler pytest'in topladıklarıyla aynı. `pytest-xdist` yalnızca elle, iki işçiyle denendi |
| CI'da kanıt tarifi ([şablon](templates/04_evidence_ci.md)) | verified in scope | `tests/integration/test_ci_recipe.py`: iki betik geçici bir Git deposunda; iş akışı GitHub'da denenmedi |
| Plan önce var olan kaydı onarır: `mend_record`, `run_skipped` ([ADR-0036](decisions/ADR-0036-mend-first.md)) | verified in scope | `tests/unit/test_plan.py`, `tests/integration/test_mending_records.py`; Uncertis'in tam kaydında 4.379 "yeni kanıt" adımının 4.378'i düzeldi ([deneme](adoption/uncertis_full_audit.md)) |
| Noktalardan aralığa, beyan edilen eğimle: `cover` ([ADR-0035](decisions/ADR-0035-cover-study.md)) | verified in scope | `tests/unit/test_cover.py`: örtü kararı ayrı yazılmış bir denetimle karşılaştırılır (3000 tek boyutlu, 300 çok boyutlu rastgele çalışma); `tests/integration/test_cover_records.py`: testten hükme. Eğimin doğruluğu denetlenmez |
| Üç ızgarada iki farklı inceltme oranı ([ADR-0034](decisions/ADR-0034-varying-refinement.md)) | verified in scope | `tests/unit/test_order.py`: 400 rastgele üçlüde kesin kuvvet yasası, ASME yordamının Tablo 1 örnekleri |
| Bağımsız test aralık beyan edemez, `SE4023` ([ADR-0033](decisions/ADR-0033-tested-ranges.md)) | verified in scope | `tests/unit/test_evidence_audit.py`, `tests/unit/test_pytest_plugin.py`; Rust çekirdeğinde bir birim testi. `convergence_study` ve `experimental_validation` için aynı soru sahibin kararını bekliyor |
| Hedefin parçaları üzerinden destek ([ADR-0032](decisions/ADR-0032-joined-support.md)) | verified in scope | `tests/unit/test_joined_support.py`, `tests/unit/test_regions.py`, `tests/unit/test_evidence_audit.py`; Rust çekirdeği 81 ortak vakada aynı yanıtı verir. ADR-0015'in bir kuralını değiştirir; sahibin kabulünü bekliyor |
| `diversity` çalışması (ADR-0023) | verified in scope | `tests/unit/test_diversity.py`: elle hesap, durum sayımı, benzetim; Knight–Leveson değeri %0,3 farkla |

## Fazlar

| Faz | Teslim | Sürüm | Tür |
|---|---|---|---|
| P0 | Depo iskeleti, CI, karara bağlanmış ADR'ler | — | MVP |
| P1 | Dekoratör, atıf deposu, çevrimdışı `check` | 0.1 | MVP |
| P2 | Sözleşme, statik katalog, `find` ve `show` | 0.1 | MVP |
| P3 | Kanıt kayıtları, kapsam, politika; ilk gerçek pilot | 0.1 | MVP |
| P4 | Açık işlem çizgesi ve çıktıya özgü soy | 0.2 | Genişleme |
| P5 | Dışa aktarma, soru üretimi, iş akışı şablonları | 0.2 | Genişleme |
| P6 | Sertifikalı nicel sınır | deneysel ad alanı | Araştırma |
| P7 | Etki çözümlemesi ve yeniden doğrulama planı | deneysel ad alanı | Araştırma |
| P8 | Ön kayıtlı deneyler ve makale | — | Araştırma |

```mermaid
flowchart LR
    P0 --> P1 --> P2 --> P3
    P2 --> E1p[E1 pilot deneyi]
    E1p -->|sinyal var| P8a[E1 tam deney, Makale A]
    P3 --> P8a
    P3 --> P4 --> P5
    P4 --> P6 --> P7 --> P8b[E4–E5, Makale B]
    P3 --> P7
```

v0.1'e göre iki sıra değişikliği yapılmıştır. Ajan keşif sorguları (`method find`, `method show`) P5'ten P2'ye alınmıştır, çünkü kataloğun ilk tüketicisi bu sorgulardır ve onlar olmadan kataloğun işe yaradığı gösterilemez. E1 deneyinin küçük bir pilotu P2'nin hemen ardına konmuştur: H2 hipotezi için hiçbir sinyal görülmezse P4–P7'ye yatırım yapılmadan önce kapsam daraltılır.

## Bellek fazları

Bellek katmanı ([ADR-0007](decisions/ADR-0007-product-scope.md)) kendi fazlarıyla ilerler. Adları `M` ile başlar; SDK fazlarıyla karışmaz. Öncelik bellektedir: M0 hiçbir SDK fazını beklemez.

| Faz | Teslim | Kabul | Tür |
|---|---|---|---|
| M0 | İki hafta düz dosyayla not tutma ve [ölçüm](memory/02_capture.md) | 20–50 not `check_store` ile 0 kusur; 10 sorunun notlu ve notsuz yanıt süreleri kayıtlı; kullanıcı eşiklerini önceden yazmış | Ölçüm |
| M1 | Not dosyası ayrıştırıcısı ve `check`, `show`, `why`, `impact` komutları | Prototipteki her test paket içinde geçer; bozuk dosya kusuru dosya adıyla verir; ağ erişimi yok | MVP |
| M2 | Yeniden kurulabilen dizin ve `search`; `method` notunun `method_id` ile kod kataloğuna bağlanması | Dizin silinip kurulunca bütün sorgular aynı yanıtı verir; bayat dizin `index_stale` bildirir | MVP |
| M3 | [Bağlam paketi](memory/03_store_and_retrieval.md) | Zorunlu dayanak bütçeye sığmadığında paket `partial` olur; aynı girdi aynı paketi üretir | Genişleme |

```mermaid
flowchart LR
    M0 -->|fayda ölçüldü| M1 --> M2 --> M3
    P0 --> M1
    P2 --> M2
```

M1 paket iskeletini (P0) bekler. M2'nin kod bağı statik kataloğu (P2) bekler; dizin ve arama beklemez. M0 kapısı geçilmezse not biçimi sadeleştirilir ve ölçüm yinelenir; M1'e yatırım yapılmaz. [Ertelenen teknikler](memory/04_deferred.md) hiçbir faza bağlı değildir; her biri kendi ölçüm koşuluyla açılır.

## İş paketleri

### P0: iskelet

| Paket | İçerik | Kabul |
|---|---|---|
| P0.1 | ADR-0001, 0005, 0006 karara bağlanır | Üç ADR `Kabul edildi` |
| P0.2 | `pyproject.toml`, `src/scievidence/__init__.py`, `py.typed` | `python -m build` sdist ve wheel üretir |
| P0.3 | İçe aktarma ve yan etki testi, mimari test iskeleti | Soketi ve dosya yazımı engellenmiş alt süreçte içe aktarma geçer |
| P0.4 | CI: lint, biçim, tip, test, derleme; temiz kurulum işi | Matristeki her hücre yeşil ya da gerekçeli |
| P0.5 | `tools/check_blueprint.py` CI'a bağlanır | Belgelerde 0 kusur |

### P1: atıf

| Paket | İçerik | Kabul |
|---|---|---|
| P1.1 | `_core`: kayıtlar, kimlik doğrulama, hatalar, kanonik JSON | Prototip testleri `src/` altında geçer; `prototypes/canon.py` silinir |
| P1.2 | Dekoratörler ve destek matrisi | [atıf katmanı](provenance/01_citations.md) tablosundaki her durum sınanmış |
| P1.3 | Kaynak deposu ve çevrimdışı denetim | Tanımsız anahtar, yinelenen, çelişen kayıt ayrı tanı üretir |
| P1.4 | `scievidence check --offline` | Ağ engelliyken geçer; çıkış kodları belgelendiği gibi |
| P1.5 | Çevrimiçi `refs verify` | Kesinti `unavailable`, çözülmeyen `unresolved` üretir; önbellek tarihli |
| P1.6 | Kozmos pilotu: 5–10 yöntem, kip M1 | Mevcut sayısal testler değişmeden geçer; `read` ve `pending` bilgisi korunur |

### P2: sözleşme ve katalog

| Paket | İçerik | Kabul |
|---|---|---|
| P2.1 | `MethodSpec` kaydı ve çapraz alan doğrulaması | Şema ile elle yazılmış doğrulayıcı aynı örnekleri kabul ve reddeder |
| P2.2 | Statik tarayıcı | [katalog](provenance/03_registry.md) belgesindeki tablo ve eksik listesi kapanır |
| P2.3 | Dizin kurucu ve `catalog build`, `catalog check` | İki işletim sisteminde aynı özet |
| P2.4 | Üç değerli mantık ve denetleyici kaydı | Üstveri ifadesi çalıştırılmaz; izinli olmayan denetleyici reddedilir |
| P2.5 | `method find`, `show`, `compare` | Yanıtlar şemaya uyar; sayfalama kararlı |
| P2.6 | [Ölçek kıyaslaması](benchmarks/catalog_scale.py) | Dört boyutta ölçüm raporu [V-107](VERIFICATION.md) · `verified in scope` |
| P2.7 | E1 pilotu: 8–12 görev, A ve D kolları | Protokol önceden yazılmış; sonuç ve açıklama maliyeti raporlanmış |

### P3: kanıt

| Paket | İçerik | Kabul |
|---|---|---|
| P3.1 | `Claim`, `Evidence`, `EvidenceEvent` kayıtları ve şemaları | Örnekler doğrulanır; `pass` kaydı dosyasız reddedilir |
| P3.2 | Kapsam cebiri | [kanıt](provenance/04_evidence.md) belgesindeki tablo ve sürüm aralığı kısıtı |
| P3.3 | Türetilmiş destek ve tanılar | On durumun her biri ayrı tanı |
| P3.4 | pytest eklentisi: testi `claim_id` ve kapsamla eşleyen bildirim, kanıt üretimi | Kayıt gerçek koşudan üretilir; elle yazılan kayıt `self_declared` |
| P3.5 | `evidence audit` ve iki politika | [SDK tasarımı](architecture/02_sdk_design.md) politika tablosu sınanmış |
| P3.6 | Uncertis pilotu: bir alan, kip M1 | Gerçek kanıt kayıtlarıyla `release` denetimi koşar |

### P4–P8

| Paket | İçerik | Kabul |
|---|---|---|
| P4.1 | `ScientificSession`, `ValueHandle`, olay şeması | Elle yazılmış beklenen çizgelerle eşleşme |
| P4.2 | Çıktıya özgü soy ve eksiksizlik etiketi | Çağrı düzeyi taban çizgisinden ölçülmüş fark |
| P4.3 | Dört kipte ek yük kıyaslaması | Rapor |
| P5.1 | Dışa aktarma paketi; PROV ve RO-Crate eşlemesi | Dış doğrulayıcılardan geçer ya da "kısmi" etiketlenir |
| P5.2 | Soru üretimi ve elle yazılmış iş akışı şablonları | Bilinen girdi yeniden sorulmaz |
| P6.1 | [Yinelemenin Lean ispatı](formal/Recurrence.lean) | `sorry` yok, aksiyom listesi [V-106](VERIFICATION.md) · `verified in scope` |
| P6.2 | Sertifika biçimi ve bağımsız denetleyici | Olumsuz testlerin tamamı |
| P7.1 | Olay modeli ve korumacı etki algoritması | Eklenmiş hata kümesinde kritik kaçırma sayısı raporlanmış |
| P7.2 | Plan kurucu: açgözlü ve kesin | Taban çizgileriyle karşılaştırma |
| P8.1 | Ön kayıt, kilitli görev kümesi, değerlendirici | Protokol özeti zaman damgalı |
| P8.2 | Deneyler ve çözümleme | Çıktılar tek komutla yeniden üretilir |

## Kapılar

| Kapı | Koşul |
|---|---|
| G0 | Wheel ve sdist temiz ortamda kurulur; lint, tip ve test yeşil; içe aktarmanın yan etkisi yok; ad ve lisans kararı kayıtlı |
| G1 | Dekoratör aynı nesneyi döndürür ve imzayı korur; en az bir olumsuz test her tanı için var; sıcak yol ek yükü ölçülmüş ve raporlanmış; pilot bulguları yazılmış |
| G2 | Tarayıcı içe aktarmada hata veren modülü çalıştırmadan dizinler; özet uyuşmazlığı yakalanır; desteklenmeyen bildirim `unsupported` olur; `unknown` hiçbir yolda `compatible` üretmez |
| G3 | Sürüm ya da özet uyuşmazlığında kanıt `stale`; test dosyasının varlığı kanıt sayılmaz; bir pilot projede gerçek kayıtlarla denetim koşmuş |
| G4 | Dallanma ve kullanılmayan çağrı durumlarında çağrı düzeyi iz ile çıktı soyu arasındaki fark ölçülmüş; kapsam dışı Python için `incomplete` |
| G5 | Dışa aktarılan paket dış doğrulayıcıdan geçer ya da kısmi olarak etiketlidir; gidiş-dönüşte kimlik, sayı ve iptal bilgisi korunur; yanıtlar sınır ve sayfalama taşır |
| G6 | Sertifikalı sınırın bütün ön koşulları açık; belirsiz dal ya da tanım kümesinde `unknown`; denetleyici olumsuz testlerin tamamını reddeder |
| G7 | Seçilen test kümesi geçse de destek yoksa yeşil durum yok; zorunlu tam takım taban çizgisi korunur; sertifikalı profilde yanlış negatif yok |
| G8 | Ölçülen başarısızlıklar, ek yük ve olumsuz sonuçlar raporda; özgünlük iddiaları literatür taramasıyla sınırlı; en az iki alan ve bir dış paket |

v0.1'de G5 tanımlı değildi.

## Daraltma ve durdurma ölçütleri

Aşağıdaki gözlemlerden biri yapılırsa ilgili iş durdurulur ya da kapsamı daraltılır; karar bir ADR ile kaydedilir.

| Gözlem | Karar |
|---|---|
| P1.6 pilotunda dekoratör, hedef kütüphanenin mevcut testlerini ya da içe aktarma davranışını bozuyor | O kütüphanede M0'a dönülür |
| P2.7 pilotunda D kolu A koluna göre ne başarıda ne belirteç tüketiminde fark gösteriyor ve yöntem başına açıklama maliyeti yüksek | H2 daraltılır; P5.2 ve tam E1 ertelenir; SDK denetim aracı olarak konumlanır |
| P3.6 pilotunda yöntemlerin çoğu için bağımsız oracle üretilemiyor | Kanıt gereksinimleri yeniden tasarlanır; `release` politikası yalnızca kapsanan alt küme için uygulanır |
| P4.2'de açık çizge kurmak gerçek bir hesapta kullanılamayacak kadar zahmetli | P4 araştırma ad alanına alınır; P6–P7 yalnızca sentetik çizgelerde sürer |
| P6.1'de ispat makul çabayla kapanmıyor | Sınır `heuristic` olarak sunulur; sertifika iddiası bırakılır |
| Literatür taraması H3 ya da H4'ün karşılandığını gösteriyor | Makale B bırakılır ya da açık kalan dar soruya indirilir |

"Yüksek", "çoğu" ve "makul" eşikleri ilgili iş paketi başlamadan önce sayıyla yazılır; sonuç görüldükten sonra belirlenmez.

**P4.2 için ilk gerçek ölçüm (13 Aralık 2026).** [Uncertis iz pilotu](adoption/uncertis_trace.md) açık çizgeyi bir Uncertis hesabında kurdu: çıktılar bit düzeyinde aynı kaldı, ek yük gürültüden ayrılmadı, akış 27 satırdan 63 satıra çıktı. Yedi çıktının hiçbirinin izi eksiksiz değildi (kütüphane içi çağrılar görünmüyordu; aynı gün eklenen `observe_calls` bunları ek yükü gürültü içinde kalarak adlandırıyor, ama izi eksiksiz yapmıyor) ve etki çözümlemesinde kaçırmayı önleyen iz değil, elle yazılmış `x_dependency_files` listeleriydi. "Kullanılamayacak kadar zahmetli" için önceden yazılmış sayısal eşik olmadığından durdurma ölçütü **karar verilemez** durumdaydı. Depo sahibi eşiği aynı gün [ADR-0012](decisions/ADR-0012-p4-stop-threshold.md) ile yazdı: kullanıcı listesi olmadan kaçırma en çok yüzde 10, yanlış alarm en çok yüzde 50, yalnızca uygulayıcıdan bağımsız, önceden kaydedilmiş bir ölçümde. O ölçüm yapılana kadar P4.2 `pending`.

## İlk sürüm ve ertelenenler

0.1 sürümü P1–P3'ü içerir: atıf, statik katalog, sözleşme, kanıt denetimi. 0.2 sürümü izleme ve dışa aktarmayı ekler. Nicel sınır ve plan kurucu `scievidence.experimental` ad alanında kalır ve kararlılık sözü taşımaz.

MVP koşulu olmayanlar: keyfî Python için program dilimleme, CUDA ve JAX izi, otomatik fizik ispatı, tam anlamsal planlayıcı, dağıtık soy, evrensel ontoloji ve geri çekme izleme. Bunlar gerçek kullanıcı ihtiyacı ve güvenilirlik kanıtı ortaya çıktığında değerlendirilir.

## Riskler

| Risk | Erken işaret | Azaltma |
|---|---|---|
| Açıklama (annotation) maliyeti faydayı aşar | Pilotta yöntem başına süre | Maliyet P1.6'dan itibaren ölçülür; M0 ile kademeli başlanır |
| Üstveri koddan kayar | `catalog check` uyuşmazlıkları | Özet denetimi CI'da; sözleşme ile docstring tutarlılık testi |
| Yanlış üstveri güven yaratır | İncelemede bulunan hatalı sözleşmeler | Örneklemeli bağımsız inceleme; güven düzeyleri |
| Tek geliştirici, kendi depoları | Dış pakette uyarlama güçlüğü | P3'ten sonra bir dış paket pilotu |
| Ajan modelleri deney sırasında değişir | Kollar arasında sürüm farkı | Model kimliği sabitlenir; koşular kısa pencerede yapılır |
| Araştırma hedefleri MVP'yi geciktirir | P4–P7 işleri P1–P3'e sızar | Deneysel ad alanı; 0.1 kapsamı sabit |
