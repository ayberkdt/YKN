# Katalog: statik dizin ve sorgu

Katalog, bir deponun bütün yöntem sözleşmelerinin, atıf bağlantılarının ve uygulama konumlarının sürümlenmiş, belirlenimci dizinidir. Ajan ve insan sorguları katalogdan yanıtlanır; kanıt ve iz kayıtları ona kimlikle bağlanır. Kimlik katmanları [veri modelinde](../architecture/03_data_model.md) tanımlıdır.

### SSS-PRV-004: Dizin, proje kodu çalıştırılmadan kurulur

- MUST: Tarayıcı kaynak dosyayı `ast.parse` ile veri olarak okur; proje modüllerini içe aktarmaz ve çalıştırmaz.
- MUST: Yalnızca sabit (literal) dekoratör bağımsız değişkenleri çıkarılır. Sabit olmayan ifade tahmin edilmez; `SE3002` tanısıyla `unsupported` olarak kaydedilir.
- MUST: Yıldızlı içe aktarma, koşullu tanım, üretilmiş API ve çözülemeyen yeniden dışa aktarma zinciri açıkça sınıflandırılır; belirsizlik hata ya da `unknown` üretir.
- MUST: Aynı girdi aynı baytları üretir: kayıtlar sıralıdır, yollar depo köküne göreli ve POSIX biçimindedir, kodlama UTF-8'dir.
- MUST: Katalog özeti şemayı, sözlük sürümünü ve girdi bildirimlerini kapsar; derleme zamanı özete girmez ve ayrı kaydedilir.

Çalışma zamanı taraması yalnızca güvenilen ortamda isteğe bağlı bir çapraz denetimdir. Tarayıcı P2'den beri `src/ykn/catalog/scan.py` dosyasındadır (fizibilite taslağı `prototypes/scan.py` testleriyle birlikte taşınıp silindi); ilk satırında `raise RuntimeError` bulunan modülün çalıştırılmadan dizinlendiği `tests/unit/test_catalog_scan.py` ve `tests/integration/test_catalog_cli.py` içinde sınanır. Katman testi `contracts` ve `catalog` paketlerinin `importlib`, `subprocess`, ağ modülleri ve `eval`/`exec`/`compile`/`__import__` çağrısı içermediğini denetler.

## Kaynak kökleri ve modül adları

`[tool.ykn] roots` taranacak dizinleri verir. Bir işlevin katalogdaki adı, projenin onu içe aktardığı addır.

- MUST: `__init__.py` taşıyan bir kök adını korur: `roots = ["mylib"]` ile `mylib/orbit.py` dosyası `mylib.orbit` olur. `orbit` olsaydı projenin kendi içe aktarmaları katalogdaki adlarla eşleşmez, çağrılar izlenemezdi.
- MUST: Kök projenin kendisiyse (`roots = ["."]`) testler, `conftest.py`, derleme çıktıları ve sanal ortamlar taranmaz. Sanal ortam adından değil, taşıdığı `pyvenv.cfg` dosyasından tanınır.
- MUST: Paketin içindeki `tests/` ya da `test/` dizini, içinde test dosyası varsa hiçbir kökte taranmaz.
- `ykn init` ve `ykn scan` kökü yerleşimden tahmin eder: içinde Python dosyası varsa `src/`, yoksa en üstteki paketler, onlar da yoksa projenin kendisi.

## Tarayıcının gördükleri

| Durum | Sonuç |
|---|---|
| Sabit bağımsız değişkenli dekoratör | `extracted` |
| `from ._scimeta import source as src` | Takma ad çözülür |
| `import scimeta as sm` ve `@sm.infrastructure(...)` | Modül takma adı çözülür |
| Sınıf içindeki metot | `Model.density` olarak kaydedilir |
| Değişkenle verilen anahtar (`@src(KEY, ...)`) | `unsupported`, `SE3002` |
| Dekoratör adı modülde ya da sınıf gövdesinde yeniden bağlanmış (atama, `def`, ikinci içe aktarma, `global`, yıldızlı içe aktarma) | `unsupported`, `SE3002`; bildirim çıkarılmaz |
| Modül takma adı düz nitelik okuması dışında kullanılmış (`sm.source = ...`, `setattr(sm, ...)`, `vars(sm)`, `sm.__dict__`, `other = sm`) | `unsupported`, `SE3002`; bildirim çıkarılmaz |
| `from ykn import source`, `from ykn.citations.scimeta import source`, `import ykn` ve `@ykn.source(...)` | Her zaman tanınır |
| `from . import _scimeta as sm` | Modül takma adı çözülür |
| Sabit kayıt nesnesine başvuru (`@source(JCGM_EQ_13)`) | `unsupported`, `SE3002`; ad çözülmez, çünkü statik okuyucunun göremediği bir yerde yeniden bağlanmış olabilir |
| Kayan noktalı sayı, çağrı, yıldızlı bağımsız değişken ya da işlem içeren bağımsız değişken | `unsupported`, `SE3002` |
| Eşsiz vekil taşıyan metin (`"\ud800"`) | `unsupported`, `SE3002`; UTF-8 bir JSON dosyası onu taşıyamaz |
| Dekoratör adı koşullu deyim (`try`, `if`) altında içe aktarılmış | `unsupported`, `SE3002` |
| Bildirimli işlev koşullu deyim altında tanımlanmış ya da adı kapsamında birden çok kez bağlanmış | `unsupported`, `SE3002`; hangi tanımın çalışacağı statik değildir |
| `typing.overload` saplamasındaki bildirim | `unsupported`, `SE3002` (uygulamayı işaretleyin); dekoratörsüz saplama kaydedilmez |
| Dekoratörsüz public işlev | `unclassified`, `SE3003` |
| `__all__` tek kez sabit liste ya da demet olarak bağlanmış | Modül düzeyinde yalnızca listelenen adlar public sayılır |
| Public olmayan bir işlevi yan bildirim adlandırıyor | İşlev kataloğa girer: hakkında söz söyleyen biri vardır. Adlandırılmayanlar dışarıda kalır |
| `__all__` dinamik | Bütün `_` ile başlamayan adlar public; dinamik durum kaydedilir |
| Yeniden dışa aktarma zinciri (`from ._linear import f`, paket `__init__` üzerinden) | Çözülür; yöntem kaydı `exports` altında bütün içe aktarma yollarını listeler |
| Döngülü zincir ya da dinamik `__all__` modülünden yıldızlı içe aktarma | `unresolved_exports` altında listelenir |
| Ad alanı paketi (`__init__.py` olmayan dizin) | Modül adı dizin yolundan türetilir |
| Sembolik bağ (dosya ya da dizin) | İzlenmez, `SE1003` |
| Yolu `:` ya da `\` içeren ya da UTF-8 olmayan dosya, kök dışına çıkan yapılandırılmış yol | `SE1003` ya da yapılandırma hatası |
| `_` ile başlayan dekoratörsüz işlev | Kaydedilmez |
| Sözdizimi hatası | `error`, `SE3001` |
| 2 MB'ı aşan dosya | `error`, `SE3004` |

Yeniden bağlama denetimi korumacıdır: ifade sırasına bakmaz ve aynı adın iki kez içe aktarılmasını da güvenilmez sayar. `exec` ve `eval`, `globals()` ya da `sys.modules` üzerinden yazma ve başka modülden yamalama statik olarak görülemez; dinamik Python davranışının tamamını çözmek hedef değildir. Tarayıcı kaynağın ne bildirdiğini raporlar, neyin çalıştığını iddia etmez. Taslağın kapsamadığı durumların hepsi P2'de yazıldı ve yukarıdaki tabloya eklendi: `__all__` ve yeniden dışa aktarma zinciri, yan bildirim (M0) ile dekoratör kayıtlarının birleştirilmesi (aşağıda), ad alanı paketleri, `typing.overload`, sembolik bağ ve dizin dışına çıkan yol denetimi, sabit kayıt nesnesine başvuru. `ykn` dekoratörleri her zaman tanınır; projeye kopyalanan dekoratör modülleri `pyproject.toml` içindeki `[tool.ykn] decorator-modules` listesinden okunur (varsayılan `_scimeta`) ve modül adının baştaki alt çizgisiz son parçasıyla eşleşir.

## Dizinin kurulması

Dizin kurucu üç girdiyi birleştirir: tarayıcı çıktısı, yan bildirim dosyaları ve kaynak deposu. Aynı simge için çelişen bildirimler sessizce birbirini ezmez; kurucu hatayla durur. Her kayıt dosya yolunu, simgeyi, başlangıç ve bitiş satırını, çıkarım durumunu, tanı kodunu ve kaynak özetini taşır.

Uygulama özeti iki bileşenlidir: ham baytların özeti ve normalleştirilmiş AST'nin özeti. AST özeti biçimlendirme ve yorum değişikliğine duyarsızdır, ancak genel değişkenlerden, yapılandırmadan ve bağımlılıklardan gelen davranışı görmez. Bu yüzden kanıtın bayatlaması üç düzeyde değerlendirilir: uygulamanın kendi özeti, bilinen bağımlılıklarının özetleri ve ortam (paket sürümleri). Çözülemeyen dinamik bağımlılık kaydı `incomplete` işaretler ve korumacı geçersiz kılmaya yol açar. Python'un `hash()` işlevi kalıcı kimlik için kullanılmaz.

Özetlenen kayıtlar kısıtlı bir kanonik JSON profiline uyar: anahtarlar dizgedir, ikili kayan noktalı sayı bulunmaz, metin NFC biçimindedir ve yinelenen anahtar reddedilir. Bu profil RFC 8785 (JCS) değildir ve öyle olduğu iddia edilmez ([ADR-0004](../decisions/ADR-0004-canonical-json.md); çalışan karşılığı `src/ykn/_core/canonical.py`).

Katalog kaynak değil üründür: depoya işlenmez, CI'da kurulur ve sürümle birlikte wheel içinde dağıtılır ([ADR-0003](../decisions/ADR-0003-catalog-storage.md)).

P2 uygulaması (`src/ykn/catalog/build.py`, `ykn catalog build`): katalog varsayılan olarak `.science/catalog.json` dosyasına yazılır (`[tool.ykn] catalog` ile değişir; `.gitignore` içindedir). Yöntem `@scientific_method` ile, yan bildirimle (`*.method.json`) ya da ikisiyle bildirilir. İkisinde de bildirilen alan aynı olmalıdır; farklıysa ya da bir `method_id` iki işlevde veya iki yan bildirimde bildirilmişse `SE3005`, aynı kaynak ve konum için iki farklı atıf bağlantısı varsa `SE2002` ile kurulum durur ve dosya yazılmaz. Kimsenin bildirmediği alan doldurulmaz, `missing` altında listelenir; yalnızca `revision` (1) ve `lifecycle` (`experimental`) varsayılanla doldurulur ve `defaulted` altında listelenir. Eksik `conditions` boş liste sayılmaz: böyle bir yöntem keşifte `conditional` olur, hiçbir zaman `compatible` olmaz. Uygulama kaydı işlevin AST özetini `source_digest` olarak taşır. Özet şunları kapsar: katalog ve yöntem şeması sürümü, kurucu kural sürümü (`ykn-catalog/1`), sözlük sürümü (henüz denetimli işlem sözlüğü olmadığı için `null`), `[tool.ykn]` ayarları, her girdi dosyasının CRLF→LF normalleştirilmiş metin özeti ve bütün kayıtlar. Derleme zamanı dosyaya hiç yazılmaz: aynı ağacın iki kurulumu bayt bayt aynıdır ve ADR-0003'ün CI denetimi baytları karşılaştırabilir. Yol ayırıcısı ve dosya sırasından bağımsızlık Windows yol nesneleri, karıştırılmış sıra ve CRLF ile benzetimle sınanır; iki gerçek işletim sisteminde karşılaştırma yapılmamıştır. `ykn catalog check` bellekte yeniden kurar ve özetleri karşılaştırır; bayat ya da elle düzenlenmiş katalog `SE3006` ve çıkış kodu 1 verir. Wheel içinde dağıtım ve CI adımı henüz yazılmamıştır.

## Sorgular

| Komut | Yanıt |
|---|---|
| `method find` | Sıkıştırılmış adaylar: kimlik, işlem, eşleşme sınıfı, eksik ve çelişen koşullar, simge, konum, iddia durumu |
| `method show <id> --detail <bölüm>` | Tek yöntemin istenen bölümü |
| `method compare <id> <id>` | İki sözleşmenin farkı; sıralama yapmaz |
| `refs reverse <ref>` | Kaynağı kullanan yöntemler |
| `impact --changed <dosya>` | Açık bağımlılıklar üzerinden etkilenen yöntem, iddia ve testler |
| `catalog check` | Çalışma ağacı ile katalog özetinin karşılaştırması |

```bash
scievidence method find --operation uq.covariance.propagate --require positive_weights=true --limit 5 --json
scievidence method show example.uq.linear_covariance --detail conditions --json
```

Sorgular salt okunurdur, sayfalıdır ve belirlenimcidir. Varsayılan yanıt tam dökümü içermez; sonuç sayısı ve bayt sınırı vardır. Kısmi yanıt `truncated: true` ve aynı katalog özeti için kararlı bir `next_cursor` taşır. Yanıt biçimi [find_response.schema.json](../schemas/find_response.schema.json) ile tanımlıdır ve en çok 25 eşleşme taşır.

P2'de `method find`, `method show`, `method compare` ve `catalog check` yazıldı (`src/ykn/catalog/query.py`); `refs reverse` ve `impact --changed` henüz yoktur. `method find` varsayılan olarak yalnızca `compatible` yöntemleri listeler, dışarıda kalanları uyarıyla sayar; `--require` yalnızca bildirilmiş `capabilities` ile karşılaştırılır (bildirilmemiş yetenek `unknown`), `--known` çağıranın bildiği koşul sonuçlarını verir (`not_applicable` gerekçe ister). İmleç sorguya ve katalog özetine bağlıdır; başka sorgunun imleci reddedilir. Keşif kanıt deposuna bakmadığı için bütün iddialar `unsupported` raporlanır (iddiayı `ykn evidence audit` değerlendirir). Bayat katalog sorguyu durdurmaz, `catalog_stale` uyarısıyla dosyadan yanıtlanır. Girdi özetleri tutsa bile katalog kaynaklardan yeniden üretilir ve özet karşılaştırılır: elle düzenlenmiş ve özeti yeniden hesaplanmış katalog da `catalog_stale` uyarısı verir. Yeniden üretim büyük ağaçta yaklaşık iki katı süre ister (1000 yöntemde ölçülen: yaklaşık 2 sn → 4 sn); `--no-rebuild-check` onu atlar; kendi özetini tutmayan katalog kullanım hatasıdır.

Her yanıt `catalog_digest` ve kaynak satırı içerir; böylece ajan seçtiği kodu açıp inceleyebilir ve bayat dizini reddedebilir (`SE3006`). Üç nitelik ayrı raporlanır: içerik ilgisi, uygulanabilirlik ve kanıt desteği. Bir yöntem uygulanabilir ama zayıf doğrulanmış, ya da iyi doğrulanmış ama sorulan duruma uygulanamaz olabilir. Sıkı politikada koşulu `unknown` olan yöntem eşleşme sayılmaz; `--include-conditional` ile ayrı listelenir.

## Depolama

MVP bellekte dizin ve JSON dosyaları kullanır. Ölçüm gerektirdiğinde salt okunur SQLite modeli (yöntemler, uygulamalar, bağlantılar, kanıtlar, kenarlar, koşullar ve tam metin dizini) eklenir; bu model JSON kayıtlarından her zaman yeniden üretilebilir. Çizge veritabanı, yalnızca ölçülmüş sorgu yükü gerektirirse değerlendirilir.

## P2 kabul testleri ve ölçümler

İçe aktarmada hata fırlatan modülün çalıştırılmadan dizinlenmesi; takma adlı içe aktarma; iç içe sınıf metodu; sözdizimi hatası; sabit olmayan dekoratör; sembolik bağ ve dizin dışı yol; yinelenen `method_id`; bayat özet; ekleme sırasından bağımsız çıktı; geçersiz enum ve JSON; Unicode ve uzun alan sınırları; eksik isteğe bağlı eklenti; kurulu wheel'in kaynaklarından üretilen dizin.

Ölçek kıyaslaması 100, 1 000, 10 000 ve 100 000 sentetik kayıtla yapılır; dizin boyutu, kurulum süresi, sorgu gecikmesinin ortancası ve 95. yüzdeliği ile bellek raporlanır. Ölçümden önce başarım vaadi verilmez.

Kurulu wheel ve kaynak dağıtımından ayrı ayrı katalog oluşturma ve karşılaştırma [temiz kurulum denetiminde](../tools/check_install.py) çalıştı ([V-109](../VERIFICATION.md)). Eksik isteğe bağlı eklenti senaryosu açık. [Kıyaslama betiği](../benchmarks/catalog_scale.py) dört boyutta çalıştırıldı. [V-107](../VERIFICATION.md) ölçüm kapsamını ve sonuçları verir.
