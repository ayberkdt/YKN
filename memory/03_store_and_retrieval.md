# Depo ve erişim

Bu belge, [kayıt alışkanlığı](02_capture.md) M0 ölçümünü geçtikten sonra kurulacak en küçük altyapıyı tanımlar. M1 ile not çekirdeği, not dosyası ayrıştırıcısı ve dört kesin yol komutu (`check`, `show`, `why`, `impact`) `ykn.memory` paketinde ve `ykn` komut satırında çalışır. M2 ile yeniden kurulabilen dizin (`ykn index build`), tam metin araması (`ykn search`) ve `method` notunun `method_id` alanı, M3 ile bağlam paketi (`ykn bundle`) eklenmiştir.

## Tek doğruluk kaynağı

Yetkili kayıt Git'teki not dosyalarıdır. Arama dizini, dayanak çizgesi ve bağlam paketleri bu dosyalardan yeniden üretilen türevlerdir; silinip baştan kurulabilirler ([ADR-0008](../decisions/ADR-0008-notes-as-files.md)). Bu ayrım Lean'deki kaynak dosya ve derleme çıktısı ayrımıyla aynıdır.

| Katman | İçerik | Yetkili mi |
|---|---|---|
| Not dosyaları | Bildirimler; Git geçmişi sürümleri taşır | Evet |
| Dosya deposu | Büyük dosyalar (veri, çıktı, PDF), SHA-256 özetiyle adlandırılır | Evet |
| Dizin | Notların başlıkları ve tam metin araması için terim tablosu (M2); ters dayanak tablosu yazılmadı | Hayır; yeniden kurulur |
| Bağlam paketi | Bir soru için derlenmiş not alt kümesi | Hayır; geçicidir |

Dizin için SQLite ve onun FTS5 eklentisi öngörülmüştü. Bu makinedeki Python 3.12.1 ile gelen SQLite 3.43.1'de FTS5 kullanılabilir durumdadır; başka kurulumlarda denetlenmesi gerekir. M2'de dizin standart kütüphanenin `sqlite3` modülüyle yazılmış, FTS5 kullanılmamıştır: sözcükleme ve sıralama Python'da tanımlıdır, SQLite yalnızca bunların çıkardığı terim tablosunu saklar. Böylece yanıt, SQLite'ın FTS5 ile derlenip derlenmediğine ve FTS5 sürümünün sıralama formülüne bağlı değildir ve dizinden gelen yanıt dosyalardan hesaplanan yanıtın aynısıdır. Dizin not dosyalarının gerisinde kalmışsa sorgu bunu `index_stale` uyarısıyla bildirir ve yanıtı dosyalardan yeniden okur; sessizce eski yanıt vermez.

Büyük dosyalar not dosyasına gömülmez. Dosya önce geçici bir ada yazılır, özeti hesaplanır, sonra özet adıyla yerine taşınır; not ona `sha256:` özetiyle başvurur. Özetin tutması içeriğin değişmediğini gösterir, doğru olduğunu göstermez.

## Not dosyası biçimi (M1)

[Kayıt alışkanlığı](02_capture.md) belgesindeki biçim M1'de aşağıdaki ayrıntılarla sabitlenmiştir. Belgelerin açık bıraktığı her noktada en basit seçenek alınmıştır; ayrıştırıcı `src/ykn/memory/files.py` dosyasıdır.

| Konu | Karar |
|---|---|
| Not deposu | Git altında bir dizin; komutlarda `--store` ile verilir, varsayılanı `notes` |
| Dosya | Dizin içinde her derinlikteki her `*.md` dosyası tek bir not sürümüdür |
| Dosya adı | `<kimlik>@<sürüm>.md`, örneğin `example.stats.mean_variance@1.md`; başlıktaki `id` ve `rev` ile uyuşmazsa kusur. Her sürüm ayrı dosyadır, eski sürüm dosyası silinmez |
| Başlık | İlk satır tam olarak `---`; başlık bir sonraki tam `---` satırına kadar sürer ve tek bir JSON nesnesidir. Ayrıştırma kanonik JSON'un katı ayrıştırıcısıyladır: yinelenen anahtar ve `NaN` reddedilir |
| Gövde | İkinci `---` satırından sonrası; serbest Markdown, hiçbir denetime girmez |
| Kodlama | UTF-8; `\r\n` satır sonu `\n` gibi okunur; BOM ile başlayan dosya ilk satır kuralını bozar |
| Depoya girmeyenler | Adı `.` ile başlayan dosya ve dizinler, üst düzeydeki `proposed/` dizini (sayısı uyarı olarak bildirilir), `.md` olmayan dosyalar |
| Sınırlar | 256 KiB'tan büyük dosya okunmaz; sembolik bağ izlenmez; çok derin iç içe başlık reddedilir (`SE1003`) |

Tanı kodları veri modelindeki kayıt ailesinden gelir ([03_data_model.md](../architecture/03_data_model.md)): `SE1001` biçim ve tek not kuralları (şema), `SE1002` yinelenen anahtar ya da sonlu olmayan sayı, `SE1003` boyut, derinlik ve bağ sınırı, `SE1004` notlar arası kurallar (tanımsız ya da kaydı olmayan sürüme dayanak, yinelenen sürüm, denemeye dayanan türetilmiş not, döngü). Her kusur dosyanın depo içindeki yolunu ve, bulunabiliyorsa, satırını (JSON hatasının ya da kusurlu alanın satırı) taşır. Bir dosya hiç ayrıştırılamazsa notlar arası kurallar denetlenmez, çünkü o dosyaya dayanan notlar yanlışlıkla "tanımsız dayanak" kusuru alırdı; bu durum uyarı olarak bildirilir.

`check` kusur yoksa `0`, kusur varsa `2` (biçim, şema ve notlar arası kurallar şema hatası sayılır), bir dosya okunamadıysa `3` döner. M1'de politika katmanı olmadığından `check` `1` döndürmez; bayat not kusur değildir, sorgu sonucudur. Kusurlu bir depoda `show`, `why` ve `impact` yanıt vermez ve `2` döner. [ADR-0008](../decisions/ADR-0008-notes-as-files.md) içindeki, işlenmiş bir sürüm dosyasının Git farkında değiştiğini bulan denetim M1'de yazılmamıştır.

### Python'dan

Aynı sorgular sözlüklerle de çalışır; dosya gerekmez. Örneği bir test koşturur.

```python
>>> from ykn.memory import dependents, footprint, standing
>>> store = [
...     {"id": "example.stats.iid_sample", "kind": "axiom", "rev": 1, "basis": "assumption",
...      "statement": "X_i are i.i.d. with mean mu and finite variance."},
...     {"id": "example.stats.sample_mean", "kind": "definition", "rev": 1,
...      "statement": "m = (X_1 + ... + X_n) / n."},
...     {"id": "example.stats.mean_unbiased", "kind": "result", "rev": 1,
...      "statement": "E[m] = mu.",
...      "uses": ["example.stats.iid_sample@1", "example.stats.sample_mean@1"]},
... ]
>>> standing(store, "example.stats.mean_unbiased")
('grounded', [])
>>> footprint(store, "example.stats.mean_unbiased")["axioms"]
['example.stats.iid_sample@1']
>>> dependents(store, "example.stats.iid_sample")
['example.stats.mean_unbiased']
```

Varsayım değişince eski sürüm yerinde kalır, yenisi eklenir; ona dayanan not bayatlar:

```python
>>> store.append({**store[0], "rev": 2, "statement": "X_i are exchangeable."})
>>> standing(store, "example.stats.mean_unbiased")
('stale', ['example.stats.mean_unbiased@1 pins example.stats.iid_sample@1; current is @2'])
```

## Dizin ve arama (M2)

M2'de belgelerin açık bıraktığı noktalar en basit seçenekle kapatılmıştır. Kod `src/ykn/memory/search.py` (sözcükleme, eşleşme, puan, sıra, sayfa) ve `src/ykn/memory/index.py` (kurma, tazelik) dosyalarındadır.

| Konu | Karar |
|---|---|
| Yer | Varsayılan `<depo>/.ykn/index.sqlite`; `--index` ile değiştirilir. Nokta ile başlayan dizin depo taramasına girmez; `.gitignore` onu Git dışında tutar |
| Kurma | `ykn index build`; kusurlu depoda kurulmaz (`2`). Dosya geçici bir ada yazılır, sonra yerine taşınır. Dosya özetleri okumadan önce ve sonra alınır; arada değişmişse kurma bırakılır (`3`) |
| İçerik | Her not sürümü (eski sürümler dahil), her terimin alan başına sayısı ve kurulduğu dosyaların SHA-256 özetleri. Biçim ve sözcükleme sürümü tutulur; başka sürümle kurulmuş dizin kullanılmaz |
| Tazelik | Her sorguda dosyalar aynı taramayla yeniden özetlenir ve dizindeki özetlerle karşılaştırılır. Fark varsa uyarı `index_stale` (eklenen, silinen, değişen dosya sayısıyla), dizin yoksa `index_missing`, açılamıyor ya da başka sürümse `index_unreadable`; üç durumda da yanıt dosyalardan hesaplanır ve çıkış kodu `0` kalır. Sorgu dizini salt okunur açar |
| Sözcükleme | Büyük-küçük harf katlanır, NFKD ayrıştırması yapılır, birleşen işaretler atılır, noktasız ı `i` okunur; terim, harf ve rakamlardan oluşan en uzun dizidir (en çok 64 karakter). `İstanbul` ile `istanbul` aynıdır; `mean_variance` iki terimdir |
| Alanlar ve ağırlıklar | `id` 8, `method_id` 8, `statement` 4, `gaps` 2, `sources` 2, gövde 1 |
| Eşleşme | Sorgu terimi, kendisiyle başlayan terimle eşleşir; not, her sorgu terimi bir yerde eşleşirse sonuca girer. Yalnızca güncel sürümler aranır |
| Puan | Eşleşen her terim için alan ağırlığı çarpı alandaki sayısı (en çok 3), terim sorgu terimine eşitse iki katı. Tamsayıdır; puan doğruluk ya da destek değildir |
| Sıra | Puan azalan, sonra kimlik, sonra sürüm |
| Süzgeçler | `--kind`, `--namespace` (kimliğin ilk parçası), `--method-id` (tam eşleşme; yalnız başına verilebilir, o zaman puan 0) |
| Sayfa | `--limit` 1–25 (varsayılan 10). Sürüyorsa yanıt `truncated: true` ve `next_cursor` taşır. İmleç kaydırmayı ve depo özeti, sorgu terimleri ve süzgeçlerden türetilen bir bağı taşır: dizin silinip kurulsa da aynı sayfayı verir, dosyalar ya da sorgu değişmişse `2` ile reddedilir |
| Çıkış kodları | Boş sorgu, 16'dan çok terim, geçersiz süzgeç ya da imleç `2`; kusurlu ya da bulunamayan depo `2`; okunamayan dosya `3` |

Yazılmayanlar: ters dayanak tablosu (`impact` dosyalardan hesaplanır; ölçülmüş bir ihtiyaç yok), benzerlik araması ve gömme vektörleri ([ertelendi](04_deferred.md)), FTS5, eski sürümlerde arama. Kabul testleri `tests/integration/test_search_cli.py` ve `tests/unit/test_memory_index.py` içindedir: dizin silinip kurulunca bütün sorguların JSON yanıtları aynıdır ve dosyalardan hesaplanan yanıtlarla, dizin alanları dışında, aynıdır; değişen bir dosya `index_stale` uyarısı verir.

## İki ayrı yol

Sorgular iki yoldan birine girer ve yollar birbirinin yerine geçmez.

| | Kesin yol | Yaklaşık yol |
|---|---|---|
| Sorular | Neye dayanıyor, ne etkilenir, daha önce denendi mi, hangi sürüm | Buna benzer ne var, hangi yöntem aday olabilir |
| Araç | Kimlik, sürüm, `uses` çizgesi | Tam metin araması (M2); benzerlik araması ertelendi |
| Yanıt | Eksiksiz ya da açıkça `partial` | Sıralı adaylar; hiçbiri dayanak sayılmaz |

Yaklaşık yoldan gelen bir aday, `uses` listesine elle yazılana kadar hiçbir notun dayanağı olmaz. Sıralama puanı doğruluk ya da destek puanı değildir. Kesin yolda kısaltma yapılmaz: bir sonucun dayanak kapanışı bütçeye sığmıyorsa yanıt `partial` olarak işaretlenir ve neyin eksik kaldığı söylenir.

## Komutlar

İlk sürümde beş komut yeterlidir. Hepsi çevrimdışı çalışır, `--json` çıktısı verir ve deponun [çıkış kodlarını](../architecture/03_data_model.md) kullanır: `0` başarı, `1` politika ihlali, `2` kullanım ya da şema hatası, `3` işlem tamamlanamadı.

| Komut | İş | Yol |
|---|---|---|
| `check` | Not dosyalarını şema ve [altı kural](01_axiomatic_notes.md) ile denetler | Kesin |
| `show <kimlik>` | Notu, `standing` değerini ve gerekçelerini verir | Kesin |
| `why <kimlik>` | `footprint`: aksiyomlar, gözlemler, kaynaklar, boşluklar | Kesin |
| `impact <kimlik>` | `dependents` ve hedefe yönelik denemeler | Kesin |
| `search <metin>` | Tam metin araması; tür ve ad alanı süzgeçleri | Yaklaşık |
| `index build` | Dizini not dosyalarından yeniden kurar | — |
| `bundle <kimlik> --budget N` | Bir model için bağlam paketi: önce dayanak kapanışı, sonra ilgili notlar | Kesin; adaylar yaklaşık |

İlk dört komut M1'de `ykn check`, `ykn show`, `ykn why` ve `ykn impact` adlarıyla, `ykn search` ve `ykn index build` M2'de, `ykn bundle` M3'te yazılmıştır. Paket adı kararı açıktır ([ADR-0007](../decisions/ADR-0007-product-scope.md)); kodda `ykn` kullanılır.

## Bağlam paketi

Bir modele bütün belleği vermek yerine soruya yetecek kadar not verilir. Paket şu alanları taşır: soru, notların alındığı Git commit'i, seçilen notlar (kimlik, sürüm, `standing`), zorunlu dayanak kapanışı, ilgili denemeler, açık sorular, kapsam (`complete` ya da `partial`) ve belirteç tahmini.

Sıra sabittir. Önce sorulan notun dayanak kapanışı ve boşlukları girer; bunlar bütçeye sığmıyorsa paket `partial` olur ve model bunu görür. Kalan bütçe yaklaşık yoldan gelen adaylara verilir. Bir notun özeti kaynağının yerine geçmez; her öğe kimliğini ve sürümünü taşır, model aslını isteyebilir. Notlardaki metin veridir, talimat değildir ([SSS-AGT-005](../AGENTS.md)).

M3'te belgelerin açık bıraktığı noktalar en basit seçenekle kapatılmıştır. Kod `src/ykn/memory/bundle.py`, yanıt şeması [bundle.schema.json](../schemas/bundle.schema.json) dosyasındadır; şema geliştirme bağımlılığı `jsonschema` ile testte sınanır, paket kendi elle yazılmış denetimini (`check_bundle`) kullanır.

| Konu | Karar |
|---|---|
| Komut | `ykn bundle <kimlik>[@sürüm] --budget N`; isteğe bağlı `--question METİN` (soru; aynı metin aday aramasına da verilir), `--candidates K` (0–25, varsayılan 10), `--body` (not gövdelerini ekler), `--store`, `--json`. Hedefsiz, yalnızca soruyla paket yazılmadı |
| Bütçe birimi | Tahmini belirteç (`estimated_tokens`). Bir öğenin boyu, `est_tokens` alanı dışındaki SE-CJ1 kanonik JSON baytlarıdır (UTF-8); tahmini `ceil(bayt/4)`. Bu belirlenimci bir boy ölçüsüdür, herhangi bir modelin belirteç sayısı değildir ve ondan büyük ya da küçük olabilir. Bütçe yalnızca öğeleri kapsar; çerçeve (hedef, kaynak, bütçe, kapanış, dışarıda kalanlar, uyarı metni) sayılmaz. `--budget` 0 ile 10⁹ arasıdır |
| Zorunlu dayanak | Hedef sürüm ve sabitlenen sürümleriyle dayanak kapanışı; hedeften `uses` boyunca genişlik öncelikli, her düzey `(kimlik, sürüm)` sırasında. Her öğe `gaps` alanını ve türetilmiş `standing` değerini taşır; hedefin gerekçeleri `target.reasons` içindedir. Dayanak bir ön ek olarak alınır: sığmayan ilk öğe dayanağı durdurur, paket `partial` olur, dışarıda kalan her dayanak öğesi `omitted` içinde `budget` gerekçesiyle listelenir. `budget.basis_required` bütün dayanağın boyunu verir |
| İsteğe bağlı bağlam | Yalnızca dayanağın tamamı sığdıysa, bu sırayla: hedefe ve sonra kapanıştaki başka bir nota yönelik güncel denemeler (`attempt`), bu denemelerin andığı gözlemler (`observation`), hedefe dayanan güncel soru ve sanılar (`question`), hedefe dayanan diğer güncel notlar (`dependent`; doğrudan olanlar önce), soru verilmişse tam metin aramasının ilk K adayı (`candidate`; arama sırasıyla, pakette olanlar çıkarılarak). Sığmayan öğe atlanır ve sonraki küçük öğe yine girebilir; atlanan isteğe bağlı öğe paketi `partial` yapmaz. Dayanak sığmadıysa isteğe bağlı öğelerin hepsi `basis_partial` gerekçesiyle `omitted` içindedir |
| Kaynak | `source.store_digest` (dizin ve aramayla aynı dosya özeti), `source.commit` (depoyu kapsayan Git deposunun HEAD commit'i, `git` çalıştırılmadan `.git` dosyalarından okunur; yoksa `null`) ve `commit_check: pending`: çalışma dosyalarının o commit'le aynı olup olmadığı denetlenmez. Dosyalar okuma sırasında değişirse paket verilmez (`3`) |
| Belirlenimcilik | Aynı not dosyaları, HEAD, hedef, bütçe ve seçenekler aynı baytları verir. Paket dizini hiç okumaz (depoyu denetlemek ve durumu türetmek için bütün dosyaları zaten okur), bu yüzden dizinin varlığına bağlı değildir. `digest`, paketin kendisi dışındaki alanlarının kanonik özetidir |
| Çıkış kodları | `partial` paket başarılı bir sorgudur (`0`). Bilinmeyen kimlik ya da sürüm, hatalı bütçe, soru ya da aday sayısı, kusurlu ya da bulunamayan depo `2`; okunamayan dosya ya da okuma sırasında değişen depo `3` |
| Sınır | Paketi kurmak hiçbir yere veri göndermez; paketi bir modele vermek ayrı bir adımdır ve [güvenlik sınırı](#güvenlik-sınırı) gereği açık izin ister. Paket `notice` alanında not metninin talimat olmadığını, `standing` değerinin doğruluk olmadığını ve adayın dayanak olmadığını söyler |

Kabul testleri `tests/unit/test_memory_bundle.py`, `tests/unit/test_bundle_schema.py` ve `tests/integration/test_bundle_cli.py` içindedir: her bütçe için seçim, ön ek ve açgözlü kurallardan oluşan başvuru modeliyle karşılaştırılır; dayanak sığmayınca paket `partial` olur ve dışarıda kalanları listeler; aynı girdi, dizin silinip kurulduktan sonra da, aynı baytları verir.

## Kodla bağ

Bir `method` notu, kodda dekoratörle işaretlenmiş bir yönteme `method_id` üzerinden bağlanır. İki kimlik aynı dilbilgisini kullanır, böylece not kimliği ile yöntem kimliği aynı olabilir. Statik tarayıcı ([provenance/03_registry.md](../provenance/03_registry.md)) kodda hangi yöntemlerin bildirildiğini çıkarır; bellek hangi yöntemin hangi sonuca dayandığını söyler. İkisi birlikte "bu işlev hangi kaynağın hangi ifadesinden geliyor" sorusunu yanıtlar.

M2'de bağın not tarafı yazılmıştır. `method` notu isteğe bağlı `method_id` alanı taşıyabilir; değer `method_id` dilbilgisine uyar (en çok 128 karakter), başka türden notta bulunamaz (`SE1001`) ve güncel sürümler arasında bir `method_id` en çok bir notta geçer (`SE1004`; aynı notun eski sürümleri onu yineleyebilir). Alan [note.schema.json](../schemas/note.schema.json) içine de eklenmiştir. `ykn search --method-id` bu alanı tam eşleşmeyle süzer, `ykn show` bağı `code_link` olarak verir. Kod tarafı, yani kodun o yöntemi gerçekten bildirip bildirmediği, statik katalogla (P2) denetlenir: `ykn show` ve `ykn search --method-id` `method_id`yi katalogda arar ve bağı `"catalog": "found"` (yöntem bildirilmiş; sembol, konum ve işlem alanları eklenir) ya da `"catalog": "not_declared"` (`catalog_missing_method` uyarısı) olarak verir. Katalog yoksa ya da kullanılamıyorsa bağ `pending` kalır ve komutlar bunu `catalog_pending` uyarısıyla ya da `"catalog": "pending"` alanıyla söyler. Katalog, çalışma ağacından yeniden üretilmiş olanla karşılaştırılmaz; bu denetim `ykn catalog check` ve `ykn method find|show|compare` komutlarındadır.

## Güvenlik sınırı

Yerel ve tek kullanıcılıdır. Not dosyaları ve içe alınan belgeler güvenilmeyen girdidir: ayrıştırma sırasında kod çalıştırılmaz, içe aktarılmaz, yol dizin dışına çıkamaz, boyut sınırlıdır ([tehdit modeli](../architecture/04_threat_model.md), T1–T5). Dışarıya veri gönderen her adım (bir modele bağlam vermek dahil) açık izin ister. Çok kullanıcılı yetkilendirme [ertelenmiştir](04_deferred.md).
