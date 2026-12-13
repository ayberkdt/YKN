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

Bu API `ykn.tracing` içinde uygulanmıştır (P4; ayrıntılar aşağıda, "Uygulama" bölümünde). `initial_energy` çıktısının soyu yayıcıyı (propagator) içermez, çünkü çizgede ona giden veri ya da denetim kenarı yoktur. Bu sonuç bir varsayıma dayanır: `energy_fn`, `propagate`in değiştirdiği genel bir duruma erişiyorsa çizge gerçek bağımlılığı görmez. Saflık sözleşmesi ([SSS-API-003](../standards/01_python.md)) bu yüzden izin doğruluğunun ön koşuludur ve oturum, saf olduğu bildirilmemiş yöntemler için izi `incomplete` işaretler.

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

**Gizli kütüphane çağrılarını adlandırma (`observe_calls`).** `ScientificSession(catalog, observe_calls=True)` her işlem çalışırken, katalogda uygulama simgesi (`modül.qualname`) olan ve oturumdan geçmeden çağrılan yöntemleri işlemin `observed` listesine kaynaklarıyla birlikte yazar; soy raporu onları o işlemin çıktılarının yöntemleri ve bilinen kaynakları sayar. Python 3.12 ve sonrasında `sys.monitoring` `PY_START` olayı kullanılır ve katalogda olmayan bir kod nesnesi ilk çağrısında susturulur; 3.11'de ya da iki boş araç kimliği yoksa profil kancası kullanılır. Yalnızca geçerli iş parçacığındaki Python çağrıları görülür; C kodu, başka iş parçacığı ve yerel geri çağrı görülmez. Gözlem izi eksiksiz yapmaz, yalnızca gizli çağrıları adlandırır. Uncertis iş akışında (`benchmarks/uncertis_observe.py --catalog full --repeats 21`, Windows 11, Python 3.12.1, [ham çıktı](../benchmarks/uncertis_observe_20261213.json)) yedi çıktının yedisinde de eksik olan katalog yöntemi sayısı sıfıra indi, çıktılar bit düzeyinde aynı kaldı, ek yük medyanı −%9,8 ile gürültüden ayrılmadı. İlk sürümdeki profil kancası aynı ölçümde +%371 ek yük vermişti; bu yüzden 3.11 yedeği yavaştır.

**Çalışan işlevleri kaydetme (`observe_code`).** `ScientificSession(..., observe_code=("uncertis",))` modül adı bir önekle eşleşen (`ad == önek` ya da `ad.startswith(önek + ".")`; en çok 32 önek) her Python işlevinin `modül.qualname` adını, işlem çalışırken başladıysa, o işlemin `executed.functions` listesine yazar; iç içe işlemlerde dıştaki ve içteki işlemin ikisine de girer. Katalog gerekmez, `observe_calls` ile birlikte kullanılabilir. Başka iş parçacığında başlayan işlev, o sırada çalışan oturum işlemlerinin hepsine yazılır (fazla yüklemek yalnızca ad ekler). Üreteç ya da eşyordam bir işlemde sürdürülürse gövdesi orada çalışır ve yazılır. Hiçbir işlem çalışmazken başlayanlar oturumun `executed_outside` listesine gider. Kayıt `{"functions": [...en çok 65 536 ad, her biri en çok 300 karakter, sıralı], "complete": bool}` biçimindedir. `complete` şu durumlarda `false` olur: liste ya da bir ad kısaltıldıysa; profil kancası yedeği kullanıldıysa ve işlemin başında ya da sonunda birden çok iş parçacığı yaşıyorsa (kanca yalnızca geçerli iş parçacığını görür) ya da kanca işlem sürerken değiştirildiyse; işlem sürerken bir alt süreç başlatıldıysa (`sys.addaudithook` ile `subprocess.Popen`, `os.system`, `os.spawn`, `os.posix_spawn`, `os.exec`, `os.fork`, `os.forkpty`, `os.startfile`, `_winapi.CreateProcess` olayları; kanca süreç başına bir kez kurulur ve gözleyen oturum yokken hiçbir şey yapmaz); POSIX'te `multiprocessing`in `spawn` ve `forkserver` bağlamları çocuğu denetim olayı olmadan başlattığından (`_posixsubprocess.fork_exec`, sunucuya istek) `multiprocessing.process.BaseProcess.start` işlevinin başlaması da alt süreç sayılır; hiçbir gözlemci kurulamadıysa. `executed_outside` için aynı kurallar geçerlidir; ayrıca oturum açılırken `sys.monitoring` alınamadıysa, işlemlerin dışında alt süreç başlatıldıysa ya da önekle eşleşen bir modül oturumdan önce içe aktarılmışsa `false` olur: içe aktarmada çalışan kod ve o sırada dolan önbellekler görülmemiştir. Kaydın bir işlevin çalışmadığını gösterebilmesi için oturum, proje modülleri içe aktarılmadan önce açılmalıdır. Python 3.12 ve sonrasında `PY_START` ve `PY_RESUME` olayları kullanılır; her işlemin başında `restart_events()` çağrılır, böylece daha önce susturulmuş işlev yeni işlemde yeniden bildirilir (bu çağrı bütün araçların susturulmuş olaylarını açar; başka araçlar yalnızca fazladan geri çağrı alır). `ykn.tracing.lineage.executed_functions(belge, çıktı)` koşunun **bütün** işlemlerinin kümesini `executed_outside` ile birleştirir (yalnızca çıktının soyunu değil, çünkü işlemler soyun kaydetmediği durumu paylaşır), `change_effect(belge, çıktı, simge, body_only=...)` ise `possibly_affected`, `shown_unaffected` ya da `undetermined` kararını verir; `shown_unaffected` yalnızca `body_only=True` ve küme eksiksizse çıkar, çünkü dekoratör, öntanımlı değer ya da imza değişikliği içe aktarmada ya da tanım anında çalışır ve gövdenin çalışmamış olması çıktının etkilenmediğini göstermez. `simge` ile başlayan iç işlevler (`simge + "."`) de eşleşir. Sınırlar: C eklentileri ve yerel geri çağrılar Python işlevi değildir ve görülmez; alt süreçte çalışan kod görülmez (kayıt eksik sayılır); modül düzeyindeki kod içe aktarmada çalışır ve bir işlev başlangıcı değildir, oturumdan önce çalışan kod da kaydedilmez. Küme koşu kapsamlıdır, çünkü soy kapsamlı küme sağlam değildir: Uncertis'te `_gauss_hermite` `functools.cache` ile sarılıdır; önbelleği önceki bir çağrı doldurunca gözlenen koşuda işlev hiç başlamaz, ama yeni gövdesi (E03) iki çıktıyı değiştirir. Soy kapsamlı bir kural bu çıktılara `shown_unaffected` derdi (`tests/unit/test_trace_executed.py::test_a_cache_filled_in_another_operation_is_not_shown_unaffected`). Koşu kapsamlı kuralın bedeli çıktı başına ayrımın kaybıdır: Uncertis pilotunun 11 düzenlemesinin hedef işlevlerinin 11'i de iş akışında çalıştığı için dinamik kayıt bu düzenleme setinde hiçbir yanlış alarmı düşürmez (`benchmarks/uncertis_trace.py` `dynamic_symbol` varyantı; kalan yanlış alarmlar çalışan ama sonucu bit düzeyinde değiştirmeyen düzenlemelerdir). Kayıt, hiç çalışmayan koda yapılan düzenlemeyi ayırır; çalışan bir işlevin değişikliğinin hangi çıktıya ulaşmadığını göstermez.

İki sınır her durumda geçerlidir. Python iz kancalarının ek yükü ölçülmeden kabul edilmez. Yürütme izi karşı olgusal bağımlılığı vermez: bir yöntemi değiştirmek dallanmayı ve dolayısıyla izi değiştirebilir; bu yüzden etki çözümlemesi olası dal değişikliklerini korumacı biçimde içerir ([07_revalidation.md](07_revalidation.md)). Keyfî Python için eksiksiz soy iddia edilmez.

## Tanı örneği

```json
{
  "lineage_scope": "output_lineage",
  "trace_complete": false,
  "reason": "opaque_call",
  "known_sources": ["REF-JCGM-100-2008"],
  "possible_sources": [],
  "unknown_dependencies": ["example.orbit.propagate: native kernel"]
}
```

## Uygulama (P4)

`ykn.tracing` yalnızca standart kitaplığı ve `ykn.catalog` katmanını kullanır; hesap yapmaz, kanıt kayıtlarına bağlanmaz.

- `ScientificSession(catalog=None, *, label, run_id, max_events, check_mutation, store_raw, persist_to)` bir bağlam yöneticisidir ve varsayılan olarak kapalıdır: oturum açılmadıkça hiçbir şey kaydedilmez. `input`, `apply`, `output`, `boundary`, `read` ve `branch` olayları açıkça üretir; `report(output, scope)` soy raporunu döndürür, `strict=True` ile eksik izde `IncompleteTrace` (`SE5001`) yükseltir.
- `ValueHandle` değişmezdir; değeri `.value` ile okunur. İşlem dışında `.value` okumak ya da tutamacı `bool` bağlamında kullanmak kaydedilmemiş Python akışıdır: ilki olaya `unrecorded_read` sınırı olarak yazılır, ikincisi hata verir. Dal koşulu `with s.branch(cond):` ile denetim kenarı olarak kaydedilir.
- Saflık katalog girdisinde `spec.capabilities.pure: true` ile bildirilir. İşlemin katalog durumu `declared_pure`, `purity_undeclared`, `not_in_catalog` ya da `no_catalog` olur; ilki dışındakiler izi eksik kılar.
- Yerinde değişim, girdi ve çıktıların parmak izleriyle (sha256) işlemden önce, sonra ve `output` anında denetlenir. Parmak izi alınamayan (kodlayıcının okuyamadığı ya da böyle bir nesne içeren) her işlem girdisi `unfingerprinted_input` sınırı olarak kaydedilir; çünkü onun yerinde değişimi görülemez. Çıktı ile girdi aynı değişebilir nesneye ulaşıyorsa (nesnenin kendisi ya da kap, `__dict__` veya `__slots__` üzerinden içerilen bir parçası) ve ikisinden birinin parmak izi yoksa ya da değişim denetimi kapalıysa `alias` sınırı yazılır. Paylaşılan nesne araması sınırlıdır (`MAX_SHARE_NODES`, 10 000 nesne); sınıra varan arama olası takma ad sayılır. Yalnızca yerel (C) nesnelerin ya da kapanışların içinde tutulan başvurular görülmez. Ham değer yalnızca `store_raw` ile saklanır; `sensitive` değerin özeti de tutulmaz.
- Olaylar tamamlanma sırasıyla numaralanır (`TE-000001`…); iç içe işlemin olayı üst işlemden önce gelir. Şemalar: [`trace_event`](../schemas/trace_event.schema.json), [`trace_run`](../schemas/trace_run.schema.json), [`lineage_report`](../schemas/lineage_report.schema.json). Elle yazılmış doğrulayıcı şemayla aynı kararı verir; çizge kuralları (sarkan kenar, çift üretim, döngü) ayrıca denetlenir.
- Eksiksizlik nedenleri: `run_open`, `run_error`, `run_interrupted`, `trace_truncated`, `purity_undeclared`, `not_in_catalog`, `no_catalog`, `opaque_call`, `unrecorded_flow` ve soyu ilgilendiren sınır türleri (`unfingerprinted_input` dahil). Raporda `reason` alfabetik ilk nedendir, `reasons` hepsini listeler. Soyun dışındaki bir işleme ait sınır soy değerine dokunuyorsa (örneğin o işlem paylaşılan girdiyi yerinde değiştirmiş olabilir) o işlem ve kendi soyu olası yöntem ve kaynak listesine girer. `executed` kapsamında yalnızca bir çağrıyı gizleyebilecek nedenler sayılır.
- `trace_complete: true` koşulludur. Hiçbir olayın kaydetmediği etki görülemez: saf bildirilmiş bir yöntemin genel durumu yazması ya da okuması izde iz bırakmaz. Rapor bu yüzden `assumptions` alanında, `output_lineage` soyundaki her işlemin saflık bildirimini `{"kind": "declared_pure", "method_id": ...}` olarak listeler; eksiksizlik yalnızca bu varsayımlar altında geçerlidir. `executed` kapsamı saflık varsaymaz ve listeyi boş bırakır.
- Koşular `.science/runs/<run_id>.json` dosyasına atomik yazılır (yapılandırma anahtarı `runs`; dizin Git'e girmez). Koşu kataloğa `catalog_digest`, `method_id`, simgeyle eşlenen uygulama ve kaynakça anlık görüntüsüyle bağlanır.
- CLI: `ykn trace show RUN --json` koşunun özetini, `ykn trace lineage RUN [OUTPUT] [--scope executed|output_lineage] --json` soy raporunu verir. Çıkış kodu eksiksiz izde 0, eksik izde 3, bulunamayan koşu ya da çıktıda 2'dir.

`ykn trace diff ÖNCE SONRA [--repeat KOŞU]` aynı iş akışının iki koşusunda her çıktının kaydedilmiş özetini karşılaştırır (`ykn.tracing.compare`): `unchanged`, `changed`, `nondeterministic` (değişmemiş kodla yapılmış tekrar farklı özet verdi) ya da `undetermined` (özet yok, çıktı eksik, koşu tamamlanmamış ya da kesilmiş, ya da iki koşunun aynı koşullarda yapıldığı gösterilemiyor). Çıktılardan önce koşullar karşılaştırılır (`conditions`): kaydedilmiş girdiler (sırayla, özetleriyle), üst düzey işlemlerin parametreleri (yöntem ve özetle; iç içe işlemler parametrelerini değişikliğin dokunabileceği koddan alır), koşunun ortamı (`environment`: Python sürümü ve gerçeklemesi, platform, makine) ve çağıranın bildirdiği bağlam (`context`). Her biri `same`, `different` ya da `unknown` olur; `same` olmayan her koşul bütün çıktıları `undetermined` yapar, çünkü fark da eşitlik de değişikliğe atfedilemez. Karşılaştırma bit düzeyinde eşitliktir (`basis: bit_identical`): tolerans içinde ya da dağılımda eşit çıktı burada `changed` görünür. Tek bir `--repeat` belirlenimsizliği gösterebilir, olmadığını kanıtlamaz. Yanıt yalnızca kaydedilmiş girdiler için geçerlidir; kod çalıştırılmaz.

**Koşu bağlamı.** `ScientificSession(..., context={"seed": 7, "dataset": "v3", "tolerance": 1e-9})` koşunun kaydedilmiş girdileri dışında dayandığı şeyleri bildirir (rastgele sayı tohumu, veri sürümü, protokol ayarı). Koşu belgesi yalnızca adları ve hepsinin tek parmak izini tutar, değerleri tutmaz. Her koşu `environment` alanını kendiliğinden yazar. İki alan da isteğe bağlıdır; bu alanlardan önce yazılmış bir koşunun ortamı bilinmez ve yeniden koşu karşılaştırmasında `unknown` sayılır. Değeri bir fonksiyon olan girdi (`function`, `method`, `builtin_function_or_method`) koddur: değişiklik tam da onu değiştirir. Bu yüzden veri girdisi gibi karşılaştırılmaz, `code_inputs` altında listelenir. Fonksiyonun kapanışındaki veri görülmez.

## P4 kabul testleri

Elle yazılmış beklenen çizgeyle karşılaştırılan durumlar: kullanılmayan çağrı; yöntemi yalnızca dal koşulunda kullanan hesap; ortak bağımlılık; çok çıktılı kapı; yerinde değişim ve takma ad; üreteç durumu; opak geri çağrı; yinelenen ve yeniden girişli çağrı; istisna; iş parçacığı ve görev yalıtımı; oturumlar arası tutamaç; serileştirme ve yeniden oynatma; döngü reddi; kesilmiş iz; ayıklama.

Çağrı düzeyindeki taban çizgisinin ilgisiz çağrıyı içerdiği, çıktıya özgü soyun içermediği ölçülür; alt küme iddiası yalnızca açık çizge varsayımları içinde yapılır. Dört kip ayrı kıyaslanır: kapalı, yalnızca üstveri, izleme ve çıktı soyu çıkarımı.
