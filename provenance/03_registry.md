# Katalog: statik dizin ve sorgu

Katalog, bir deponun bütün yöntem sözleşmelerinin, atıf bağlantılarının ve uygulama konumlarının sürümlenmiş, belirlenimci dizinidir. Ajan ve insan sorguları katalogdan yanıtlanır; kanıt ve iz kayıtları ona kimlikle bağlanır. Kimlik katmanları [veri modelinde](../architecture/03_data_model.md) tanımlıdır.

### SSS-PRV-004: Dizin, proje kodu çalıştırılmadan kurulur

- MUST: Tarayıcı kaynak dosyayı `ast.parse` ile veri olarak okur; proje modüllerini içe aktarmaz ve çalıştırmaz.
- MUST: Yalnızca sabit (literal) dekoratör bağımsız değişkenleri çıkarılır. Sabit olmayan ifade tahmin edilmez; `SE3002` tanısıyla `unsupported` olarak kaydedilir.
- MUST: Yıldızlı içe aktarma, koşullu tanım, üretilmiş API ve çözülemeyen yeniden dışa aktarma zinciri açıkça sınıflandırılır; belirsizlik hata ya da `unknown` üretir.
- MUST: Aynı girdi aynı baytları üretir: kayıtlar sıralıdır, yollar depo köküne göreli ve POSIX biçimindedir, kodlama UTF-8'dir.
- MUST: Katalog özeti şemayı, sözlük sürümünü ve girdi bildirimlerini kapsar; derleme zamanı özete girmez ve ayrı kaydedilir.

Çalışma zamanı taraması yalnızca güvenilen ortamda isteğe bağlı bir çapraz denetimdir. Fizibilite taslağı `prototypes/scan.py` dosyasıdır; ilk satırında `raise RuntimeError` bulunan bir modülden beş simgeyi çalıştırmadan çıkardığı sınanmıştır.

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
| Dekoratörsüz public işlev | `unclassified`, `SE3003` |
| `_` ile başlayan dekoratörsüz işlev | Kaydedilmez |
| Sözdizimi hatası | `error`, `SE3001` |
| 2 MB'ı aşan dosya | `error`, `SE3004` |

Yeniden bağlama denetimi korumacıdır: ifade sırasına bakmaz ve aynı adın iki kez içe aktarılmasını da güvenilmez sayar. `exec` ve `eval`, `globals()` ya da `sys.modules` üzerinden yazma ve başka modülden yamalama statik olarak görülemez; dinamik Python davranışının tamamını çözmek hedef değildir. Tarayıcı kaynağın ne bildirdiğini raporlar, neyin çalıştığını iddia etmez. Taslağın kapsamadığı ve P2'de yazılacak durumlar: `__all__` ve yeniden dışa aktarma zincirinin çözülmesi, yan bildirim (M0) ile dekoratör kayıtlarının birleştirilmesi, ad alanı paketleri, `typing.overload`, sembolik bağ ve dizin dışına çıkan yol denetimi, sabit kayıt nesnesine başvuru (`@source(JCGM_EQ_13)`). Hangi dekoratör ve modül adlarının tanınacağı `pyproject.toml` içindeki `[tool.scievidence]` bölümünden okunur.

## Dizinin kurulması

Dizin kurucu üç girdiyi birleştirir: tarayıcı çıktısı, yan bildirim dosyaları ve kaynak deposu. Aynı simge için çelişen bildirimler sessizce birbirini ezmez; kurucu hatayla durur. Her kayıt dosya yolunu, simgeyi, başlangıç ve bitiş satırını, çıkarım durumunu, tanı kodunu ve kaynak özetini taşır.

Uygulama özeti iki bileşenlidir: ham baytların özeti ve normalleştirilmiş AST'nin özeti. AST özeti biçimlendirme ve yorum değişikliğine duyarsızdır, ancak genel değişkenlerden, yapılandırmadan ve bağımlılıklardan gelen davranışı görmez. Bu yüzden kanıtın bayatlaması üç düzeyde değerlendirilir: uygulamanın kendi özeti, bilinen bağımlılıklarının özetleri ve ortam (paket sürümleri). Çözülemeyen dinamik bağımlılık kaydı `incomplete` işaretler ve korumacı geçersiz kılmaya yol açar. Python'un `hash()` işlevi kalıcı kimlik için kullanılmaz.

Özetlenen kayıtlar kısıtlı bir kanonik JSON profiline uyar: anahtarlar dizgedir, ikili kayan noktalı sayı bulunmaz, metin NFC biçimindedir ve yinelenen anahtar reddedilir. Bu profil RFC 8785 (JCS) değildir ve öyle olduğu iddia edilmez ([ADR-0004](../decisions/ADR-0004-canonical-json.md); çalışan karşılığı `src/ykn/_core/canonical.py`).

Katalog kaynak değil üründür: depoya işlenmez, CI'da kurulur ve sürümle birlikte wheel içinde dağıtılır ([ADR-0003](../decisions/ADR-0003-catalog-storage.md)).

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

Her yanıt `catalog_digest` ve kaynak satırı içerir; böylece ajan seçtiği kodu açıp inceleyebilir ve bayat dizini reddedebilir (`SE3006`). Üç nitelik ayrı raporlanır: içerik ilgisi, uygulanabilirlik ve kanıt desteği. Bir yöntem uygulanabilir ama zayıf doğrulanmış, ya da iyi doğrulanmış ama sorulan duruma uygulanamaz olabilir. Sıkı politikada koşulu `unknown` olan yöntem eşleşme sayılmaz; `--include-conditional` ile ayrı listelenir.

## Depolama

MVP bellekte dizin ve JSON dosyaları kullanır. Ölçüm gerektirdiğinde salt okunur SQLite modeli (yöntemler, uygulamalar, bağlantılar, kanıtlar, kenarlar, koşullar ve tam metin dizini) eklenir; bu model JSON kayıtlarından her zaman yeniden üretilebilir. Çizge veritabanı, yalnızca ölçülmüş sorgu yükü gerektirirse değerlendirilir.

## P2 kabul testleri ve ölçümler

İçe aktarmada hata fırlatan modülün çalıştırılmadan dizinlenmesi; takma adlı içe aktarma; iç içe sınıf metodu; sözdizimi hatası; sabit olmayan dekoratör; sembolik bağ ve dizin dışı yol; yinelenen `method_id`; bayat özet; ekleme sırasından bağımsız çıktı; geçersiz enum ve JSON; Unicode ve uzun alan sınırları; eksik isteğe bağlı eklenti; kurulu wheel'in kaynaklarından üretilen dizin.

Ölçek kıyaslaması 100, 1 000, 10 000 ve 100 000 sentetik kayıtla yapılır; dizin boyutu, kurulum süresi, sorgu gecikmesinin ortancası ve 95. yüzdeliği ile bellek raporlanır. Ölçümden önce başarım vaadi verilmez.
