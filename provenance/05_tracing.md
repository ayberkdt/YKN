# Yürütme izi: sonuca özgü bağımlılık

Bir koşuda çağrılan bütün yöntemlerin kaynakçası ile belirli bir sonucun dayandığı yöntemlerin kaynakçası aynı değildir. Bu belge ikincisini üretmenin MVP yolunu ve sınırlarını tanımlar.

## Dört kaynak kümesi

| Küme | İçerik | Nasıl elde edilir |
|---|---|---|
| `declared` | Yöntemin doğrudan bağlantıları | Katalog |
| `static_reachable` | Bilinen olası geçişli bağımlılıklar; üst yaklaşıklık | Statik çözümleme |
| `executed` | Koşuda gerçekten çağrılanlar | Çağrı düzeyinde iz |
| `output_lineage` | Belirli bir çıktıya veri ya da denetim bağımlılığıyla bağlananlar | Açık işlem çizgesi |

İlk üçü dördüncünün yerine kullanılamaz.

### SSS-PRV-007: Her soy raporu kapsamını ve eksiksizliğini belirtir

- MUST: Her kaynak listesi ve soy raporu hangi kümeyi gösterdiğini (`lineage_scope`) ve izin eksiksiz olup olmadığını (`trace_complete`) taşır.
- MUST: Eksik izde rapor bilinen kaynakları, olası kaynakları ve bilinmeyen bağımlılıkları ayrı listeler; bilinmeyen denetimden çıkarılmaz (`SE5001`).
- MUST: Kesilen, iptal edilen ya da istisnayla biten koşu, o etiketle kaydedilir; eksik veriden etiketsiz bir başarı raporu üretilmez.
- MUST: Kaydedilmiş çağrının başarısı bilimsel geçerlilik olarak sunulmaz.

## MVP: açık işlem çizgesi

MVP keyfî Python kodunu izlemez. Kullanıcı hesabı bir `ScientificSession` içinde, değişmez `ValueHandle` nesneleri üzerinden açıkça kurar. Dekoratör yine yalnızca üstveridir; çizge kenarını `session.apply` üretir.

```python
with ScientificSession(catalog) as s:
    x0 = s.input(initial_state, semantic="orbit.state.eci")
    model = s.input(gravity_model, semantic="gravity.model")
    x_final = s.apply("example.orbit.propagate", propagate, inputs=(x0, model))
    energy = s.apply("example.orbit.specific_energy", energy_fn, inputs=(x0,))
    s.output("final_state", x_final)
    s.output("initial_energy", energy)
report = s.report(output="initial_energy")
```

Bu bir API taslağıdır; uygulaması yoktur. `initial_energy` çıktısının soyu yayıcıyı (propagator) içermez, çünkü çizgede ona giden veri ya da denetim kenarı yoktur. Bu sonuç bir varsayıma dayanır: `energy_fn`, `propagate`in değiştirdiği genel bir duruma erişiyorsa çizge gerçek bağımlılığı görmez. Saflık sözleşmesi ([SSS-API-003](../standards/01_python.md)) bu yüzden izin doğruluğunun ön koşuludur ve oturum, saf olduğu bildirilmemiş yöntemler için izi `incomplete` işaretler.

Her işlem olayı girdi ve çıktı tutamaçlarını, durumu, uygulama özetini, başlangıç ve bitiş zamanını, parametre özetini ve koşul denetimi sonuçlarını kaydeder. Kurallar:

- Skaler eşitliği ya da `id(obj)` veri bağımlılığı sayılmaz; bağımlılık yalnızca tutamaçtan doğar.
- Çok çıktılı işlevde çıktı başına bağımlılık eşlemesi bildirilebilir; bildirilmemişse her çıktı bütün girdilere bağlı sayılır.
- Yerinde güncelleme, görünüm (view), takma ad, genel durum, gizli dosya ya da ağ okuması ve rastgelelik açık sınır olaylarıdır.
- Ham değerler yalnızca açık istekle saklanır. Varsayılan kayıt üstveri, özet ve ayıklanmış özettir; hassas değerin özeti de risk değerlendirmesinden geçer.
- Oturum bağlamı `contextvars` ile görev başına yalıtılır; iş parçacığı ve süreçler arası aktarım açıktır. Başka oturumun tutamacını kullanmak `SE5002` hatasıdır.

## Çizge

Düğüm türleri: Reference, Equation, Method, Implementation, Claim, Evidence, Condition, Dataset, Environment, Run, Operation, Value. Kenar türleri: `cites`, `implements`, `requires`, `supports`, `refutes`, `used`, `generated`, `derived_from`, `control_depends_on`, `executed_as`, `supersedes`. Kenarlar kapsam ve sürüm taşır.

Yürütme çizgesi olaylar üzerinde kurulur, yöntemler üzerinde değil: özyinelemeli çağrı her seferinde ayrı bir olay üretir ve çizge döngüsüz kalır. Doğrulayıcı sarkan kenarı, çift üretimi ve döngüyü reddeder. Bir çıktıdan geriye doğru geçiş veri ve denetim kenarlarını birlikte izler; kaynaklar kanonik kimlikle tekilleştirilir, konumları korunur. Geçiş maliyeti düğüm ve kenar sayısında doğrusaldır. Döngü özetleme yalnızca güvenli toplama gerekçesi ve eksiksizlik etiketiyle yapılır.

## Açık çizgenin ötesi

Aşağıdakiler araştırma kapsamındadır ve MVP koşulu değildir: çağrı düzeyinde toplama için isteğe bağlı sarmalayıcılar (DueCredit ile karşılaştırma amacıyla), veri ve denetim akışı için AST aracı ya da noWorkflow bütünleştirmesi, JIT ve derlenmiş uzantılar, eşzamansız ve dağıtık koşular. İzlenemeyen işlem, bildirilmiş bağımlılıklarıyla opak düğüm olarak kaydedilir.

İki sınır her durumda geçerlidir. Python iz kancalarının ek yükü ölçülmeden kabul edilmez. Yürütme izi karşı olgusal bağımlılığı vermez: bir yöntemi değiştirmek dallanmayı ve dolayısıyla izi değiştirebilir; bu yüzden etki çözümlemesi olası dal değişikliklerini korumacı biçimde içerir ([07_revalidation.md](07_revalidation.md)). Keyfî Python için eksiksiz soy iddia edilmez.

## Tanı örneği

```json
{
  "lineage_scope": "output_lineage",
  "trace_complete": false,
  "reason": "opaque_native_call",
  "known_sources": ["REF-JCGM-100-2008"],
  "possible_sources": [],
  "unknown_dependencies": ["example.orbit.propagate: native kernel"]
}
```

## P4 kabul testleri

Elle yazılmış beklenen çizgeyle karşılaştırılan durumlar: kullanılmayan çağrı; yöntemi yalnızca dal koşulunda kullanan hesap; ortak bağımlılık; çok çıktılı kapı; yerinde değişim ve takma ad; üreteç durumu; opak geri çağrı; yinelenen ve yeniden girişli çağrı; istisna; iş parçacığı ve görev yalıtımı; oturumlar arası tutamaç; serileştirme ve yeniden oynatma; döngü reddi; kesilmiş iz; ayıklama.

Çağrı düzeyindeki taban çizgisinin ilgisiz çağrıyı içerdiği, çıktıya özgü soyun içermediği ölçülür; alt küme iddiası yalnızca açık çizge varsayımları içinde yapılır. Dört kip ayrı kıyaslanır: kapalı, yalnızca üstveri, izleme ve çıktı soyu çıkarımı.
