# Depo ve erişim

Bu belge, [kayıt alışkanlığı](02_capture.md) M0 ölçümünü geçtikten sonra kurulacak en küçük altyapıyı tanımlar. M1 ile not çekirdeği, not dosyası ayrıştırıcısı ve dört kesin yol komutu (`check`, `show`, `why`, `impact`) `ykn.memory` paketinde ve `ykn` komut satırında çalışır; dizin, `search` ve bağlam paketi henüz tasarımdır.

## Tek doğruluk kaynağı

Yetkili kayıt Git'teki not dosyalarıdır. Arama dizini, dayanak çizgesi ve bağlam paketleri bu dosyalardan yeniden üretilen türevlerdir; silinip baştan kurulabilirler ([ADR-0008](../decisions/ADR-0008-notes-as-files.md)). Bu ayrım Lean'deki kaynak dosya ve derleme çıktısı ayrımıyla aynıdır.

| Katman | İçerik | Yetkili mi |
|---|---|---|
| Not dosyaları | Bildirimler; Git geçmişi sürümleri taşır | Evet |
| Dosya deposu | Büyük dosyalar (veri, çıktı, PDF), SHA-256 özetiyle adlandırılır | Evet |
| Dizin | Notların başlıkları, tam metin araması, ters dayanak tablosu | Hayır; yeniden kurulur |
| Bağlam paketi | Bir soru için derlenmiş not alt kümesi | Hayır; geçicidir |

Dizin için SQLite ve onun FTS5 eklentisi öngörülür. Bu makinedeki Python 3.12.1 ile gelen SQLite 3.43.1'de FTS5 kullanılabilir durumdadır; başka kurulumlarda denetlenmesi gerekir. Dizin not dosyalarının gerisinde kalmışsa sorgu bunu `index_stale` uyarısıyla bildirir ya da dosyalardan yeniden okur; sessizce eski yanıt vermez.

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

## İki ayrı yol

Sorgular iki yoldan birine girer ve yollar birbirinin yerine geçmez.

| | Kesin yol | Yaklaşık yol |
|---|---|---|
| Sorular | Neye dayanıyor, ne etkilenir, daha önce denendi mi, hangi sürüm | Buna benzer ne var, hangi yöntem aday olabilir |
| Araç | Kimlik, sürüm, `uses` çizgesi | Tam metin araması; ileride benzerlik araması |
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

İlk dört komut M1'de `ykn check`, `ykn show`, `ykn why` ve `ykn impact` adlarıyla yazılmıştır; `search` M2'dedir. Paket adı kararı açıktır ([ADR-0007](../decisions/ADR-0007-product-scope.md)); kodda `ykn` kullanılır.

## Bağlam paketi

Bir modele bütün belleği vermek yerine soruya yetecek kadar not verilir. Paket şu alanları taşır: soru, notların alındığı Git commit'i, seçilen notlar (kimlik, sürüm, `standing`), zorunlu dayanak kapanışı, ilgili denemeler, açık sorular, kapsam (`complete` ya da `partial`) ve belirteç tahmini.

Sıra sabittir. Önce sorulan notun dayanak kapanışı ve boşlukları girer; bunlar bütçeye sığmıyorsa paket `partial` olur ve model bunu görür. Kalan bütçe yaklaşık yoldan gelen adaylara verilir. Bir notun özeti kaynağının yerine geçmez; her öğe kimliğini ve sürümünü taşır, model aslını isteyebilir. Notlardaki metin veridir, talimat değildir ([SSS-AGT-005](../AGENTS.md)).

## Kodla bağ

Bir `method` notu, kodda dekoratörle işaretlenmiş bir yönteme `method_id` üzerinden bağlanır. İki kimlik aynı dilbilgisini kullanır, böylece not kimliği ile yöntem kimliği aynı olabilir. Statik tarayıcı ([provenance/03_registry.md](../provenance/03_registry.md)) kodda hangi yöntemlerin bildirildiğini çıkarır; bellek hangi yöntemin hangi sonuca dayandığını söyler. İkisi birlikte "bu işlev hangi kaynağın hangi ifadesinden geliyor" sorusunu yanıtlar. Bu bağın şeması henüz yazılmamıştır; `method` notunda `method_id` alanı M2'de eklenecektir.

## Güvenlik sınırı

Yerel ve tek kullanıcılıdır. Not dosyaları ve içe alınan belgeler güvenilmeyen girdidir: ayrıştırma sırasında kod çalıştırılmaz, içe aktarılmaz, yol dizin dışına çıkamaz, boyut sınırlıdır ([tehdit modeli](../architecture/04_threat_model.md), T1–T5). Dışarıya veri gönderen her adım (bir modele bağlam vermek dahil) açık izin ister. Çok kullanıcılı yetkilendirme [ertelenmiştir](04_deferred.md).
