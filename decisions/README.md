# Mimari karar kayıtları

[ADR-0013](ADR-0013-condition-solver.md) koşullara nicel kısıt alanı ve isteğe bağlı z3 çözücüsü ekler (kabul edildi ve uygulandı, 13 Aralık 2026).
[ADR-0014](ADR-0014-quantity-identity.md) kısıt değişkenlerinin kimliğini addan değil bildirilen nicelikten alır (şema 1.2), ADR-0013'ün "adla eşleşir" hükmünün yerine geçer (kabul edildi ve uygulandı, 14 Aralık 2026).
[ADR-0015](ADR-0015-verification-coverage.md) bir iddianın hedef kapsamını senaryolara bölüp her senaryoyu kapsayan kaydı ve kanıt biçimini raporlar, `ykn verification` (kabul edildi ve uygulandı, 14 Aralık 2026).
[ADR-0016](ADR-0016-mutation-adequacy.md) testlerin yanlış bir formülü fark edip etmeyeceğini yöntemi projenin kopyasında mutasyona uğratarak ölçer, `ykn verification adequacy` (kabul edildi ve uygulandı, 14 Aralık 2026).
[ADR-0017](ADR-0017-trace-package-versions.md) koşu izine içe aktarılan dağıtımların sürümlerini ayrı bir `packages` alanında yazar ve `trace diff` koşullarına ekler; değişen kodun dağıtımı dışarıda kalır (önerildi, uygulanmadı: `tracing` katmanının `importlib` yasağı için sahibin kararı bekleniyor, 14 Aralık 2026).
[ADR-0057](ADR-0057-slips.md) kodun kendisiyle çeliştiği yerleri formül bilmeden bulur ve soru olarak sorar: `ykn slips` (önerildi ve uygulandı, 28 Aralık 2026).
[ADR-0056](ADR-0056-reading-in-part.md) işlevin okunamayan parçasını adıyla bırakıp gerisini okur; `ykn docs` yalnızca bu parça ne olursa olsun geçerli olanı söyler: `ykn read --in-part` (önerildi ve uygulandı, 28 Aralık 2026).
[ADR-0055](ADR-0055-docstring-formulas.md) işlevin açıklamasındaki formülü okur ve kodun hesapladığıyla rastgele girdilerde karşılaştırır: `ykn docs` (önerildi ve uygulandı, 27 Aralık 2026).
[ADR-0054](ADR-0054-vectors-and-fields.md) kuramlara vektörleri ve yere göre değişen büyüklükleri ekler: `dot`, `cross`, `norm`, `grad`, `div`, `curl`; `constant` alanlarda kaybolmayan yoğunlukları akışlarıyla bulur (önerildi ve uygulandı, 27 Aralık 2026).
[ADR-0053](ADR-0053-connections.md) komutların yanıtlarını ajana, düzenleyiciye ve GitHub'a taşır: `ykn mcp`, `ykn lsp`, `action.yml` (önerildi ve uygulandı, 26 Aralık 2026).
[ADR-0052](ADR-0052-formula-study.md) bir iddiayı aralığın tamamı için, kaynağı okuyarak gösterir (önerildi ve uygulandı, 26 Aralık 2026).
[ADR-0051](ADR-0051-theory-code-chain.md) bir işlevin hesapladığını kuramdan türetir ve varsayımdan iddiaya kadar bütün kayıtları tek çizgede bağlar: `ykn theory code`, `ykn why`, `ykn impact` (önerildi ve uygulandı, 26 Aralık 2026).
[ADR-0050](ADR-0050-reading-code.md) bir işlevin formülünü kaynağından okur, makaledeki formülle kesin cebirle karşılaştırır ve yuvarlama hatasını sınırlar: `ykn read` (önerildi ve uygulandı, 26 Aralık 2026).
[ADR-0049](ADR-0049-rounding-bounds.md) bir işlem listesinin kayan noktalı sonucunun kesin değerden en çok ne kadar şaşabileceğini, verilen aralıktaki bütün girdiler için ispatlar (önerildi ve uygulandı, 26 Aralık 2026).
[ADR-0048](ADR-0048-commands-package.md) komut satırını konu başına bir modüle böler ve yalnızca istenen komutun kodunu yükler; komutlar, seçenekler ve çıktılar değişmez (önerildi ve uygulandı, 26 Aralık 2026).
[ADR-0047](ADR-0047-new-results.md) aynı varsayımlardan başka ne çıktığını, çıkmayan bir sonuç için ne eklenmesi gerektiğini ve neyin sabit kaldığını arar; listeye yalnızca türetimi denetlenmiş yasa girer ve hiçbirine "yeni" denmez: `ykn theory laws`, `missing`, `constant` (önerildi ve uygulandı, 25 Aralık 2026).
[ADR-0046](ADR-0046-lean-export.md) eşitliklerin türetimini Lean teoremi olarak yazar; örneklerin teoremleri CI'da derlenir (önerildi ve uygulandı, 25 Aralık 2026).
[ADR-0045](ADR-0045-theories.md) kuramsal bir sonucun hangi varsayımlardan çıktığını denetlenen bir türetimle gösterir; her varsayımın rolünü, tutmadığında sonucun ne kadar şaştığını ve söylenmeden kabul edileni yazar: `ykn theory check`, `needs`, `page` (önerildi ve uygulandı, 25 Aralık 2026).
[ADR-0044](ADR-0044-dependence-graph.md) projenin işlevlerini, neyin neye dayandığını ve neyin gösterildiğini tek bir çizgede gösterir: `ykn graph`, metin, sayfa ya da resim olarak; ayar istemez, proje kodunu çalıştırmaz (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0043](ADR-0043-first-claim.md) ilk iddiaya giden yolu kurar: `ykn start` üç soruyla iddiayı ve testini yazar, beklenen değeri kişiye bırakır; `ykn test` koşar ve neyin gösterildiğini söyler (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0042](ADR-0042-decimals-in-scopes.md) kapsamda ondalık sayı yazılmasını sağlar: yazar `0.1` yazar, kayıt `"0.1"` tutar ve onda bir olarak karşılaştırır; `set` içindeki dizge metindir (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0041](ADR-0041-claims-name-their-cases.md) hangi durumlar için kurulduğunu söylemeyen iddianın testle desteklenmesini önler (`SE4025`); sözleşme kapsam yazabilir, işaret testin gözlediğini kullanır, yan dosya kod özetini taranan koddan alır (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0040](ADR-0040-extrapolated-limit.md) ağ yakınsamasından bulunan limitin aralığını, tek model seçmek yerine veriye uyan bütün modellerden ve yakınsamama olasılığından hesaplar; `gauss_richardson` artık kullanılan değeri de sorar (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0039](ADR-0039-stochastic-arithmetic.md) Monte Carlo aritmetiğinde anlamlı basamak sayısını örneklem belirsizliğiyle alttan sınırlar ve özdeş örneklerin yuvarlama yüzünden kabul edilmesini kapatır (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0038](ADR-0038-confidence-level.md) geçerleme çalışmasının güvenilirlik düzeyini ve hata dağılımını beyan etmesini ister; tek standart sapmayla geçen karşılaştırma artık `verified` değildir (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0037](ADR-0037-run-manifest.md) kayıtlı her koşunun işaretli testlerin ne olduğunu bildirmesini sağlar; dışarıda bırakılan ya da atlanan test `SE4024` ile görünür (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0036](ADR-0036-mend-first.md) planın yeni kanıttan önce sayılmayan kaydı onarmasını ve atlanan testi koşmayı istemesini sağlar; bulgu Uncertis'in bütün test takımının denetiminden geldi; ADR-0015'in adım listesini genişletir (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0035](ADR-0035-cover-study.md) noktalarda bulunan marjlarla beyan edilen eğimi birleştirip özelliği bütün bir kutuda gösteren `cover` çalışmasını tanımlar (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0034](ADR-0034-varying-refinement.md) üç ızgaralı çözüm doğrulamasında iki farklı inceltme oranına izin verir (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0033](ADR-0033-tested-ranges.md) bağımsız testin aralık beyan etmesini kapatır; eski günlükteki böyle bir geçen kayıt okunur ama sayılmaz, `SE4023` (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0032](ADR-0032-joined-support.md) hedefin her parçası kendi kayıtlarıyla gösterilen iddiayı destekler; durum başına yazılmış testler ve çalışmalar artık sayılır; ADR-0015'in "kayıtlar hiçbir zaman birleştirilmez" hükmünün yerine geçer (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0031](ADR-0031-test-skeletons.md) kanıt boşluğundan test iskeleti üreten komutu ekler ve planın, izlendiğinde iddiayı desteksiz bırakan adımlarını düzeltir (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0030](ADR-0030-assurance-case.md) iddialar hakkındaki şüphelerin kaydını ve denetim raporundan üretilen güvence vakasını (GSN) ekler (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0029](ADR-0029-composition.md) bileşen iddialarından bütünün iddiasını çıkaran bileşim belgesini, kesin aritmetikle denetimini ve `ykn verification compositions` komutunu ekler (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0028](ADR-0028-log-checkpoints.md) kaydı, ham dosyası ya da testi silinen başarısızlığın sayılmaya devam etmesini, günlüğün kontrol noktalarını ve dışarıda saklanan başı ekler (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0027](ADR-0027-monitoring.md) kullanımdaki modelin artıklarını her adımda geçerli bir değişiklik saptayıcısı ve güven aralığıyla izleyen `monitor` çalışmasını, süre sonunu ve `--as-of` seçeneğini ekler (önerildi ve uygulandı, 22 Aralık 2026).
[ADR-0026](ADR-0026-goal-oriented.md) adjoint kodu özdeşlikle (`adjoint`), yönlü türevi Taylor kalanıyla (`taylor`) ve kesin değeri bilinmeyen hedef niceliğin hata kestirimini ızgaralar arası tutarlılıkla (`goal`) sınar (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0025](ADR-0025-rechecked-certificates.md) denetimin tam sayı aritmetiğiyle yeniden denetlediği `certificate` çalışmasını ekler (doğrusal sistem, pozitif tanımlılık, Lyapunov kararlılığı, özdeğer, doğrusal program) ve kapsamlı profilin `rigor: checked` düzeyini doldurur (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0024](ADR-0024-falsification.md) bir kutuda karşı örnek arayan `falsify` yardımcısını ve `falsification` çalışmasını ekler; denetim girdileri yeniden üretir, başarısızlık oranını kesin binom sınırıyla sınar ve karşı örneğin yerini kullanır (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0023](ADR-0023-common-causes.md) bağımsız testin oracle bağımsızlığını beyan etmesini ister (`SE4017`), tek bir paylaşılan bağımlılığa dayanan desteği bildirir (`SE4018`), geri çekilen bir varsayıma dayanan kayıtları saymaz, `ykn verification assumptions` ve `diversity` çalışmasını ekler (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0022](ADR-0022-refuting-failures.md) hedef kapsamın içinde kalan bir kaydı, hedefi örtmese de iddiaya karşı sayar; aralık üzerindeki iddiayı artık tek nokta çürütür, yeri bilinmeyen başarısızlık `review_required` yapar (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0021](ADR-0021-scoped-assurance.md) güvence profilini iddianın kapsamı üzerinde kayıt kapsamlarının tam birleşimiyle verir (`full`, `partial`, `unknown`, `open`, `failing`, `disputed`), `verification assertable --require` kapısını ekler; V&V 20 ve NEES çalışmaları bağımsızlık ya da ilişki beyanı ister, beyan yoksa hüküm `conditional` ve `SE4016` (kabul edildi ve uygulandı, 25 Aralık 2026).
[ADR-0020](ADR-0020-assurance-profile.md) denetimin ham sayıdan yeniden hesapladığı on üç güvenilirlik çalışması (metamorfik ilişki, değişmez, duyarlık, Monte Carlo aritmetiği, CRPS ve enerji skoru, NEES/NIS, SBC, uyarlamalı kapsama, hata kestirimi etkinliği, rigoröz aralık, çok koşullu geçerleme, olasılıksal Richardson) ve sekiz boyutlu güvence profili ekler (kabul edildi ve uygulandı, 25 Aralık 2026).

[ADR-0019](ADR-0019-modern-vv.md) dört ve daha çok ızgarada en küçük kareler GCI'sını (Eça ve Hoekstra 2006) ve ölçüme karşı geçerlemeyi (ASME V&V 20 karşılaştırma hatası, alan ölçütü) ekler; `validated` basamağı artık doğrulanmış bir geçerleme çalışması ister (kabul edildi ve uygulandı, 25 Aralık 2026).

[ADR-0018](ADR-0018-order-verification.md) yakınsama ve belirsizlik çalışmalarının ham verisini koşu dosyasına koyar ve hükmü denetimde yeniden hesaplar: MES ve MMS ile gözlenen mertebe, üç ızgarada Richardson ve GCI, MMU ile kapsama; iddia başına V&V basamağı verir (kabul edildi ve uygulandı, 25 Aralık 2026; MMA kaynağı bekleniyor).

[ADR-0011](ADR-0011-linked-workspaces.md) proje sınırlarını, SDK notlarının
ortak kullanımını, kanıt makbuzlarını ve belirteç sayımını tanımlar.

[ADR-0010](ADR-0010-native-workspace.md) Rust çalışma alanı ve Uncertis için uygulanıyor.
Bu alanın depolama ve dil kararı 0008 ve 0009'dan ayrılır. Aşağıdaki tablo ilk önerileri korur.

Depo sahibi 13 Aralık 2026'da tablodaki bütün kararları kabul etti (ADR-0007'nin ad kısmı 11 Aralık'tan beri kabul edilmişti) ve P4.2 eşiğini [ADR-0012](ADR-0012-p4-stop-threshold.md) ile yazdı. Her biri v0.1'de açık bırakılmış ya da belgeler arasında çelişen bir noktayı kapatmak için yazılmıştır. Onaylanan karar `Kabul edildi` durumuna geçer; değişen karar düzenlenmez, yeni bir ADR onun yerine geçer ([SSS-DOC-003](../standards/05_docs_governance.md)).

| ADR | Karar | Öneri | Engellediği faz |
|---|---|---|---|
| [0001](ADR-0001-name-and-license.md) | Paket adı ve lisans | Ad YKN / `ykn` (ADR-0007); lisans BSD-3-Clause — **kabul edildi** | P0 |
| [0002](ADR-0002-integration-modes.md) | Kütüphaneler SDK'ya nasıl bağlanır | Üç kip; sıfır bağımlılıklı kütüphanede kopyalanan shim — **kabul edildi** | P1 |
| [0003](ADR-0003-catalog-storage.md) | Katalog depoya işlenir mi | İşlenmez; CI'da üretilir, sürümle dağıtılır — **kabul edildi** | P2 |
| [0004](ADR-0004-canonical-json.md) | Özet için kanonik JSON | Kısıtlı profil; JCS iddiası yok — **kabul edildi** | P1 |
| [0005](ADR-0005-python-support.md) | Python destek matrisi | `>=3.11`; CI'da 3.11–3.15 — **kabul edildi** | P0 |
| [0006](ADR-0006-build-backend.md) | Derleme arka ucu ve bağımlılık grupları | setuptools `>=77.0.3`; `[dependency-groups] dev` — **kabul edildi** | P0 |
| [0007](ADR-0007-product-scope.md) | Ürün adı ve kapsamı | Ad YKN; üç katman tek veri modelinde, paket adı `ykn` — **kabul edildi** | M0 |
| [0008](ADR-0008-notes-as-files.md) | Notlar nerede yetkilidir | Git'teki dosyalar; SQLite yeniden kurulan dizin — **kabul edildi** | M1 |
| [0009](ADR-0009-python-first.md) | Bellek çekirdeğinin dili | Python; yerel dil yalnızca ölçülen darboğaz için — **kabul edildi** | M1 |

P0 ve P1'i engelleyen kararların hepsi kabul edilmiştir.
