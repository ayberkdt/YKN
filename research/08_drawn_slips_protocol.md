# Kurayla konan hatalarla karşılaştırma: YKN ile ve YKN'siz

Durum: `pending`. Kural 28 Aralık 2026'da, koşudan önce yazıldı. Bu belgede sonuç yoktur. Kuralda sonradan bir şey değişirse ne değiştiği ve neden değiştiği sona eklenir.

[Gerçek hatalarla karşılaştırma](07_real_errors_protocol.md) izin beklerken onun yerine koşulur. Soru aynıdır: bir ajan başkasının bilimsel kodunu gözden geçirirken, YKN elindeyken yanlış işlevleri daha çok mu düzeltiyor? Fark hataların kaynağında: geçmişten gelmiyorlar, kurayla konuyorlar. Bu yüzden sonucu gerçek hatalara doğrudan taşınamaz.

## Paketler ve işlevler

Paketler aynı çerçeveden gelir: elli konunun her birinde GitHub'da en çok yıldız alan depolar, YKN yapılırken kullanılanlar dışında. Aralarından en az bin yıldızı ve kendi başına durabilen en az altmış işlevi olanlar alınır. Kendi başına durabilen işlev şudur ([`single.py`](../benchmarks/real_errors/single.py)):

- yalnız NumPy, SciPy ve standart kitaplığın hesap modüllerini, bir de paketin kendi işlevlerini ve sabitlerini kullanır;
- içinde en az üç işlem ve en az kırk karakterlik bir açıklama vardır.

Paketlerden hiçbir şey kurulmaz ve içe aktarılmaz. Her işlev, kullandığı yardımcılar ve sabitlerle birlikte küçük bir dosyaya alınır; yalnız bu dosyalar çalıştırılır.

Her paketten kurayla sekiz işlev çekilir ([`pool.py`](../benchmarks/real_errors/pool.py), tohum 20261230). Bir işlev rastgele sayılarla çağrıldığında en az on girdide sonlu sayı vermeli ve ikinci koşuda aynı sayıyı vermelidir; vermezse sıradaki çekilir. İlk dördüne birer hata konur, öteki dördü olduğu gibi kalır.

## Hata

Hatayı kimse seçmez ([`slips.py`](../benchmarks/real_errors/slips.py)). Önce işlevde yeri olan türlerden biri, sonra yeri, sonra oraya ne yazılacağı çekilir:

| Tür | Örnek |
|---|---|
| işlem | `+` yerine `-`, `*` yerine `/` |
| sıra | `a - b` yerine `b - a` |
| ad | `rho*v` yerine `rho*d` |
| işaret | baştaki eksi düşer |
| sayı | `0.0423` yerine `0.0432`, `2` yerine `3`, on katı ya da onda biri |
| karşılaştırma | `<` yerine `>` |
| işlev | `sin` yerine `cos`, `log` yerine `log10`, `sum` yerine `mean` |

Yalnız kodun o karakterleri değişir. Açıklama doğru kalır. Hata, girdilerin en az beşinde başka bir sayı verdirmelidir; verdirmezse sıradaki denenir.

## İş ve kollar

Bütün işlevler karıştırılır ve yirmi dörtlü kümelere bölünür. Ajan bir küme alır; kaçının yanlış olduğu söylenmez. Yanlış bulduğunu yerinde düzeltir ve her işlev için bir hüküm yazar. Metin [`task.py`](../benchmarks/real_errors/task.py) içindedir. İki kolun metni aynıdır; YKN kolunda bir madde fazladır, o da her işlevin karar vermeden önce YKN'ye sorulmasını ister. Python paketleri aynıdır. Ağ, başka kaynak ve başka ajan iki kolda da yasaktır.

Her küme her kolda üç kez, her seferinde temiz bir oturumda incelenir. Birinci ve ikinci tekrarı küçük model (Claude Haiku), üçüncüyü büyük model (Claude Opus 5.6) yapar.

## Puan ve çözümleme

[Gerçek hatalarla karşılaştırmadaki](07_real_errors_protocol.md#puan) gibi:

- Puanı betik verir. Hata, işlev saklanan bütün girdilerde doğru sürümün sayılarını veriyorsa düzeltilmiştir. Doğru işlev, sayıları değişmemişse korunmuştur.
- Birincil sonuç, düzeltilen hataların payındaki farktır. Her hatanın üç tekrarı ortalanır, %95 aralığı hataları yeniden örnekleyen bootstrap verir. Aralık 0'ı içermiyorsa fark gösterilmiş sayılır; içeriyorsa "fark gösterilemedi" denir.
- İkincil sonuçlar bozulan doğru işlevler, hükümler, model başına sayılar, belirteç, süre ve araç çağrısıdır.
- YKN ajansız da denenir: `ykn docs` her hatayı hatalı ve doğru hâliyle, her doğru işlevi bir kez görür.
- Yeniden koşu ve denetim kuralları da aynıdır.

Karar eşiği yoktur. Sonucun YKN için ne anlama geldiğine sahip karar verir (SSS-AGT-006).

## Neyi göstermez

- Hatalar yapaydır. Gerçek hataların payı, türü ve zorluğu başkadır.
- Açıklama hep doğrudur. Bu, açıklamadaki formülü kodla karşılaştıran `ykn docs`'un işine yarar.
- Paketler tanınmış paketlerdir; modeller onları eğitimden biliyor olabilir ve farklı yazılmış bir satır gözlerine çarpabilir. İki kol için de böyledir.
- YKN'nin kanıt kaydı, `impact`, kuram zinciri ve aralık ispatı sınanmıyor.
- Tasarlayan, koşturan ve YKN'yi yazan aynı ajandır; koşanlar aynı model ailesindendir.

## Değişiklikler

**28 Aralık 2026.** Koşulmadı. İlk adımı, yani on iki paketten çekilen işlevleri çalıştırmayı, çalışma ortamının otomatik izin denetimi durdurdu; izin sahibindir. Hiçbir işlev çalıştırılmadı, kura çekilmedi.
