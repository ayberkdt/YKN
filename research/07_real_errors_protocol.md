# Gerçek hatalarla karşılaştırma: YKN ile ve YKN'siz

Durum: `pending`. Kural 28 Aralık 2026'da, karşılaştırmadan önce yazıldı. Bu belgede sonuç yoktur; yalnız denemenin denemesi olan iki [pilot](#pilot) anlatılır. Kuralda sonradan bir şey değişirse bu belgenin sonuna ne değiştiği ve neden değiştiği yazılır.

Ajan bölümü bir izin bekliyor; ne olduğu [aşağıda](#değişiklikler). Yerine düşünülen, [kurayla konan hatalarla](08_drawn_slips_protocol.md) daha küçük deneme de aynı izne takıldı. YKN'nin tek başına ölçüldüğü bölüm koşuldu: [sonuçlar](09_comparison_results.md).

## Soru

Bir ajan başkasının bilimsel kodunu gözden geçiriyor. YKN elindeyken, formülü yanlış olan işlevleri daha çok mu düzeltiyor? Doğru işlevleri bozuyor mu? Ne kadar fazla iş yapıyor?

## Kim neyi belirliyor

YKN'yi yazan ajan bu denemeyi de tasarladı. Kendi sınavının sorusunu ve yanıtını hazırlayamaz ([SSS-AGT-004](../AGENTS.md)). Bu yüzden:

| Ne | Kim belirliyor |
|---|---|
| Hangi paketler | GitHub'ın yıldız sıralaması, önceden yazılmış konu listesiyle |
| Hangi hatalar | Paketlerin kendi geçmişi: bir geliştirici hatayı bulmuş ve düzeltmiş |
| Doğru yanıt | Paketin bugünkü sürümünün verdiği sayılar |
| Bir düzeltmenin hata düzeltmesi olup olmadığı | YKN'yi bilmeyen ayrı bir ajan |
| Hangi işlevlerin seçildiği | Tohumu önceden yazılmış kura |
| Puan | Sayıları karşılaştıran betik; ajanın sözüne bakmaz |

YKN `4071efb` sürümünde donduruldu. Sonuçlar yazılana kadar kodu değişmez.

## Paketler

[`frame.py`](../benchmarks/real_errors/frame.py) elli bilim ve mühendislik konusunun her birinde en çok yıldız alan on beş Python deposunu listeler. 300 MB'tan büyük ve 50'den az yıldızlı depolar girmez. YKN yapılırken kullanılmış paketler de girmez: fluids, ht, chemicals, thermo, poliastro, hapsira, skyfield, filterpy, NumPy, SciPy, SymPy, mpmath, uncertainties, Uncertis.

## Hatalar

Bir hatanın adayı şu işleve denir ([`edits.py`](../benchmarks/real_errors/edits.py)):

- düzeltme iletisinde hata anlatan bir sözcük var (fix, bug, wrong, incorrect, correct, error, typo, mistake);
- pakete ait en çok üç dosya ve otuz satır değişmiş;
- işlevin parametreleri ve deyimleri aynı kalmış, yalnız ifadeleri değişmiş; içlerinden en az birinde işlem, karşılaştırma ya da sayı var.

Aday, paketin bugünkü sürümüne geri konur ([`port.py`](../benchmarks/real_errors/port.py)). Hazimeh ve arkadaşları Magma'da buna *forward-porting* diyor ([arXiv 2009.01120](https://arxiv.org/abs/2009.01120)). Düzeltmenin işlev içinde değiştirdiği her şey geri alınır, açıklama ve yorumlar da. Formül açıklamada da yanlışsa ikisi birlikte yanlış olur, geçmişte olduğu gibi. Başka bir şey değişecekse aday düşer.

Sonra iki sürüm aynı rastgele girdilerle çalıştırılır ([`runnable.py`](../benchmarks/real_errors/runnable.py)). Girdiler sayılar, sayı listeleri ve işlevin kendi karşılaştırdığı sözcüklerdir. İşlev en az on girdide aynı sonlu sayıları iki kez vermeli, yanlış sürüm en az beşinde başka sayı vermelidir. Kodun yalnızca yazılışını değiştiren düzeltmeler burada düşer. Puanlama için otuz girdi saklanır.

Kalanları bir ajan okur. YKN'nin adı ona verilen metinde geçmez ([`packet.py`](../benchmarks/real_errors/packet.py)). Her düzeltmeye bir harf verir: `A` yanlış bir hesabı düzeltiyor, `B` başka bir şey, `C` anlaşılmıyor. Yalnız `A` kullanılır ve harfler sonradan değiştirilmez.

## Kura

[`draw.py`](../benchmarks/real_errors/draw.py), tohum 20261228:

- en çok 40 hata; bir paketten en çok üç, bir işlevden bir;
- her hataya karşılık, aynı paketin geçmişinde hiçbir düzeltmenin dokunmadığı ve sayılarla çalışan bir işlev;
- hepsi karıştırılır ve on altılı kümelere bölünür.

Kura, YKN'nin bir işlev hakkında ne dediğine bakmaz. Kura dosyasının SHA-256 özeti koşudan önce bu belgeye yazılır, içeriği sonuçlarla birlikte yayımlanır.

## İş ve kollar

Ajan bir küme alır: on altı işlevin adı ve içinde o kümenin hataları bulunan paketler. Testler, örnekler ve değişiklik günlükleri çıkarılmıştır. Kaç işlevin yanlış olduğu söylenmez. Ajan yanlış bulduğu işlevi yerinde düzeltir ve her işlev için bir hüküm yazar. Metin [`task.py`](../benchmarks/real_errors/task.py) içindedir.

| | Düz kol | YKN kolu |
|---|---|---|
| Metin | aynı | aynı, artı YKN'yi anlatan bir madde |
| Python, NumPy, SciPy, SymPy, mpmath, pytest, Hypothesis | var | var |
| YKN ve [ajan rehberi](../agents/skills/ykn/SKILL.md) | yok | var; karar vermeden önce her işlev YKN'ye sorulur |
| Ağ, başka kaynak, başka ajan | yasak | yasak |

Her küme her kolda üç kez incelenir, her seferinde temiz bir oturumda. Birinci ve ikinci tekrarı küçük model (Claude Haiku), üçüncüyü büyük model (Claude Opus 5.6) yapar. Dizinlerin adı ve sırası kuradandır.

## Puan

[`score.py`](../benchmarks/real_errors/score.py) ajanın bıraktığı işlevi saklanan girdilerle çalıştırır:

- **hata düzeltildi**: işlev bütün girdilerde paketin bugünkü sürümünün sayılarını verir (göreli 1e-6);
- **doğru işlev korundu**: sayılar hiç değişmemiştir.

Hata veren girdi sayılmaz, yeter ki iki tür girdinin de yarısı kalsın. Ajan hatayı bulup başka bir şeyi de değiştirmişse düzeltme sayılmaz; metin yalnız hatanın gerektirdiğinin değişmesini ister.

## Çözümleme

Birincil sonuç, düzeltilen hataların payındaki farktır (YKN eksi düz). Önce her hatanın üç tekrarı ortalanır. %95 aralığı hataları yeniden örnekleyen bootstrap verir ([`blind_analysis.py`](../benchmarks/blind_analysis.py), 14 Aralık'ta bu iş için yazılmış ve sınanmış betik). Aralık 0'ı içermiyorsa fark gösterilmiş sayılır. İçeriyorsa sonuç "fark gösterilemedi" diye yazılır, "fark yok" diye değil.

İkincil sonuçlar, düzeltme yapılmadan verilir:

- bozulan doğru işlevlerin payı;
- hükümler: yanlış denen hatalar, yanlış denen doğru işlevler;
- model başına aynı sayılar;
- belirteç, süre ve araç çağrısı.

Bir de YKN tek başına denenir, ajansız ([`alone.py`](../benchmarks/real_errors/alone.py)): `ykn docs` her hatayı hatalı ve düzeltilmiş hâliyle, her doğru işlevi bir kez görür.

Bu denemenin sonucu YKN'nin değerine karar vermez; o karar sahibindir (SSS-AGT-006).

## Yeniden koşu ve denetim

- Altyapı hatasıyla biten ya da `verdicts.json` bırakmayan koşu en çok iki kez yinelenir. Yine olmazsa o küme o tekrarda iki koldan da çıkar ve adıyla yazılır.
- Koşu sırasında açılan dosyalar ve çalıştırılan programlar çekirdekten kaydedilir. Kendi dizini dışında bu deponun, paketlerin ya da başka bir koşunun dosyasını açan, paket indiren ya da ağa çıkan koşu geçersizdir; bir kez yinelenir ve yazılır.
- Puanlar görüldükten sonra hiçbir işlev, küme ya da ölçüt çıkarılmaz.

## Neyi göstermez

- YKN'nin asıl işi olan kanıt kaydı, kanıtın eskimesi, `impact`, kuram zinciri ve aralık ispatı sınanmıyor. Yalnızca kod okuyan komutları (`docs`, `read`) sınanıyor.
- Hatalar birinin bulup düzelttiği hatalardır. Kimsenin bulmadıkları burada yok.
- Yalnızca modül düzeyinde, sayılarla çağrılabilen işlevler var; sınıf yöntemleri ve birim taşıyan nicelikler yok.
- Modeller bu paketleri eğitimden tanıyor olabilir. İki kolu da aynı biçimde etkiler, ama ikisini de tavana yaklaştırır.
- Paketin bugünkü sürümü de yanlış olabilir. Doğru sayılan bir işlevde gerçek bir hata bulan ajan burada haksız yere puan kaybeder; böyle hükümler sonuçlarda tek tek yazılır.
- Yapan, tasarlayan ve koşturan aynı ajandır; koşanlar da aynı model ailesindendir. Bağımsız tekrar için her şey betiklerde ve bu depoda durur.

## Pilot

Pilotta çerçeveye girmeyen paketlerden (fluids, filterpy, poliastro) sekiz işlev kullanıldı; üçü hatalıydı. İki model iki kolda birer kez çalıştı. Dört koşu da üç hatayı buldu ve doğru işlevlere dokunmadı. Pilotun sonuçları çözümlemeye girmez. Üç şeyi değiştirdi:

- hatalı dosyanın değişme zamanı komşularından yeniydi ve bir ajan bunu fark etti; artık bütün dosyaların zamanı aynı;
- küçük model YKN'yi kendiliğinden hiç açmadı; metin artık her işlevin YKN'ye sorulmasını istiyor;
- sekiz işlevlik küme iki kola da kolay geldi; kümeler on altı işleve çıktı.

## Değişiklikler

**28 Aralık 2026, hiçbir işlev çalıştırılmadan ve hiçbir sonuç görülmeden.**

Çerçeveden 471 paket çıktı. Geçmişlerinde 7.859 aday düzeltme bulundu, 2.758'i bugünkü sürüme geri konabildi. Sıradaki adım bu işlevleri çalıştırmaktı. Çalışma ortamının otomatik izin denetimi bu adımı iki kez durdurdu. İlkinde paketlerin bağımlılıkları kurulacak ve kendi kodları çalıştırılacaktı; ikincisinde paketlerden hiçbir şey kurulmayacak, yalnızca tek tek işlevler çalıştırılacaktı. Bu izin sahibindir.

İzin verilirse kural şöyle değişmiş olacak:

- Paketlerden hiçbir şey kurulmaz ve içe aktarılmaz. İşlev, kullandığı yardımcı işlevler ve sabitlerle birlikte kendi dosyasına alınır ([`single.py`](../benchmarks/real_errors/single.py)). Yalnız NumPy, SciPy ve standart kitaplığın hesap modüllerini kullanabilir. Sınıf, dosya ya da başka paket isteyen işlev düşer. Geriye 535 aday kalıyor.
- Ajanlar paketi değil bu dosyaları görür. Kümeler yirmi dört işlevliktir, hata sayısı en çok 48'dir.
- Denetim kaydı ağ yalıtımının yerini tutar; işlevler ağa çıkabilecek bir şey içermez.

**28 Aralık 2026, ikinci ekleme; yine hiçbir sonuç görülmeden.** YKN'nin tek başına ne gördüğünü ölçmek için kod çalıştırmak gerekmez, çünkü YKN kaynağı okur. Bu bölüm izni beklemez ve kuradaki işlevlerle sınırlı kalmaz: geri konabilen 2.758 adayın hepsi, bir hatalı bir düzeltilmiş hâliyle, paketin bütünü içinde YKN'ye sorulur ([`history.py`](../benchmarks/real_errors/history.py)).

- **YKN ile:** `ykn docs` hatalı hâlde `differs` diyor ve düzeltilmiş hâlde demiyorsa hatayı yakalamış sayılır. Düzeltilmiş hâlde `differs` derse bu ya yanlış alarmdır ya da açıklama bugün de yanlıştır.
- **YKN'siz:** Bu hataların hepsi bir zamanlar projenin ana dalına girdi; projelerin kendi süreci onları o sırada görmedi. Yanlarına herkesin elindeki bir denetleyici konur: `ruff`, hata arayan kural aileleriyle (F, E9, PLE, PLW, B), aynı satırlarda hatalı hâlde fazladan bir şey söylüyor mu.
- **Kaçı gerçekten hata:** Kurayla çekilen 200 aday ile YKN'nin yakaladıkları karıştırılıp YKN'yi bilmeyen bir ajana verilir. O, [yukarıdaki](#hatalar) harfleri verir. Hangilerini YKN'nin yakaladığı ona söylenmez.

Rapor edilecekler: yakalanan ve `A` alan hataların sayısı, bunun `A` payından kestirilen gerçek hata sayısına oranı, aynı oran `ruff` için, düzeltilmiş hâldeki `differs` sayısı ve açıklamasında formül olan işlevlerin payı.

**28 Aralık 2026, üçüncü ekleme; ikinci eklemenin sonucu biliniyor, bunun sonucu bilinmiyor.** İkinci eklemede ölçülen hatalar insanların bulduğu hatalardır. `ykn docs`'un asıl vaadi başka: kimsenin fark etmediği, bugün de duran ayrılıkları göstermek. Bunu ve haksız yere "farklı" deyip demediğini ölçmek için, YKN'nin hiç görmediği 268 paketin bugünkü hâli bütünüyle `ykn docs`'a sorulur ([`today.py`](../benchmarks/real_errors/today.py)). Yine hiçbir paketin kodu çalıştırılmaz.

- `differs` yanıtlarından en çok altmışı, `same` yanıtlarından da altmışı kurayla çekilir (tohum 20261231) ve karıştırılır.
- Her biri bağımsız bir okura verilir: işlev, açıklaması ve açıklamadaki eşitlik. Okura tek soru sorulur: kod bu eşitliği hesaplıyor mu? `Y` evet, `N` hayır, `U` bundan anlaşılmaz ya da eşitlik bu işlev hakkında değil. Arkada bir program olduğu ve onun ne dediği söylenmez.
- `differs` için okurun `N`, `same` için `Y` demesi beklenir. Okurun `differs` için `Y` ya da `U` demesi haksız alarm, `same` için `N` demesi gözden kaçmış bir ayrılık sayılır.
- Okur ile YKN'nin ayrıldığı her madde sonra tek tek hesaplanır ve kimin haklı çıktığı yazılır; ham sayılar değişmez.
