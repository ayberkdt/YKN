# Hedefe yönelik nicel kanıt (araştırma modülü)

Bu modül MVP koşulu değildir. Amacı, belirli bir ilgi niceliği (QoI) için doğrulanmış yerel hata sınırlarını hesap çizgesi boyunca yayarak korumacı bir sınır üretmek ve bu sınırı kanıt kayıtlarına bağlamaktır. Hata yayılımı, eşlenik (adjoint) yöntemler ve aralık çözümlemesi yerleşik yöntemlerdir; yeni teorem iddia edilmez. Olası katkı, sınırın sürümlü ve kapsamlı kanıtlara bağlanması ve kanıt değişince yeniden değerlendirilebilmesidir.

## Yineleme ve hipotezleri

Döngüsüz bir hesap çizgesinde her `v` düğümü ideal bir `f_v` işlevini `f̂_v` ile uygular. `x_v` ideal, `x̂_v` hesaplanan değer, `E_v = ‖x̂_v − x_v‖` hatadır.

- **H1 (çizge).** Çizge sonlu ve döngüsüzdür; her düğümün ebeveynleri bellidir ve başka bağımlılığı yoktur.
- **H2 (yerel hata).** Her `v` için bir `D_v` kümesi ve `ε_v ≥ 0` vardır: `D_v` içindeki her girdi `z` için `‖f̂_v(z) − f_v(z)‖ ≤ ε_v`.
- **H3 (Lipschitz).** Her `v` ve her ebeveyn `u` için `L_vu ≥ 0` vardır: `D_v` içindeki her `z`, `z′` için `‖f_v(z) − f_v(z′)‖ ≤ Σ_u L_vu ‖z_u − z′_u‖`.
- **H4 (kapsama).** İdeal ve hesaplanan girdi vektörlerinin ikisi de `D_v` içindedir.

Bu hipotezler altında üçgen eşitsizliği yinelemeyi verir:

$$E_v = \lVert \hat f_v(\hat z) - f_v(z)\rVert \le \lVert \hat f_v(\hat z) - f_v(\hat z)\rVert + \lVert f_v(\hat z) - f_v(z)\rVert \le \varepsilon_v + \sum_{u \in pa(v)} L_{vu} E_u .$$

Kök düğümlerin hatası `E_r` girdi olarak verilir. Topolojik sırayla tümevarım `B_v = ε_v + Σ L_vu B_u` değerinin `E_v` için üst sınır olduğunu gösterir. [Lean ispatı](../formal/Recurrence.lean) bu toplamın üstünde kalan bütçeleri de kapsar.

Hipotezler uygulamada şunları gerektirir. `L_vu` çıktı birimi bölü girdi birimi taşır ve hatalar aynı normda ölçülür; bu norm üçgen eşitsizliğini sağlamalıdır, çünkü yukarıdaki türetme ona dayanır (göreli hata, örneğin, bir fark normu değildir ve sağlamaz). H3'ün ayrı ayrı kısmi sabitlerle yazılabilmesi için `D_v` çarpım kümesi ya da dışbükey olmalıdır. Pertürbasyon bir dalı aşabiliyorsa H4 doğrulanmış dal kapsamasıyla gösterilir; gösterilemiyorsa sonuç `unknown`dur. Sonsuz ya da taşan değer `unbounded` ya da `unknown` raporlanır (`SE6002`); iyimser bir sonlu değere çevrilmez.

## P6.1 yineleme ispatı

`formal/` dizininde `lake build` çalıştırılır. Lean 4.33.1 yalnızca `Init` modülünü kullanır. `#guard_msgs` her derlemede teorem ve rasyonel aritmetik yardımcı ispatının aksiyom listelerini denetler. Kayıt [V-106](../VERIFICATION.md) içindedir.

| Matematiksel koşul | `YKN.recurrence` içindeki karşılığı |
|---|---|
| H1 | Düğümler `Fin n` ile numaralanır. Her ebeveynin sıra numarası daha küçüktür. `ValidAt.input` girdi hatası için doğrudan bir üst sınır ister. |
| H2 | `ValidAt.step` içindeki `localError` her geçerli atamada yaklaşık ve ideal işlemin uzaklığını sınırlar. `ideal` ve `computed` bu işlevleri iki yürütmenin değerlerine bağlar. |
| H3 | `lip` yalnızca sayılan ebeveynlerin uzaklıklarını kullanır. `weighted_mono` negatif olmayan katsayılarla her ebeveyn hatasının yerine üst sınırını koyar. |
| H4 | `D`, ebeveyn girdilerine ait bölgenin tam atamalar üzerindeki karşılığıdır. Hem `coveredX` hem `coveredY` gerekir. |
| Sonuç | Düğüm uzaklığının üçgen eşitsizliği, `Laws` sıralama kuralları ve her işlemde `ε + Σ L B ≤ B_v` altında her düğümde `E_v ≤ B_v` elde edilir. |

[Comparison.lean](../formal/Comparison.lean) denetleyicinin karşılaştırma kuralını teoreme bağlar: tam hesaplanan ya da yukarı yuvarlanan sınır `ValidAt.step` bütçesini sağlar (`budget_of_computed`, `budget_of_rounded_up`) ve her düğümde hesaplanan sınır beyan edilenden büyük değilse hata beyan edilen sınırın altındadır (`within_claim`, `Rat` için `within_claim_rat`). Bu lemmalar Python kodunun bu kuralı doğru uyguladığını göstermez; denetleyicinin sağlamlık ispatı değildir. `Alignment.lean` değiştirilmedi, çünkü özeti `native/crates/kernel/src/recurrence.json` içinde sabitlidir.

Her düğümün değer tipi ve uzaklığı ayrı seçilebilir. Hatalar ve katsayılar ortak bir sayı tipindedir. `YKN.ratLaws` sıralama kurallarını `Rat` için sağlar. Bir uygulama normu, birimleri, isimlerin sıra numaralarına eşlenmesini ve atamaların yürütmeyle uyuştuğunu ayrıca gerekçelendirmelidir. Teorem kayan nokta işlemlerini, Python kodunu, JSON okuyucusunu veya dışa yuvarlamanın doğru yapıldığını doğrulamaz.

### SSS-PRV-008: Sertifikalı sınır bağımsız denetleyiciden geçer

- MUST: `deterministic_certified` türündeki her sınır bir sertifikayla gelir ve sertifika, sınırı üreten koddan bağımsız bir denetleyiciyle doğrulanır.
- MUST: Sınır aritmetiği yuvarlama hatası üretmez: rasyonel aritmetik ya da dışa doğru yuvarlanan aralık aritmetiği kullanılır. İkili kayan noktalı girdi reddedilir.
- MUST: Denetleyici şunları reddeder: negatif `ε` ya da `L`, eksik düğüm, sarkan ebeveyn, döngü, hesaplanan değerden küçük beyan edilmiş sınır.
- MUST: Sertifikadaki her `ε_v` ve `L_vu`, kapsamı sertifikanın tanım kümesini içeren bir kanıt kaydına başvurur; başvurusu olmayan değerle sertifika `heuristic` olur.

Aritmetik ve yapı denetimi `fractions.Fraction` ile iki ayrı modülde uygulanmıştır (P6.2): üretici `src/ykn/experimental/bounds.py` (P6.2'de `prototypes/bounds.py`'den taşındı) ve bağımsız denetleyici `src/ykn/experimental/certificate.py`. Denetleyici H2–H4'ün matematiksel doğruluğunu sınamaz; yalnızca her `ε_v`, `L_vu` ve dal kapsamasının, kapsamı tanım kümesini içeren, geçmiş ve sürümü tutan bir kanıt kaydına başvurduğunu denetler. Kanıtın kendisi kanıt kayıtlarının işidir.

## Çalışılmış örnek

`x = 2a`, `y = 0.1 b`, `z = x + y`. Yerel sınırlar `ε_x = 0.001`, `ε_y = 0.010`, `ε_z = 0.00005`; girdi hataları `E_a = 0.001`, `E_b = 0.01`.

| Düğüm | Hesap | Sınır |
|---|---|---|
| `x` | `0.001 + 2 × 0.001` | `0.003` |
| `y` | `0.010 + 0.1 × 0.01` | `0.011` |
| `z` | `0.00005 + 0.003 + 0.011` | `0.01405` |

Bu değerler pakette (`tests/unit/test_bounds.py`, `tests/unit/test_certificate.py`) kesin rasyonel sayılarla hesaplanmış ve sınanmıştır. Sonuç en kötü durum toplamıdır ve girdi hatalarının bağımsızlığını gerektirmez. Aynı gizli pertürbasyon iki düğümde görünüyorsa toplama sınırı gevşek ama geçerlidir; afin aritmetik ya da zonotoplar bağımlılığı koruyarak daha dar sınır verir, ancak ayrı ispat ister. Karelerin toplamının karekökü (RSS) deterministik en kötü durum için kullanılmaz.

## Duyarlılıkla önceliklendirme

Düzgün bir çizgede ters kip türev `g_v = ∂Q/∂x_v` verir; yerel pertürbasyonlar `δ_v` için birinci mertebe `ΔQ ≈ Σ g_vᵀ δ_v`. Sıralama puanı `s_v = ‖g_v‖_* ε_v`, hangi düğümün sınırını daraltmanın en çok kazandıracağını gösterir. Kalan terim denetlenmedikçe bu puan `heuristic`tir. Bölge üzerinde Hessian sınırı, doğrulanmış Taylor kapsaması ya da aralık üzerinde otomatik türev onu kesin sınıra çevirebilir.

Birinci türevin sıfır olması etkinin olmadığını göstermez (`Q = x²`, `x = 0`). Süreksiz olay, dal ve kaotik yayılım ayrı ele alınır; ayrık olay zamanı ve çözücünün durma adımı pertürbasyonla değişebilir.

## Sertifika

Sertifika şunları içerir: hedef iddia, hata normu ve birimi, tanım kümesi, yöntem sürümleri, her `ε` ve `L` için kanıt başvurusu, dal kapsaması, çizge özeti, denetleyici sürümü, sınır değerleri ve `estimate_kind`. Denetleyici girdi ve çıktı kapsamasını, sınırın sonlu ve negatif olmayan olduğunu, boyut tutarlılığını, çizgenin eksiksiz topolojik sırasını ve başvurulan kanıtların sorulan kapsamda uygulanabilir olduğunu doğrular.

Biçimsel hedef iki adımdır: yinelemenin sonlu çizge üzerinde H1–H4 altında sağlamlığını Lean'de ispatlamak, ardından rasyonel aralıklar için denetleyicinin sağlamlığını ispatlamak. Python tarafı teoreme atıfla değil, sertifika üretip bağımsız denetleyiciye vererek bağlanır.

### Uygulama (P6.2, deneysel)

Sertifika biçimi [bound_certificate](../schemas/bound_certificate.schema.json), denetleyici raporu [certificate_report](../schemas/certificate_report.schema.json) şemasıyla tanımlıdır; ikisi de `schema_version` `1.0`, denetleyici sürümü `1`dir. Kod `ykn.experimental` ad alanındadır ve kararlılık sözü taşımaz; ROADMAP'in tanımladığı bir komut satırı komutu olmadığından CLI'a eklenmemiştir. `ykn.experimental.certificate.check_certificate` sertifikayı yalnızca kendi içeriğinden yeniden hesaplar, üretici modülü içe aktarmaz (içe aktarma çizgesi testle denetlenir) ve dört karardan birini verir:

| Karar | Ne zaman |
|---|---|
| `rejected` | Şema ihlali, bilinmeyen sürüm, yapı hatası (döngü, sarkan ebeveyn, eksik kenar, birim ya da norm uyuşmazlığı), çizge özeti uyuşmazlığı, ikili kayan nokta, beyan edilen sınırın yeniden hesaplanandan küçük olması, dışa yuvarlamada aşağı yuvarlama (`SE1002`, `SE1003`, `SE6001`, `SE6003`–`SE6010`, `SE6013`, `SE6014`) |
| `unknown` | Bilinmeyen ya da sınırsız yerel değer, taşma, karar verilemeyen kapsam (birim dönüşümü, kanıtın söz etmediği boyut, bilinmeyen sürüm), dal aşımı ya da belirsiz dal (`SE6002`, `SE6012`); üçgen eşitsizliğini sağladığı bilinmeyen norm (`SE6016`) |
| `heuristic` | Aritmetik doğru, ama bir önkoşul kurulamadı: yerel değerin ya da girdi hatasının kanıtı yok, başarısız, bayat, kapsamı dar ya da deneysel türde (`SE6011`); ya da yinelemenin veya denetleyicinin biçimsel ispatı yok (`SE6015`) |
| `certified` | Bütün önkoşullar kurulu ve `proof.recurrence` ile `proof.checker`, sürümü depodaki Lean ispat dosyasının özetine eşit, kapsamı tanım kümesini içeren, geçmiş `formal_proof` kaydına dayanıyor |

Öncelik `rejected` > `unknown` > `heuristic` > `certified` sırasıdır. Raporda her önkoşul (H1 çizge, birim ve norm, normun üçgen eşitsizliği, H2 her `ε_v`, H3 her `L_vu`, birden çok ebeveynli işlemde `D_v`'nin çarpım kümesi ya da dışbükey olması, girdi hatası, H4 dal kapsaması, iki ispat) adıyla ve durumuyla açıkça listelenir. H4 için tanım kümesi, girdi düğümünün adını taşıyan boyutta o girdinin hata sınırı kadar genişletilerek sınanır.

- Norm adıyla kabul edilir ve yalnızca üçgen eşitsizliğini sağladığı bilinen bir listeden olabilir: `abs` (`|x − y|`), `l1`, `l2`, `linf` (`TRIANGLE_NORMS`). Başka her ad `unknown` (`SE6016`) verir. Hesabın hatasını gerçekten bu normda ölçtüğü denetlenmez.
- Girdi hatasının kanıtı da türü, sonucu ve (genişletilmiş) tanım kümesini kapsaması bakımından sınanır: kapsamayan kayıt `SE6011`, kapsaması belirsiz kayıt `SE6012` verir. Girdi düğümü sürüm taşımadığından kaydın `subject_revision` alanı karşılaştırılmaz; bu, raporun `limitations` listesindedir.
- Biçimsel ispat kaydı yalnızca atıfla kabul edilmez: türü `formal_proof`, sonucu `pass`, `subject_revision` alanı depodaki Lean dosyasının özeti (`PROOF_REVISIONS`; `sha256:` ve CRLF'si LF okunmuş dosya baytlarının SHA-256'sı) olmalı ve kapsamı tanım kümesini içermelidir. Yinelemenin ispatı [Recurrence.lean](../formal/Recurrence.lean) dosyasıdır; denetleyicinin Lean ispatı yoktur, bu yüzden varsayılan özetlerle hiçbir sertifika `certified` olmaz. Testler iki özeti sentetik değerlerle değiştirerek `certified` karar mantığını sınar.
- Sertifikanın kanıtsız kendi beyanları (kanıtsız girdi hatası, dalsız bildirilen işlem `branches: none`, birden çok ebeveynli işlemde `D_v`'nin biçimi) `assumed` durumuyla listelenir; `certified` kararını engellemez, ama raporda açıkça görünür.

P6.1 teoreminin belirli bir hesapla eşlemesi ve denetleyicinin sağlamlık ispatı hâlâ açıktır. Üretici iki ispat alanını da varsayılan olarak `pending` bırakır. Bu durumda en iyi karar `heuristic` (`SE6015`) olur. Testlerdeki sentetik `formal_proof` kayıtları yalnızca `certified` karar mantığını sınar.

## Araştırma soruları ve karşılaştırma

Karşılaştırılacak yöntemler: küresel en kötü durum toplamı, çizge üzerinde Lipschitz yayılımı, aralık ve afin aritmetik, eşlenik sezgisi (ayrı raporlanır). Ölçütler: bilinen kesin karşı örneklerde ihlal sayısı, sınır genişliği, hesap maliyeti, `unknown` oranı, ölçeklenme, bağımlılığın korunmasından gelen kazanç.

Sonlu test sağlamlığı kanıtlamaz; teorem ve uygulama köprüsü gerekir. Özgünlük iddiasından önce hedefe yönelik hata kestirimi ve doğrulanmış sayısal hesap literatürü sistematik taranır ([research/01_related_work.md](../research/01_related_work.md)). Model belirsizliği ve olasılıksal güven aralıkları bu modülün dışındadır. Sayısal çözücü hatasının küçük olması fiziksel modelin doğru olduğunu göstermez.

## P6 olumsuz testleri

Yerel sınırı kaldırılmış düğüm; negatif `L`; bayat kapsam; eksik kenar; birim uyuşmazlığı; dal aşımı; bağıntılı yok olma; aralık taşması; ikili kayan nokta girdisi. Bunların hepsi, ayrıca döngü, iyimser beyan edilmiş sınır, yanlış yuvarlama yönü, kapsanmayan tanım kümesi, kesin sanılan belirsiz dal, şema ihlali ve bilinmeyen sürüm, P6.2'de `tests/unit/test_certificate.py` içinde yazılmıştır; her biri belirli bir `SE` kodu ve beklenen kararla (`rejected`, `unknown` ya da `heuristic`) sınanır. Taşma ve dal aşımı `unknown`, bağıntılı yok olma iddiası (hesaplanandan küçük sınır) `rejected` verir.
