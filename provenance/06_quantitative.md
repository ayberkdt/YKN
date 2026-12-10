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

Kök düğümlerin hatası `E_r` girdi olarak verilir. Topolojik sırayla tümevarım `B_v = ε_v + Σ L_vu B_u` değerinin `E_v` için üst sınır olduğunu gösterir. Bu bir ispat taslağıdır; Lean'de biçimselleştirilmemiştir.

Hipotezler uygulamada şunları gerektirir. `L_vu` çıktı birimi bölü girdi birimi taşır ve hatalar aynı normda ölçülür. H3'ün ayrı ayrı kısmi sabitlerle yazılabilmesi için `D_v` çarpım kümesi ya da dışbükey olmalıdır. Pertürbasyon bir dalı aşabiliyorsa H4 doğrulanmış dal kapsamasıyla gösterilir; gösterilemiyorsa sonuç `unknown`dur. Sonsuz ya da taşan değer `unbounded` ya da `unknown` raporlanır (`SE6002`); iyimser bir sonlu değere çevrilmez.

### SSS-PRV-008: Sertifikalı sınır bağımsız denetleyiciden geçer

- MUST: `deterministic_certified` türündeki her sınır bir sertifikayla gelir ve sertifika, sınırı üreten koddan bağımsız bir denetleyiciyle doğrulanır.
- MUST: Sınır aritmetiği yuvarlama hatası üretmez: rasyonel aritmetik ya da dışa doğru yuvarlanan aralık aritmetiği kullanılır. İkili kayan noktalı girdi reddedilir.
- MUST: Denetleyici şunları reddeder: negatif `ε` ya da `L`, eksik düğüm, sarkan ebeveyn, döngü, hesaplanan değerden küçük beyan edilmiş sınır.
- MUST: Sertifikadaki her `ε_v` ve `L_vu`, kapsamı sertifikanın tanım kümesini içeren bir kanıt kaydına başvurur; başvurusu olmayan değerle sertifika `heuristic` olur.

Aritmetik ve yapı denetimi `prototypes/bounds.py` içinde `fractions.Fraction` ile uygulanmıştır. Denetleyici H2–H4'ün doğruluğunu sınamaz; bunlar kanıt kayıtlarının işidir.

## Çalışılmış örnek

`x = 2a`, `y = 0.1 b`, `z = x + y`. Yerel sınırlar `ε_x = 0.001`, `ε_y = 0.010`, `ε_z = 0.00005`; girdi hataları `E_a = 0.001`, `E_b = 0.01`.

| Düğüm | Hesap | Sınır |
|---|---|---|
| `x` | `0.001 + 2 × 0.001` | `0.003` |
| `y` | `0.010 + 0.1 × 0.01` | `0.011` |
| `z` | `0.00005 + 0.003 + 0.011` | `0.01405` |

Bu değerler prototipte kesin rasyonel sayılarla hesaplanmış ve sınanmıştır. Sonuç en kötü durum toplamıdır ve girdi hatalarının bağımsızlığını gerektirmez. Aynı gizli pertürbasyon iki düğümde görünüyorsa toplama sınırı gevşek ama geçerlidir; afin aritmetik ya da zonotoplar bağımlılığı koruyarak daha dar sınır verir, ancak ayrı ispat ister. Karelerin toplamının karekökü (RSS) deterministik en kötü durum için kullanılmaz.

## Duyarlılıkla önceliklendirme

Düzgün bir çizgede ters kip türev `g_v = ∂Q/∂x_v` verir; yerel pertürbasyonlar `δ_v` için birinci mertebe `ΔQ ≈ Σ g_vᵀ δ_v`. Sıralama puanı `s_v = ‖g_v‖_* ε_v`, hangi düğümün sınırını daraltmanın en çok kazandıracağını gösterir. Kalan terim denetlenmedikçe bu puan `heuristic`tir. Bölge üzerinde Hessian sınırı, doğrulanmış Taylor kapsaması ya da aralık üzerinde otomatik türev onu kesin sınıra çevirebilir.

Birinci türevin sıfır olması etkinin olmadığını göstermez (`Q = x²`, `x = 0`). Süreksiz olay, dal ve kaotik yayılım ayrı ele alınır; ayrık olay zamanı ve çözücünün durma adımı pertürbasyonla değişebilir.

## Sertifika

Sertifika şunları içerir: hedef iddia, hata normu ve birimi, tanım kümesi, yöntem sürümleri, her `ε` ve `L` için kanıt başvurusu, dal kapsaması, çizge özeti, denetleyici sürümü, sınır değerleri ve `estimate_kind`. Denetleyici girdi ve çıktı kapsamasını, sınırın sonlu ve negatif olmayan olduğunu, boyut tutarlılığını, çizgenin eksiksiz topolojik sırasını ve başvurulan kanıtların sorulan kapsamda uygulanabilir olduğunu doğrular.

Biçimsel hedef iki adımdır: yinelemenin sonlu çizge üzerinde H1–H4 altında sağlamlığını Lean'de ispatlamak, ardından rasyonel aralıklar için denetleyicinin sağlamlığını ispatlamak. Python tarafı teoreme atıfla değil, sertifika üretip bağımsız denetleyiciye vererek bağlanır.

## Araştırma soruları ve karşılaştırma

Karşılaştırılacak yöntemler: küresel en kötü durum toplamı, çizge üzerinde Lipschitz yayılımı, aralık ve afin aritmetik, eşlenik sezgisi (ayrı raporlanır). Ölçütler: bilinen kesin karşı örneklerde ihlal sayısı, sınır genişliği, hesap maliyeti, `unknown` oranı, ölçeklenme, bağımlılığın korunmasından gelen kazanç.

Sonlu test sağlamlığı kanıtlamaz; teorem ve uygulama köprüsü gerekir. Özgünlük iddiasından önce hedefe yönelik hata kestirimi ve doğrulanmış sayısal hesap literatürü sistematik taranır ([research/01_related_work.md](../research/01_related_work.md)). Model belirsizliği ve olasılıksal güven aralıkları bu modülün dışındadır. Sayısal çözücü hatasının küçük olması fiziksel modelin doğru olduğunu göstermez.

## P6 olumsuz testleri

Yerel sınırı kaldırılmış düğüm; negatif `L`; bayat kapsam; eksik kenar; birim uyuşmazlığı; dal aşımı; bağıntılı yok olma; aralık taşması; ikili kayan nokta girdisi. Bunlardan negatif `L`, sarkan ebeveyn ve ikili kayan nokta girdisi, ayrıca döngü ve iyimser beyan edilmiş sınır prototip testlerinde reddedilmektedir; diğerleri P6'da yazılacaktır.
