# YKN Rust çalışma alanı

Tek sahipli, çevrimdışı araştırma belleği. [Uncertis pilotu](../adoption/uncertis.md)
ve [ADR-0010](../decisions/ADR-0010-native-workspace.md) bu paketin kullanımını ve sınırlarını açıklar.

## Kurulum

Depo kökünde temiz bir Python 3.11+ ortamı, Rust 1.91.1, rustfmt, clippy ve
hedefin C araç zinciri gerekir. Wheel kuruluysa kullanım için derleyici gerekmez.

```sh
python -m pip install . maturin==1.16.0 pytest "tokenizers>=0.20,<1"
cd native
cargo fmt --all -- --check
cargo clippy --workspace --release --locked --all-targets -- -D warnings
cargo test --release --workspace --locked
cargo build --release --locked -p ykn-cli
maturin build --release --locked -i python
python -m pip install --no-index --find-links target/wheels ykn-workspace
python -I -m ykn memory --help
python -m pytest -q tests
```

Windows x64 ölçümü GNU hedefi, Zig 0.14.1 ve yerel dlltool uyarlayıcısı kullandı.
CI aynı adımları Linux, Windows ve macOS üzerinde standart araç zincirleriyle
koşar: Rust denetimleri, `maturin` wheel'i, kurulu wheel ile `tests` (24e7a2d,
çalıştırma 49124483154, üç platformda yeşil). Ana Python paketinin tek başına
kurulumu mevcut not komutları için yeterli.

PyPI'da `ykn` ve `ykn-workspace` adları henüz yayımlanmadı (ADR-0001). Rust
kurmadan kullanmak için `.github/workflows/wheels.yml` elle tetiklenir; üç
platformun abi3 wheel'ini (Python 3.11+) ve `ykn` dağıtımını çalıştırma
çıktısı olarak bırakır, yayımlamaz. İndirilen dosyalar bir dizine konup
`python -m pip install --no-index --find-links DIZIN ykn ykn-workspace` ile
kurulur.

## İlk kayıt

```sh
ykn memory init lab
ykn memory ingest lab research.md --dry-run
ykn memory ingest-git lab REPO COMMIT README.md --dry-run
ykn memory ingest lab research.md --stage
ykn memory review lab
ykn memory review lab PROPOSAL_ID --action accept --actor owner --key review-1
ykn memory search lab cubature
ykn memory doctor lab
ykn memory sync lab notes --stage
ykn memory backup lab lab.zip
ykn memory restore restored lab.zip
```

`research.md` yerine kendi notunu, `PROPOSAL_ID` yerine kuyruktaki `pid` değerini yaz.
Düz Markdown kaynağı, JSON ön bilgili YKN notu ve `{"schema_version":1,"records":[...]}`
manifesti kabul edilir. Aynı yerel yol ve içerik aynı öneriyi üretir. Bir inceleme
anahtarı yalnızca aynı aktör, eylem ve öneri kümesi için tekrar kullanılabilir.
Giriş kaynaklarını ayırmak için farklı kök klasör adları kullan.

`ingest-git` yerel Git deposunun kök dizinini ve tam commit özetini alır.
Seçilen UTF-8 dosyalarını Git nesnelerinden okur. İşlenmemiş çalışma
ağacı değişiklikleri dışarıda kalır. Her commit ve yol çifti ayrı bir
kaynaktır. Dizin, sembolik bağ ve alt modül kabul edilmez. Dosya başına
128 KiB ve çağrı başına 256 dosya sınırı vardır. Önizleme sonrası
`--stage` ile kuyruk oluşturulur.

```python
from ykn_workspace import Workspace

with Workspace.open("lab") as db:
    rows = [{"id":"t1","kind":"task","rev":1,"text":"Check scope","locator":"plan.md#scope"}]
    print(db.stage(rows))  # dry run
    print(db.stage(rows, dry_run=False))
    print(db.proposals())
```

Her çağrı ayrı bağlantı açar. Yerel Rust CLI aynı hizmeti kullanır.
Örneğin `echo '{"op":"doctor"}' | native/target/release/ykn-cli lab` depo kökünden
çalışır. Python CLI ayrıca dosya uyarlayıcıları, arşiv ve çalışma süreci sağlar.
Çıkışlar 0 başarı, 2 girdi, 3 çakışma, 4 bütünlük sorunu ya da eksik bağlam,
5 depolama hatası. `explain` için 0, sorgunun çalıştığını gösterir. Bilimsel
kararı `decision.status` alanından oku.

## Projeler arası dayanaklar

Bir çalışma alanı içinde hedef kaydın önce kabul edilmiş veya aynı kabul
işleminde bulunması gerekir. Bir bağlantıda proje belirtilmezse yalnız
aynı projedeki hedefler kabul edilir. Kimlikler bütün depoda tekildir.

```python
from ykn_workspace import Workspace

consumer = Workspace.open("lab", project="consumer")
rows = [{
    "id": "consumer.transform", "rev": 1, "kind": "method",
    "text": "Transform using the imported rule", "locator": "design.md#transform",
    "links": [{"relation": "uses", "target": "library.rule@1", "project": "library"}],
}]
print(consumer.stage(rows))  # preview
```

`uses`, `requires`, `cites`, `derives_from`, `implements` ve `related_to`
projeler arasında kullanılabilir. Destek ve karşı kanıt hedef iddiayla aynı
projede kalır. Sorgu daima `--project` içinde başlar. Her ek proje için bir
`--include-project` kullanılır. Seçilmeyen bağlantının adı yerel üstveride
kalır, hedefin metni yüklenmez. Eksik zorunlu bağlantı destek veremez.
Ters etki yalnızca yanıttaki `projects` kapsamı için yorumlanır.

```sh
ykn memory explain lab consumer.transform --project consumer --include-project library
ykn memory impact lab library.rule@1 --project library --include-project consumer
ykn memory ask lab consumer.transform --project consumer --include-project library --exact
```

`explain`, `ask` ve `resume` erişilen kayıtları indekslerle izler.
`loaded_records` materyalize edilen kayıt sayısıdır. Bağlı bileşen bütün
depoyu kapsıyorsa maliyet hâlâ büyüyebilir. `resume` ile metin tabanlı
`ask` varsayılan olarak 20, en fazla 200 başlangıç kaydı seçer. Kesilen
sonuçlar `partial` olur. `--at` bütün dahil edilen projeler için aynı
işlem sırasını sabitler.

## Notlar ve bağlam

Markdown başlıkları SDK'nın `parse_note`, `check_note` ve `NoteStore`
kurallarından geçer. Kabul edilen başlıklar `db.note_store(as_of_seq=1)`
ile aynı SDK nesnesine döner. Örneğin `db.note_store().standing("example.law")`
notun yapısal durumunu verir. `goal` denemenin hedefidir, dayanağı
`uses` belirler. Genel araştırma kayıtları ve SDK notları aynı şemaya
zorlanmaz. SDK notlarını kullanmak için ana YKN paketi gerekir.

Her bağlam öğesinin `project` ve `links` alanı bulunur. Her bağlantı
`relation` ve sabit `target` içerir. Bağlantıda `project` yoksa öğenin
projesi geçerlidir. Hedef öğe bütçeye sığmasa bile bağlantısı korunur.

```sh
ykn memory ask lab consumer.transform --exact --project consumer --include-project library --budget 2000 --tokenizer-json tokenizer.json
```

İsteğe bağlı `tokenizers` paketiyle yerel JSON seçilebilir. Python API'sinde
`db.ask("example.law", exact=True, token_counter=lambda text: len(encoder.encode(text)))`
ve `db.resume(token_counter=...)` aynı yolu kullanır. `token_count` yalnızca
yanıttaki `prompt` dizgesine aittir. Bu dizge doğrudan modele gönderilecek
metindir. Öğeler, ilişkiler, sorgu, proje kapsamı, işlem sırası, eksikler ve
kesilme bilgisi birlikte sayılır. Üstveri bile sığmazsa çıkış 4 döner.
Sayaç verilmediğinde `token_estimate` yaklaşımı sürer. Yerel tokenizer
eklenti belirteçleri, kırpma ve dolguyu devre dışı bırakır. Modelin kendi
sohbet şablonu ve hizmetin eklediği belirteçler ayrıca hesaplanmalıdır.

## Soruya göre araştırma bağlamı

`Workspace.research` seçilen yöntemleri aynı işlem sırasındaki kayıtlarla
karşılaştırır. İlk sorgu koşulları ve yetenekleri getirir. Bir sonraki
sorgu aynı `snapshot` ile yalnızca ihtiyaç duyulan ayrıntıyı alabilir.

```python
from ykn_workspace import Workspace

db = Workspace.open(".ykn/uncertis", "uncertis")
methods = ["uncertis.positive_gaussian_rule", "uncertis.directional_gaussian_rule"]
first = db.research(methods, facts={"dimension": 3, "degree": 5})
evidence = db.research(methods, facets=["evidence"], as_of_seq=first["snapshot"])
print(first["prompt"])
print(evidence["prompt"])
```

Komut satırında `--facet` tekrarlanabilir. Örneğin şu sorgu kaynak ve
deneme kayıtlarıyla kanıt kararlarını birlikte ister.

```shell
ykn memory research .ykn/uncertis uncertis.orbital_cubature_transform --project uncertis --facet notes --facet evidence --budget 3200
```

| Seçim | Getirilen bilgi |
|---|---|
| `conditions`, `capabilities`, `limitations` | Yöntem koşulları, sınırları ve ilgili özetler. Özdeş koşullar bir kez görünür |
| `ports`, `documentation` | Tam girdi ve çıktı tanımları veya özeti doğrulanmış Python kaynağından açıklama |
| `equations` | Dekoratör ve açıklama içindeki yerel denklem kimlikleri ayrı listelenir. Konumlar için `--registry DOSYA` verilir |
| `evidence` | Aynı yöntem revizyonuna bağlı iddialar, politika kararı, ölçüt, kapsam, güven ve uygulama durumu |
| `notes` | SDK notları, dayanaklar, açık sorular ve aynı hedef revizyonundaki denemeler |
| `relations` | İncelenmemiş keşif adayları. Bu seçim olmadan keşif çalışmaz |

`--facts` bir JSON nesnesi alır. `x_controls` içindeki `one_of`, kapalı
`integer_range` ve seçiciye bağlı `integer_ranges` için `matches`,
`conflict` veya `unknown` döner. Bildirilmeyen değerler bilinmiyor kalır.
Bir koşulun özetle eşleşmesi analitik varsayımı ispatlamaz. Çerçeve,
dağılım ve kullanım amacı kendiliğinden tahmin edilmez.

Modele yalnızca `prompt` gönderilir. Tam karşılaştırma bütçeye sığmazsa
sonuç `partial` olur ve eksik yöntemler üzerinden seçim yapılmaz.
Üstveri dahi sığmazsa komut çıkış 4 verir. `--tokenizer-json` ile
serileştirilmiş metin sayılır. Varsayılan tahmin UTF-8 bayt sayısının
üçe bölümünü yukarı yuvarlar. Uzak modelin tüketimi ayrıca ölçülür.

Bütçe aşılınca alanlar sabit sırayla düşer (`degraded`). Bilimsel içerik
en sona kalır: önce denklem metni ve kaynakça, kimlikler en son;
sınırlamalar, iddialar ve kimlikler ise bütün öteki alanlardan sonra.
Koşullar hiç düşmez; sığmazlarsa karşılaştırma bütünüyle atlanır.
Düşen bilimsel içerik `loss` alanında tek tek adlandırılır (`conditions`,
`limitations`, `equations`, `claims`): bir öğe ancak metni modele giden
`prompt` içinde geçiyorsa korunmuş sayılır. Kayıp varsa `gaps` içinde
`scientific content lost: ...` satırı çıkar. `expand` alanı düşenleri geri
getiren istekleri verir: yöntem başına bir istek, gereken seçimler ve aynı
`as_of_seq`. Bu istekler aynı revizyonu okur, yani ilk paketle çelişmez.

```python
pack = db.research(methods, facets=["conditions", "documentation"], max_tokens=800)
for request in pack.get("expand", []):
    more = db.research(request["keys"], facets=request["facets"], as_of_seq=request["as_of_seq"])
```

## Otomatik bağlantı keşfi

```powershell
ykn memory discover .ykn/uncertis --project uncertis
ykn memory discover .ykn/uncertis uncertis.orbital_cubature_transform --project uncertis --stage
```

`Workspace.discover(key=None, include_projects=(), as_of_seq=None, limit=20, stage=False)`
güncel yöntem sözleşmelerini karşılaştırır. Diğer projeleri
`--include-project` ile seçin. `--at` geçmişi salt okunur açar.
Yöntem kimliği verilirse adayın bir ucu o yöntem olmalıdır.

* Aynı `semantic` değerli çıktı ile girdi, `output_to_input` adayıdır.
  Bildirilmiş birim, referans çerçevesi ya da boyut uyuşmazlığı çifti eler.
  Eksik alanlar ve simgesel boyutlar `unknown` listesinde kalır.
* Uyumlu ortak çıktılar aynı işlem için `alternative_method`, farklı
  veya belirsiz işlemler için `shared_quantity` üretir. Aynı kaynak ve
  konum da varsa ayrıca `shared_basis` önerilir.
* Bu kurallar serbest metni, birim dönüşümlerini ve tüm uygulama koşullarını
  çözmez. Her aday `review_required` durumundadır. Varsayılan sorgu yazmaz.
  `--stage` sanıları `candidate_for` bağlarıyla kuyruğa koyar.
  Arada yöntem revizyonu değişmişse kabul işlemi reddedilir.
  Sanılar kabul edilse bile destek ve etki hesabına girmez.

Sınırlar 10.000 sözleşme, 64 MiB yöntem verisi ve liste başına 128 öğedir.
Sorgu en çok 50.000 çifti inceler ve 1–200 sonuç döndürür. Kesilme
`truncated` alanında gösterilir. Tek akışın 64 eşleşmeden fazla gerekçesi
varsa `basis_truncated` işaretlenir.

## Bilimsel kanıt

Önceki pytest biçimine ek iki makbuz türü vardır. Her ikisi de iddia
revizyonunu `claim_pin` ile sabitler. İçerik özeti, konu sürümü, kapsam,
tür, sonuç, zaman ve oracle alanları kontrol edilir.

* `ykn-lean-artifact/2` teorem adını, araç zincirini, kaynak özetini,
  sıfır çıkışı ve boş aksiyom listesini denetler. [Kayıtlı hedef](crates/kernel/src/recurrence.json)
  ile iddia metni, varsayımlar, kapsam ve [Lean eşlemesi](../formal/Alignment.lean)
  uyuşmalıdır. Eski v1 makbuzu tek başına destek sağlamaz.
  Soyut yinelemenin fiziksel yorumu açık kalır. Depo kökünden
  `python tools/lean_evidence.py --output proof.json --check-workspace proof-lab`
  güvenilen Lean hedefini derler ve yeni bir dizinde kararları sınar.
  Önceden saklanmış makbuzu okumak Lean'i çalıştırmaz.
* `ykn-study-artifact/1` sayısal test, yakınsama, deneysel geçerleme
  ve kıyaslama kayıtlarında boş olmayan `protocol` ve `checks` ister.
  Her gözlemde `criterion`, `observed` metinleri ve `passed` mantıksal
  değeri bulunur. Olumlu sonuç bütün gözlemlerin geçmesini gerektirir.
  Biçim ve tutarlılık kontrolü deneyin bağımsız tekrarını sağlamaz.

## Veri ve karar sınırları

* `domain` kimlikleri, NFC metnini, pozitif revizyonu, sabitlenmiş bağlantıları
  ve tamsayı üstverisini doğrular. `storage` SQLite WAL ve SHA-256 nesne
  deposunu yönetir. `kernel` kapsamı, dayanakları ve karşı kanıtı değerlendirir.
  `service` bunları birleştirir. `bindings` PyO3 üzerinden toplu isteklerde GIL'i bırakır.
* Şema 1, 0'dan ilk kurulumu destekler. Bilinmeyen sürümler reddedilir.
  Toplu kayıt tek işlemde kabul edilir. Nesne önce yazıldığı için iptal
  sonrasında başvurulmayan dosya kalabilir. Eski sürümler korunur.
  `--at N` işlem sırasını sabitler. Nesne kaybı geçmiş sorgularda da bildirilir.
* `--project` okuma filtresidir. Kimlikler, kuyruk, yönetim, inceleme ve yedek
  aynı depoyu paylaşır. Erişim sınırı gereken projelerde ayrı dizin ve işletim
  sistemi izinleri kullan. Yedek, reddedilen ve bekleyen öğeleri de içerir.
  SHA-256 kazara bozulmayı saptar. İmza ya da şifreleme sağlamaz.
* `lookup` ve FTS5 `search` kayıt getirir. `impact` gelen bağlantıları tarar,
  `related_to` ve `candidate_for` kenarlarını atlar. Sonuç bir inceleme listesidir.
  `impact STORE PATH --file` verilen anlık görüntüde yöntem konumları
  ve `meta.dependencies` içindeki adları tarar. Dosyayı açmaz. Eşleşen
  yöntemler ve etkileri tekilleştirilir. Bildirilen kenarlarla sınırlı
  sonuç `declared_only`, eşleşme yoksa `partial` döner.
  `doctor` nesne, yabancı anahtar, arama ve kenar tutarlılığını denetler.
  `reindex` yalnızca FTS5'i yeniler. Arşiv, yeni ve boş bir yola geri yüklenir.
* `ask --exact` kimlikle başlar. Metin araması bütün terimleri ve kimlik
  sırasını kullanır. `resume` güncel görev, karar, deneme, koşu, soru ve
  sanıları öne alır. Varsayılan bütçe her öğenin UTF-8 bayt uzunluğundan yaklaşık
  hesaplanır. Zarf ve eksik listeleri bütçenin dışındadır. `omitted`,
  `gaps` ve `coverage` birlikte okunur. Döngüler ve bayat dayanaklar
  tam kapsam sayılmaz. Bir başka iddiaya dayanan kanıt ihtiyatla dışlanır.
* `explain` kapsam için sonlu değer kümelerini, noktaları, kapalı tamsayı
  aralıklarını ve açıkça belirtilmiş `any` biçimini işler. Geçer kanıt için
  konu özeti ve ilgili kanıt dosyası denetlenir. `release` altında geçen bir
  kanıt yalnızca `Workspace.explain` HMAC tasdikini (`ykn_workspace.attest`,
  `YKN_ATTESTATION_KEY`) doğrularsa sayılır; tasdik `meta`, kanıt dosyası özeti
  ve kaydın bağlantılarını kapsar. Doğrulanmayan kanıt `unverified_trust` ve
  `trust_reason` ile kalır. `ask`, `resume` ve Rust CLI tasdik doğrulamaz,
  ihtiyatlı yanıtı korur.
* `ykn memory tools` tek yerleşik aracı listeler. `run STORE ykn.kernel.evaluate@1 CLAIM`
  önce istek özetini gösterir. İncelenen özeti `--approve` ile tekrar vermek
  kararı ayrı bir Python sürecinde yeniden hesaplar. İstek ve çıktı 64 KiB,
  süre en çok 10 saniyedir. Ortam daraltılır ve geçici dizin kullanılır.
  Çıktı bir koşu önerisidir. Bu araç bağımsız doğrulama sağlamaz.
  Genel amaçlı kod çalıştırma, işletim sistemi düzeyinde ağ ve bellek
  yalıtımı yoktur. Yalnızca güvenilen yerel kurulumla kullanılmalıdır.

## Özgün iş paketleri

| Paket | Durum | Ölçülen kapsam ve açık kabul koşulu |
|---|---|---|
| WP00 | implemented | 47 pilot kaydı. On sorunun bağımsız yanıtları ve kullanıcı süreleri bekliyor |
| WP01–02 | verified in scope | Kimlik, ebeveyn, geri alma, eşzamanlı inceleme, eksik dosya ve arşiv. Güç kesintisi ve ileri şema geçişi denenmedi |
| WP03–04 | implemented | CLI, Python API, Markdown, manifest, sabit Git sürümünden seçili dosyalar ve Uncertis çalışma ağacı |
| WP05–06 | implemented | Sürdürme, bağlı kanıt, açık sorular, bütçe ve kesinti bildirimi. Beş gerçek görevde insan değerlendirmesi bekliyor |
| WP07–08 | verified in scope | 512 karar karşılaştırması, 11 pilot iddiası, döngü ve sürüm değişiklikleri. Genel iddia zincirleri ve silme senaryoları açık |
| WP09 | verified in scope | Windows x64 wheel, PyO3, bağımsız CLI, toplu API; CI wheel'i Linux, Windows ve macOS'ta derleyip testleri kurulu wheel ile koşar. Yayımlanmış wheel yok |
| WP10–11 | pending | [SQL ölçümü](../benchmarks/workspace.py) yapıldı. CSR, delta ve önbellek için gerçek yükte ek yarar gösterilmedi |
| WP12 | implemented | Yerleşik karar tekrarı, onay ve zaman aşımı. Güvenilmeyen süreçler için kaynak yalıtımı açık |
| WP13–14 | pending | FTS5 tabanı var. Anlamsal arama ve ek hesaplama arka uçları bağımsız yarar ölçümüne bağlı |
| WP15 | implemented | SDK'da [Lean yinelemesi](../formal/Recurrence.lean) ve dışa aktarma, yerel arşiv dönüşü. Ortak hizmet ve kullanıcı kabulü açık |
