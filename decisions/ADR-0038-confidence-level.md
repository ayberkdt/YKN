# ADR-0038: Geçerlemede güvenilirlik düzeyi

Durum: Kabul edildi (2026-12-25; 2026-12-23'te önerildi ve uygulandı) · Tarih: 2026-12-23 · Karar sahibi: depo sahibi

## Bağlam

`validation` çalışması benzetim ile ölçümü `E = S − D` farkı ve `u_val` belirsizliğiyle karşılaştırır ([ADR-0019](ADR-0019-modern-vv.md)). `|E| + u_val ≤ required` olduğunda hüküm `verified` idi.

`u_val`, birleşik hatanın tek standart sapmasıdır. Hata normal dağılıyorsa model hatası üç karşılaştırmanın birinde `E ± u_val` aralığının dışında kalır. Dağılım hakkında bir şey bilinmiyorsa aralık hiçbir olasılık göstermez. YKN bunu ne soruyor ne de rapora yazıyordu: `verified` hükmünün hangi olasılıkla doğru olduğu bilinmiyordu.

Ölçüm belirsizliği az sayıda tekrardan kestirildiğinde aralık daha da dardır. Beş ölçümün ortalaması için `1,96·u` genişliği %95 değil yaklaşık %88 kapsar.

Aynı incelemede ikinci bir kusur bulundu. Bileşimde ve parçalı destekte yazılan ortak olasılık ([ADR-0029](ADR-0029-composition.md), [ADR-0032](ADR-0032-joined-support.md)), `confidence` alanı olan her çalışmayı "en çok `1 − c` olasılıkla yanlış" sayıyordu. `nees` bir hipotez testidir; bu testi geçmek süzgecin tutarlı olma olasılığını vermez. Kovaryansını yarısı kadar bildiren bir süzgeç, üç koşuyla %95 düzeyindeki testi geçebilir.

## Kaynaklar ve okunma derecesi

Hepsi sayfanın kendisinden okundu. Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "Dokuzuncu tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Dowding, "Overview of ASME V&V 20-2009", SAND2016-5342C | Slayt 14–17 | `u` bir standart sapma kestirimidir, bilinen hatalar giderilmiş sayılır; `u_val`, `δ_num + δ_input − δ_D` bileşiminin standart sapmasıdır |
| Coleman, "An Overview of ASME V&V 20" | Slayt 24–25 | Model hatasını belirli bir olasılıkla içeren aralık için hata dağılımı varsayılır ve `u_val` bir katsayıyla genişletilir: `U = k·u_val` |
| JCGM 100:2008 (GUM) | Bölüm 6.2–6.3 (s. 23–24), Ek G (s. 70–78) | Genişletilmiş belirsizlik (denklem 18), normal dağılımın katsayıları (Tablo G.1), Student katsayısı (denklem G.1d, Tablo G.2), etkin serbestlik derecesi (denklem G.2b) |
| Pukelsheim, "The Three Sigma Rule", The American Statistician 48, 1994 | Bölüm 1 ve denklem 4 | Bienaymé–Chebyshev ve Vysochanskiĭ–Petunin eşitsizlikleri |

V&V 20'nin kendisi açılmadı.

## Karar

1. **İki beyan.** `validation` ve `validation_set` çalışmaları iki yeni alan alır: `confidence` (güvenilirlik düzeyi `p`, 0,5 ile 0,999999 arasında) ve `error_distribution` (üç hatanın bileşimi hakkında ne bilindiği). Katsayıyı denetim hesaplar:

    | `error_distribution` | Beyan edilen | `k` | `p = 0,95` için `k` |
    |---|---|---|---|
    | `normal` | Birleşik hata normal dağılır | Normal dağılımın iki yanlı niceliği | 1,96 |
    | `unimodal` | Dağılımın tek tepesi vardır | `p ≥ 5/6` ise `2/(3√(1−p))`, değilse `2/√(4−3p)` | 2,98 |
    | `any` | Yalnızca standart sapma bilinir | `1/√(1−p)` | 4,47 |

    Üçünde de hatanın ortalaması sıfırdır: bilinen hatalar düzeltilmiştir.

2. **Az sayıda ölçüm.** `degrees_of_freedom`, az gözlemden kestirilen belirsizliklerin serbestlik derecesini verir: beş tekrarın ortalaması için `{"u_measured": 4}`. Ötekiler tam bilinir sayılır (GUM G.4.3). Denetim etkin serbestlik derecesini Welch–Satterthwaite formülüyle kesin aritmetikle hesaplar, bir alt tam sayıya indirir ve `k`yi Student dağılımından alır. Formül bağımsız bileşenler ve normal dağılım içindir; başka bir beyanla birlikte verilirse çalışma `invalid` olur.

3. **Hüküm.** `|E| + k·u_val ≤ required` ise `verified`. Rapor `coverage_factor`, `expanded_uncertainty`, `confidence` ve `error_distribution` değerlerini taşır. Model hatasının sıfırdan ayırt edilip edilemediği de genişletilmiş aralığa göre yazılır.

4. **Beyan yoksa `conditional`.** Düzey söylemeyen çalışmada `k = 1` alınır ve hüküm `verified` olmaz ([ADR-0021](ADR-0021-scoped-assurance.md)'in kuralı, `SE4016`): kayıt `development`ta uyarıyla sayılır, `release`te sayılmaz.

5. **Birden çok koşul.** `validation_set` çalışmasında `confidence`, bütün aralıkların birden tutma olasılığıdır. `n` koşulun her biri `1 − (1 − p)/n` düzeyinde hesaplanır. Bu, koşulların bağımsızlığını varsaymaz.

6. **Düzey cümlede geçer.** `ykn verification assertable`, dayandığı kayıtlar bir olasılıkla tutuyorsa bunu izin verdiği cümleye ekler: "It rests on 1 statistical record(s), which all hold with probability at least 0.95." `verification coverage` ve güvence vakası da düzeyi yazar.

7. **Testler ortak olasılığa girmez.** Ortak olasılık yalnızca bir aralığın ya da sınırın düzeyini bildiren çalışmalardan hesaplanır; `nees` bunlardan değildir.

## Reddedilen seçenekler

- **`k = 2` varsayımı:** GUM bunu yaklaşık normal hata ve yeterli serbestlik derecesi için önerir (6.3.3). Varsayılan yapılsaydı iki koşul da raporda görünmezdi.
- **Katsayıyı yazara yazdırmak:** `k = 2`nin hangi olasılığa karşılık geldiği dağılıma bağlıdır. Yazar düzeyi ve dağılımı söyler, katsayıyı denetim hesaplar.
- **Eski kayıtları `verified` bırakmak:** hükmün anlamı kaydın yaşına göre değişirdi.
- **0,5'in altındaki düzeyler:** aralığın dışı daha olası olurdu. 0,999999'un üstü ise kimsenin bilmediği dağılım kuyruklarına dayanır (GUM G.1.2).

## Kapsam dışı ve açık kalanlar (`pending`)

- Dağılım beyanı denetlenmez. Emin olmayan yazar `unimodal` ya da `any` seçer; aralık genişler.
- `u_num` standart belirsizlik olarak istenir. GCI bir standart belirsizlik değildir. V&V 20'nin bu dönüşüm için ne önerdiği okunmadı; dönüşümü yazar yapar.
- İlişkili hatalarda etkin serbestlik derecesi hesaplanmaz.
- `area` ve `crps` gibi ölçütlerin örneklem belirsizliği hükme girmez.
- Geçen bir `nees` testinin yanlış bir süzgeci yakalama olasılığı hesaplanmaz.

## Geri alma

Hesap `ykn.evidence.expanded` modülündedir ve iki yargıç işlevi onu çağırır. Denetim hükmü kayıttaki ham sayılardan her seferinde yeniden hesapladığı için geri alma kayıtları değiştirmez.

## Sonuçlar

- Yeni bağımlılık yoktur. `observe_validation` üç isteğe bağlı alan aldı; test iskeleti ikisini boş bırakıp yazardan ister.
- Davranış değişikliği: düzey söylemeyen eski `validation` ve `validation_set` kayıtları `conditional` olur. Uncertis'in 9.248 kaydında böyle bir çalışma yoktur.
- Kanıt: `tests/unit/test_expanded.py`: GUM'un Tablo G.1 ve G.2 değerleri, sınırları tam tutturan dağılımlar, 4.000 rastgele tek tepeli dağılımın kesin kuyrukları ve benzetilmiş tekrarlı ölçümler; `tests/integration/test_verification_studies.py`: testten hükme ve cümleye.
