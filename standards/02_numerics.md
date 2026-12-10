# SSS: sayısal matematik

### SSS-NUM-001: Matematiksel problem koddan önce tanımlanır

Her yöntem için şunlar yazılır: problem sınıfı, denklem, varsayımlar, girdi ve çıktının anlamı, tekillikler, koşullanma, beklenen doğruluk, karmaşıklık ve seçilmeyen alternatif algoritmalar. Bu bilgi yöntem RFC'sinde ([SSS-DOC-004](05_docs_governance.md)) ve yöntem sözleşmesinde ([provenance/02_contracts.md](../provenance/02_contracts.md)) yer alır.

- MUST: API çözdüğü problemi sessizce değiştirmez. Tekil sistemde sözde ters çözüme düşmek, yalnızca işlevin belgelenmiş davranışıysa kabul edilir.
- MUST: Hata türleri ayrı raporlanır ve biri diğerinin yerine kullanılmaz: model uyumsuzluğu, girdi belirsizliği, ayrıklaştırma hatası, kesme hatası, yuvarlama hatası, örnekleme hatası, çözücü hatası.
- SHOULD: Doğrusal sistem `inv(A) @ b` ile değil `solve` ile çözülür; simetrik pozitif tanımlı matris için Cholesky, rank eksikliği olan sistem için QR ya da SVD kullanılır.

Küçük artık (residual), kötü koşullanmış sistemde küçük ileri hata anlamına gelmez; ileri hata iddiası koşul sayısı ya da bağımsız bir referansla desteklenir.

### SSS-NUM-002: Bilinen kararsız biçimler kullanılmaz

| Risk | Uygulama |
|---|---|
| Küçük `x` için `log(1+x)` | `log1p` |
| Küçük `x` için `exp(x)-1` | `expm1` |
| Olasılık çarpımında alttan taşma | log uzayı, `logsumexp` |
| Kuyruk olasılığında yok olma | hayatta kalma işlevi, `logsf` |
| Yakın büyük sayıların farkı | kararlı yeniden formülasyon |
| Uzun toplamda yuvarlama | ikili ya da telafili toplama |
| Ölçekleri çok farklı parametreler | boyutsuzlaştırma, ölçekleme, ön koşullama |

- SHOULD: Bu tablodaki durumlar için kararlı biçim kullanılır; sapma gerekçesi kodda yazar.
- SHOULD: NumPy, BLAS ve LAPACK'in sağladığı çekirdekler yeniden yazılmaz. Yeniden yazmanın gerekçesi bilimsel katkı, bağımsız oracle ihtiyacı ya da özel problem yapısıdır; "sıfır bağımlılık" tek başına gerekçe değildir.

### SSS-NUM-003: Biçim, birim ve çerçeve açıktır

- MUST: Dizi biçimi sözleşmede yazar. Paket genelinde tek kural kullanılır: örnekler `(n_samples, n_dim)`, kovaryans `(n_dim, n_dim)`, Jacobian `(n_output, n_input)`.
- MUST: Birim ve referans çerçevesi anlamsal tipin parçasıdır: metre cinsinden konum ile kilometre cinsinden konum, J2000 ile gövdeye bağlı çerçeve farklı tiplerdir. Dönüşüm sınırda ve açıkça yapılır.
- MUST: Şu ayrımlar belgelenir ve mümkünse sınanır: mutlak ve fark sıcaklığı, mutlak ve gösterge basıncı, radyan ve derece, zaman ölçeği (UTC, TT, TDB) ve epok.
- MUST: Kovaryansın simetri ve pozitif yarı tanımlılık toleransı ölçeğe duyarlıdır ve belgelidir. Tekile yakın durum ayrı sınıflandırılır.
- SHOULD: Sessiz yayınlama (broadcast) ve satır-sütun karışıklığı için gerileme testi yazılır.

Varsayılan `float64` bir öneridir. Karışık duyarlık kullanan yöntem bunu sözleşmesinde belirtir. MVP birimleri küçük bir denetimli sözlükle adlandırır; UCUM ya da QUDT eşlemesi ihtiyaç doğunca eklenir.

### SSS-NUM-004: Tolerans ve durma ölçütü gerekçelidir

- MUST: Testteki `rtol` ve `atol` değerlerinin gerekçesi ve birimi test üstverisinde yazar. Tolerans yalnızca testi geçirmek için gevşetilmez.
- MUST: Çözücü durma ölçütünü, yineleme üst sınırını ve son durumu raporlar. Duraklama, ıraksama ve sınır durumları test edilir.
- MUST: Yakınsama çalışması en az üç çözünürlükte yapılır; gözlenen mertebe beklenenle karşılaştırılır ve asimptotik bölgenin dışındaki noktalar belirtilir.

`|x - y| <= atol + rtol * |y|` her problem için doğru ölçüt değildir: sıfıra yakın değerlerde, yok olma olan ifadelerde ve referansın kendi belirsizliği toleransla aynı mertebedeyse yanıltır. ODE çözücüsünün yerel uyarlamalı toleransı küresel hataya eşit değildir.

### SSS-NUM-005: Rastgelelik açık bir üreteçle yönetilir

- MUST: Rastgele sayı kullanan işlev üreteci parametre olarak alır (`numpy.random.Generator`); genel tohum değiştirilmez.
- MUST: Paralel koşuda bağımsız alt akışlar `SeedSequence.spawn` ile üretilir ve göreve kararlı bir eşlemeyle atanır.
- MUST: Monte Carlo sonucu standart hatası ya da güven aralığıyla raporlanır. Tek tohumla yapılan karşılaştırma genelleme olarak sunulmaz.
- SHOULD: Tohumla birlikte üreteç algoritması, NumPy sürümü, `dtype` ve iş parçacığı sayısı kaydedilir.

Bağımsızlık bir varsayımdır; sonlu örnek onu çürütebilir ama kanıtlayamaz. Aleatorik belirsizlik, epistemik belirsizlik ve ölçüm belirsizliği ayrı adlandırılır.

### SSS-NUM-006: Tahmin türleri birbirine karıştırılmaz

Dört tahmin türü vardır: `deterministic_certified` (kanıtlanmış sınır), `probabilistic` (güven ya da kapsama düzeyiyle), `empirical` (gözlenen en büyük hata), `heuristic` (duyarlılık sıralaması gibi).

- MUST: Her sayısal hata değeri türüyle birlikte raporlanır.
- MUST: Farklı türler tek bir güvenceye toplanmaz. Deterministik sınır ile güven aralığı toplanınca sonuç deterministik sınır değildir.
- MUST: Aralık aritmetiği kullanan sertifikalı hesap dışa doğru yuvarlar ya da rasyonel aritmetik kullanır.

Lean teoremi, varsayımları altında matematiksel belirtimi ispatlar; kayan noktalı Python uygulamasıyla bağı ayrıca kurulur ([provenance/04_evidence.md](../provenance/04_evidence.md)). Doğrulanmış ODE çözümü yerel kesme sınırı ile varlık ve kapsama ispatı ister; küçük artık yetmez.

### SSS-NUM-007: Başarım iddiası ölçüme dayanır

- MUST: Hız ya da bellek iddiası aynı problem, aynı tolerans, aynı doğruluk ve aynı ortamda yapılmış ölçüme dayanır; ölçülmemiş yüzde yazılmaz.
- MUST: Ölçüm kaydı iş parçacığı sayısını, ısınma turunu, JIT derleme süresini, tekrar sayısını, ortancayı ve yayılımı içerir.
- MUST: Hız karşılaştırmasından önce sayısal eşdeğerlik gösterilir; toleransı gevşeterek kazanılan hız ayrıca belirtilir.

Asimptotik karmaşıklık kuramsal olarak belgelenir; birkaç ölçüm noktasından asimptotik iddia çıkarılmaz.

## Bir yöntemin en az kanıtı

Her sayısal yöntem için şunlar aranır: analitik bir sınır durumu, bağımsız bir oracle ya da yüksek duyarlıklı referans, en az bir kenar durumu, koşullanma ve kararlılık tartışması, biçim ve birim testi, uygunsa yakınsama ya da kapsama çalışması, sıcak yolda ise başarım taban çizgisi. Fiziksel model için kullanım amacı ve geçerleme verisi ayrıca belirtilir. Bunlardan biri üretilemiyorsa yöntem `experimental` kalır; neden ve izleme kaydı yazılır.
