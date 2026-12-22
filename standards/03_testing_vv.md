# SSS: test mimarisi, doğrulama ve geçerleme

Üç etkinlik ayrı iddiaları destekler. Kod doğrulaması, denklemin doğru uygulandığını gösterir. Hesap doğrulaması, belirli bir hesabın sayısal hatasını sınırlar. Geçerleme, modelin amaçlanan gerçek dünya kullanımıyla uyumunu ölçer. Biçimsel ispat yalnızca ifade edilen önermeyi, kabul edilen aksiyomlar altında kanıtlar. NASA-STD-7009 (sürüm B) model ve simülasyon güvenilirliği için genel bir başvuru kaynağıdır; bu belge o standarda uygunluk iddiası taşımaz.

### SSS-TST-001: Her iddia bir kanıt türüne bağlanır

Test takımı bir piramit olarak değil, hangi iddiayı hangi kanıt türünün desteklediğini gösteren bir matris olarak kurulur.

| Takım | Desteklediği iddia | Kanıt türü |
|---|---|---|
| unit | Bileşen belirtilen girdide belirtilen çıktıyı verir | `code_test` |
| integration | Bileşenler arası kayıtlar tutarlıdır | `code_test` |
| property, metamorphic | Değişmez ya da dönüşüm ilişkisi tanım kümesinde korunur | `code_test` |
| analytical | Uygulama kapalı biçimli çözümle uyuşur | `independent_numerical_test` |
| reference | Uygulama bağımsız bir uygulamayla uyuşur | `independent_numerical_test` |
| convergence | Hata beklenen mertebeyle azalır | `convergence_study` |
| statistical | Kapsama, yanlılık ya da hata oranı hedefi tutar | `independent_numerical_test` |
| formal | Önerme çekirdek tarafından denetlenmiştir | `formal_proof` |
| validation | Model kilitli ölçümle kullanım amacı içinde uyuşur | `experimental_validation` |
| regression | Düzeltilmiş hata geri gelmemiştir | `code_test` |
| architecture, packaging, security | Yapısal kural korunur | `code_test` |

- MUST: Yöntem sözleşmesindeki her `required_claims` maddesi en az bir kanıt türü ister; test, desteklediği `claim_id` ile ilişkilendirilir.
- MUST: pytest işaretleri (`slow`, `external`, `validation`, `formal`, `benchmark`) tanımlıdır ve `--strict-markers` açıktır. Hızlı takım hangi işaretleri atladığını raporlar.
- SHOULD: Test adı davranışı söyler (`test_tested_points_do_not_cover_an_interval`). `conftest.py` ortak fixture taşır, gizli genel kurulum taşımaz.

Satır ve dal kapsaması eğilim olarak izlenir; yüksek kapsama, iddia kapsamı değildir.

- MUST: `convergence_study` kaydı ham inceltme verisini koşu dosyasında taşır ([ADR-0018](../decisions/ADR-0018-order-verification.md)); denetim hükmü bu veriden yeniden hesaplar. Kod doğrulaması kesin (MES, oracle `exact_solution`) ya da üretilmiş çözüme (MMS, oracle `manufactured_solution`) karşı en az üç düzeyde gözlenen mertebeyle yapılır (`observe_order`). Çözüm doğrulaması kesin çözüm olmadan üç ızgarada Richardson kestirimi ve GCI ile yapılır (`observe_grids`). Belirsizlik nicelemesi yöntemi, gerçeği bilinen üretilmiş bir evrende tahmin aralıklarının kapsamasıyla sınanır (MMU, oracle `manufactured_universe`, `observe_coverage`).
- MUST: Mertebe eşiği, GCI sınırı ve kapsama genişliği çalışmada beyan edilir; geçmesi için gevşetilmez ([SSS-NUM-004](02_numerics.md)).
- MUST: `validated` basamağı ölçüme karşı doğrulanmış bir çalışma ister ([ADR-0019](../decisions/ADR-0019-modern-vv.md)): ASME V&V 20 karşılaştırması (`observe_validation`: `E = S − D`, `u_val`, beyan edilen güvenilirlik düzeyinde `|E| + k·u_val ≤ required`, [ADR-0038](../decisions/ADR-0038-confidence-level.md)) ya da alan ölçütü (`observe_area`). Oracle `experimental` olmalıdır; üretilmiş ya da kesin çözüm ölçüm yerine geçmez.
- SHOULD: Kesin çözümü olmayan kod metamorfik ilişkilerle ya da korunan niceliklerle sınanır; olasılıksal tahmin CRPS ya da enerji skoruyla, durum kestirimi NEES/NIS ile, Bayesçi hesap SBC ile, kayan nokta hassasiyeti yüksek duyarlıklı referans ya da Monte Carlo aritmetiğiyle denetlenir (`observe_study`, [ADR-0020](../decisions/ADR-0020-assurance-profile.md)). Bir aralık üzerindeki iddia için karşı örnek aranır (`falsify`, [ADR-0024](../decisions/ADR-0024-falsification.md)); geçen arama aralığı kapsamaz, başarısızlığın ne kadar seyrek olabileceğini sınırlar. Marjın girdiyle ne kadar hızlı değişebileceği türetilebiliyorsa aralığın kendisi `cover` ile gösterilir ([ADR-0035](../decisions/ADR-0035-cover-study.md)). İddianın güvence profili, merdivenin gizlediği zayıf boyutu gösterir.
- SHOULD: Çözüm doğrulamasında dört ya da daha çok ızgara varsa en küçük kareler GCI kullanılır (`observe_lsq_grids`); üç ızgara saçılmayı göremez.
- SHOULD: İddia V&V basamağında sırayla ilerler: `tested`, `code_verified`, `solution_verified`, `validated`. Doğrulanmamış kodla yapılan geçerleme basamağı yükseltmez.

### SSS-TST-002: Oracle, sınanan koddan bağımsızdır

```python
import numpy as np
from numpy.testing import assert_allclose


def test_linear_covariance_closed_form():
    # El hesabı: A = [[1, 2], [0, 1]], P = diag(4, 9)  ->  A P A^T = [[40, 18], [18, 9]]
    A = np.array([[1.0, 2.0], [0.0, 1.0]])
    P = np.diag([4.0, 9.0])
    expected = np.array([[40.0, 18.0], [18.0, 9.0]])
    assert_allclose(propagate_covariance(A, P), expected, rtol=1e-12, atol=1e-12)
```

- MUST: Beklenen değer sınanan uygulamadan ya da onunla ortak yardımcıdan üretilmez.
- MUST: Oracle türü kaydedilir: el türetimi, simgesel ya da yüksek duyarlıklı hesap, bağımsız üçüncü taraf uygulama, sertifikalı sınır, deneysel ölçüm.
- MUST: Oracle ile sınanan kodun ortak bağımlılıkları (aynı LAPACK yordamı, aynı tablo, aynı kaynak makale) kanıt kaydının `shared_dependencies` alanına yazılır.
- MUST: Sınanan matematik taklit edilmez (mock); taklit yalnızca ağ ve dosya sınırında kullanılır.

İki kütüphanenin aynı sonucu vermesi, ikisi de aynı arka ucu çağırıyorsa bağımsız doğrulama değildir.

Denetim, `independent_numerical_test` kaydının oracle'ını ve bu listeyi arar (`SE4017`; hiçbir şey paylaşılmıyorsa `[]` yazılır) ve desteği tek başına düşürebilen bağımlılığı bildirir (`SE4018`, [ADR-0023](../decisions/ADR-0023-common-causes.md)). Ayrı geliştirilen iki uygulamanın ne sıklıkla birlikte yanıldığı `diversity` çalışmasıyla ölçülür.

### SSS-TST-003: Altın veri yalnızca bağımsız gerekçeyle değişir

- MUST: Saklanan beklenen çıktı, testi geçirmek için güncellenmez. Güncelleme, yeni değerin neden doğru olduğunu gösteren bağımsız bir gerekçe ve ikinci bir inceleyici ister.
- MUST: Gerileme testi, düzeltmeden önce başarısız ve düzeltmeden sonra başarılı koştuğunu gösteren kayıtla birlikte eklenir.

### SSS-TST-004: Atlanan test kayıtlıdır

- MUST: Her `skip` ve `xfail` bir izleme kaydına, kapsamına, gerekçesine ve kaldırma koşuluna bağlanır.
- MUST: `xfail(strict=True)` kullanılır; beklenmedik geçiş hata sayılır.
- MUST: Rapor atlanan test sayısını geçenlerden ayrı verir; atlanan testten iddia çıkarılmaz.

### SSS-TST-005: Veri bölmeleri sızdırmaz

- MUST: Kalibrasyon, geliştirme, kilitli test ve dış (dağılım dışı) bölmeler ayrıdır; her bölmenin özeti ve bölme tohumu kaydedilir.
- MUST: Kilitli test verisine bakılarak ayar yapıldıysa o veri artık kilitli test değildir; yeni bir kilitli küme ayrılır.
- MUST: Gizli değerlendirme verisi uygulayıcının çalışma ağacında bulunmaz ([agents/02_workflow.md](../agents/02_workflow.md)).

### SSS-TST-006: Kritik yordamlar mutasyonla sınanır

- SHOULD: Kritik yordamlar için şu mutasyon işleçleri uygulanır: işaret, devrik (transpose), birim çarpanı, bir eksik ya da fazla, eşitsizlik yönü, bağıntı ihmali, yanlış yakınsama bayrağı.
- SHOULD: Mutasyon puanı, öldürülen mutantların eşdeğer olmayan ve çalıştırılmış mutantlara oranı olarak raporlanır; eşdeğer, zaman aşımına uğramış ve geçersiz mutantlar ayrı sayılır.
- SHOULD: Mutant örnekleme ve seçim kuralı koşudan önce kaydedilir.

Biçimsel önermeler de aynı gözle incelenir: bir varsayımı kaldırınca ispatın hâlâ geçmesi, varsayımın gereksiz ya da önermenin beklenenden zayıf olduğunu düşündürür.

### SSS-TST-007: Stokastik testin yanlış alarm oranı bilinir

- MUST: Rastgele örnekleme içeren testin kabul eşiği, hedeflenen yanlış başarısızlık oranından türetilir ve gerekçesi yazılır.
- MUST: Tekrar sayısı ve güç hesabı koşudan önce belirlenir; başarısız olan stokastik test tohum değiştirilerek geçirilmez.

### SSS-TST-008: Kanıt kaydı gerçek koşudan üretilir

- MUST: Kanıt kaydını test koşucusu üretir; elle yazılmış `pass` kaydı `self_declared` güven düzeyinde kalır.
- MUST: Kayıt şunları içerir: commit, uygulama özeti, test kimliği, parametre kapsamı, oracle türü ve sürümü, tolerans, ortam, zaman, sonuç ve günlük özeti.
- MUST: Test dosyasının var olması yalnızca yapısal bir bağdır; çalışmış ve geçmiş test ayrı bir olgudur.

`pytest --junitxml` çıktısı kapsam bilgisi taşımaz; kapsam, testi `claim_id` ve kapsamla eşleyen bildirimden gelir. Lean için `lake build` çıktısı, teorem adı, önerme özeti, araç zinciri sürümü ve `sorry` ile izinsiz aksiyom taraması kaydedilir. Fiziksel geçerleme kaydı veri kümesi kimliğini ve lisansını, ölçüm belirsizliğini, ölçütü ve kabul eşiğini içerir. Kayıt biçimi: [evidence.schema.json](../schemas/evidence.schema.json).

Kaynaklar: [NASA-STD-7009](https://standards.nasa.gov/standard/nasa/nasa-std-7009), [NumPy testing](https://numpy.org/doc/stable/reference/testing.html), [pytest good practices](https://docs.pytest.org/en/stable/explanation/goodpractices.html).
