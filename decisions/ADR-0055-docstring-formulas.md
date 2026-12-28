# ADR-0055: Açıklamadaki formül ile kodu karşılaştırmak

Durum: Önerildi (2026-12-27; uygulandı) · Tarih: 2026-12-27 · Karar sahibi: depo sahibi

## Bağlam

Bilimsel bir kitaplığın belirtimi çoğu zaman kendi içindedir: işlevin açıklamasında makaledeki formül, altında onu hesaplaması beklenen kod durur. İkisinden biri değişince ötekine bakan yoktur. `ykn read İŞLEV --is FORMÜL` bu soruyu tek bir işlev için sorabiliyordu ([ADR-0050](ADR-0050-reading-code.md)), ama formülü birinin elle yazması gerekiyordu. Uncertis'te 1.809, denenen altı pakette 1.097 işlevin açıklamasında formül var. Kimse bunları elle sormaz.

## Kaynaklar ve okunma derecesi

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Baumgärtner ve Gurevych, "SciCoQA", arXiv:2601.12910, ACL 2026 | Özet; [literatür notunda](../research/04_literature_2026-12.md) | Makale ile kodun ayrıldığı 635 örnek; sorunun varlığı |
| scikit-verify 0.4.1, PyPI | Yalnızca tanıtım sayfası; kaynak kodu indirilmedi | En yakın araç; tek koşuyu izliyor, açıklamayı okumuyor (sayfasına göre) |

Açıklamadan belirtim çıkaran ve onu kodla sınayan araçların literatürü 28 Aralık'ta tarandı ([literatür notu](../research/04_literature_2026-12.md), on beşinci tur; çoğunun yalnızca arama özeti görüldü). Bulunanlar sözle yazılmış kuralları, parametre kısıtlarını ya da birimleri denetliyor. Açıklamadaki formülü kaynağı okuyarak kodla karşılaştıran bir çalışma çıkmadı; dört arama, olmadığını göstermez. Bu ADR yöntemin yeni olduğunu söylemez.

## Karar

1. **`ykn docs` bir işlevin açıklamasındaki formülü ve kodunu okur, ikisini rastgele girdilerde kırk basamakla hesaplar.** Projenin kodu çalıştırılmaz. Ad verilmezse bütün projeye bakar; bir işlev, sınıf, modül ya da dosya adı da alır. Çıkış kodu, ayrılan bir formül varsa 1; adı verilen tek işlev karşılaştırılamadıysa 3; öteki durumlarda 0'dır. Açıklama işlevi bir örnekle çağırıyorsa (`>>> f(2, 0.5)`) önce o girdiler denenir.

2. **Yedi yanıt vardır.**

   | Yanıt | Anlamı |
   |---|---|
   | `same` | Bütün noktalarda aynı sayı |
   | `near` | Bir sabitin eksik basamakları kadar fark (en çok %1) |
   | `units` | Kod birimi değiştiriyor, formül ondan sonra tutuyor; hangi birim olduğu yazar |
   | `partly` | İşlevin bazı yollarında, bazı girdilerde, bazı çağrılarda ya da içindeki bir büyüklük için tutuyor |
   | `differs` | Kod başka bir şey hesaplıyor; girdisi ve iki değeriyle |
   | `open` | Karşılaştırılamadı; nedeniyle |
   | `unread` | Kod okunamadı; nedeniyle |

### Formülü okumak

3. **Formül, insanların yazdığı gibi okunur** (`ykn.reading.books`, `ykn.reading.prose`). `.. math::` blokları, `:math:`, `$…$`, ters tırnak içi, `::` ardındaki bloklar ve düz metin içindeki eşitlikler alınır. Çarpma işareti yazılmaz, `Re` tek addır, `mgh` üç addır, `ΔP` tek büyüklüktür. Bir yazı birden çok biçimde okunabiliyorsa (`a/2b`, `log`, `e^{-x}`) hepsi denenir ve hangisinin tuttuğu yazılır. Açıklamanın kendi tanımladığı işlev (`F(X) = 0.15 X^2 + …`) kullanıldığı yere konur. Tek blokta ayraçsız duran iki eşitlik iki eşitlik olarak okunur. Hatanın ne zaman verildiğini söyleyen `Raises` bölümüne bakılmaz.

    Cümle içindeki formül, sözcüklerin başladığı yerde biter:

    - Kodun bilmediği tek harf, Yunan harfi ya da `C_d` gibi kısa bir ad sözcük değildir. `rho = P/(R T)`, `pressure` ve `temperature` alan bir işlevde de sonuna kadar okunur.
    - Sayının ardındaki birim (`287.05 J/(kg K)`), ayraç içindeki not ("(ideal gas)", "[N]") ve tireden sonrası ("- no friction") formüle girmez.
    - `GM(2/r − 1/a)` ve `u.v` çarpımdır, `f(x)` değildir. `λt`, `ρgh` ve `nRT` harf harf okunur; `v²` ile `N₀`, `v^2` ile `N_0`'dır.
    - `E` ve `P`, ardından ayraç gelirse beklenen değer ve olasılıktır ve okunmaz; gelmezse enerji ve basınçtır.
    - Ardından gelen sözcükler koşul bildirmiyorsa ("where a is the acceleration", "in newtons") formül her girdi için söylenmiş sayılır. "for", "if", "valid", "laminar" gibi bir sözcük varsa koşulun anlaşılması gerekir.

    Kuram dilinin ([ADR-0045](ADR-0045-theories.md)) katı okuyucusu değişmedi; ispat ona dayanır.

4. **Okunamayan LaTeX formülü saklanmaz.** Türev, integral ya da yazım hatası yüzünden okunamıyorsa satırı ve nedeniyle listede durur.

5. **Aynı adın birkaç formülü olabilir.** "Tek geçiş için P = …, iki geçiş için P = …" diyen bir açıklamada her P'nin altında kendi A'sı ve B'si durur. Bir harf, kullanıldığı formülün bölümündeki tanımıyla okunur; bölüm bir sonuç formülünden ötekine kadardır. Biri tutuyorsa ötekiler suçlanmaz, çünkü hangisinin ne zaman geçerli olduğu sözle yazılmıştır. `Re < 1`, `\begin{cases}`, "otherwise" ve Python koduyla yazılmış `if` ise anlaşılır; o formül kendi girdileriyle denenir. Kendi durumunda hiçbir yolda tutmuyorsa yanıt `differs` olur. `Pe = V L/α = Re Pr` gibi bir zincirde bütün yanlar söylenmiştir; biri tutarken öteki tutmuyorsa yanıt yine `differs` olur.

### Bir harfin ne olduğu

6. **Kodda olmayan bir ad kendiliğinden bir şey sayılmaz.** Sırayla şunlara bakılır:
    - açıklamanın girdiler için söylediği ("Barrier level ``b``", "Fluid density rho [kg/m^3]", "a in km") ve kodun kendi verdiği ad (`mu = float(prior_mean)`);
    - projenin öteki işlevleri: aynı harf başka en az iki işlevde aynı girdiyi anlatıyorsa burada da o denenir ("epsilon is voidage, as in 4 other functions");
    - kimsenin sözünü etmediği büyüklükler ve döndürülen sayı. Böyle bir eşleşme ancak iki yan bütün noktalarda aynıysa, formülde eşleşen adlardan çok işlem varsa ve ad değişince eşitlik bozuluyorsa kabul edilir. O yolda sonucu değiştirmeyen işlem sayılmaz: `beta = 1` iken `(t/eta)^beta` yalnızca `t/eta`'dır. Yer değiştirebilen iki addan (`lambda t`) her biri kendine benzeyene bağlanır;
    - baş harf: `V` için `velocity`, `L` için `length`. Yunan harflerinden yedisinin alışılmış anlamı da böyle denenir (`rho` yoğunluk, `mu` viskozite gibi). Bu eşleşmeler ancak eşitlik tutuyorsa kabul edilir, bir formülü suçlamaya yetmez;
    - geriye tek ad ve tek girdi kaldıysa ikisi birbirinin yerine konur. `T_r` ile `Tc` gibi iki simge konmaz.

    İndirgenmiş büyüklükler de böyle anlaşılır: `T` ve `Tc` girdiyse `T_r` ikisinin oranıdır; `Pc` girdi, basınç sonuçsa `P_r` dönen sayının `Pc`'ye bölümüdür.

    İşlevin bir girdisinin adı olan, ama bu çağrıda verilmeyen harf başka bir şey sayılmaz. Hangi adın ne sayıldığı yanıtta hep yazar: "epsilon is voidage", "taking alpha for angle".

7. **Birimi, sayısından tanınır** (`ykn.reading.units`). `P = P/6894.76` psi'ye çevirmektir; çizelgedeki sayılar birimlerin tanımıdır. Açı dereceyle veriliyorsa `sin` içindeki `α` radyan, dışındaki `α/180` derece olabilir; ikisi ayrı ayrı denenir. `P` ile `P_c` gibi aynı türden iki girdiden kod yalnızca birini çeviriyorsa ikisi birden o birimde denenir; yalnızca oranları geçen yerde kod ötekini çevirmek zorunda değildir.

### "Aynı" demek

8. **Eşitliğin koda bağlı olması gerekir.** Tutan her eşitlik, kod başka sayılar döndürseydi yine tutar mıydı diye bir kez daha sorulur. Tutardıysa hiçbir şey söylemiyordur ve yanıt `open` olur. `T = T_0` iki adın yerine de aynı girdi konunca, `a = 3*m` ise `m = 0` iken her kod için doğrudur. Girdiye bakmadan sabit döndüren bir yol (`if T >= Tc: return 0`) tek başına bir formülü doğrulamaz.

9. **Yanıt, neye dayandığını söyler.** `Nu = 0.023 Re^0.8 Pr^0.4` tutuyor, ama `Re`'yi kod kendisi hesaplıyor ve açıklama ne olduğunu yazmıyorsa çıktıda "the docstring does not say what Re is in the code" satırı durur (`rests_on`). `Re`'deki bir hatayı bu açıklama göstermez.

    Sonuçtan geri giden bir eşitlik de böyledir. Basınç düşüşünü `f_p`'den hesaplayan bir işlevde `f_p = ΔP d/(ρ v² L)` her `f_p` için doğrudur, onun ne olduğunu söylemez. `f_p` için ayrıca yazılmış formül tutmuyorsa ya da karşılaştırılamıyorsa işlevin yanıtı `same` değil `partly` olur ve nedenini yazar.

10. **Görülmeyen terim adıyla söylenir.** İki yan bir toplamın küçük bir terimi yüzünden değil, ona rağmen aynı çıkmış olabilir. Bir terim bütün noktalarda milyonda birden küçük kaldıysa daha küçük ve daha büyük girdiler denenir; yine görülmüyorsa yanıtta "too small to be seen at these inputs" satırında durur. Varsayılanında bırakılan seçenekler ve kod okunurken kabul edilenler de yazar: "read for edition='10E'", "nothing is raised in the try at line 3". Bütün projenin özeti, tutan işlevlerin kaçında böyle bir sınır olduğunu sayar.

11. **İşlevin bütün yollarına ve bütün çağrılarına bakılır.** Formülün tutmadığı yol varsa yanıt `partly` olur. Girdisi bulunamayan yollar ve formülün değeri olmadığı yollar (sıfıra bölme) sayısıyla yazar. Başka girdiler için yazılmış bir formül ("for m ≤ 10") o yolu kapsamış sayılmaz. Döndürdüklerinin bir bölümü okunamıyorsa işlevin yanıtı en çok `partly` olur.

    `Q`, `A` ve `V`'den hangisi verilmezse onu hesaplayan bir işlev üç kez sorulur: "where Q is left out; and so it does where A or V is left out". Böyle bir işlevin en küçük girdi takımları aranır (`ykn.reading.enough`); fazlası verilirse girdiler birbiriyle çelişebilir ve hiçbir formül tutmaz. Her eşitlik, tuttuğu çağrıyla gösterilir. Verilmesi gerekmeyen bir girdiden (`mu_w=None`) formül söz ediyorsa ve sonuç ona bağlıysa işlev bir onunla, bir onsuz sorulur.

    Tutmayan formül varsayılandan başka bir seçenek için yazılmış olabilir (`basis="allocation"`). Bu yüzden suçlanmadan önce öteki seçeneklerle de denenir: kaynağın karşılaştırdığı ya da açıklamanın tırnak içinde saydığı metinler ve True ile False'un ötekisi, en çok altı tane. Hangi seçenekle tuttuğu yanıtta yazar.

12. **Liste alan işlev iki uzunlukla sorulur.** `sum(x)/3` üç sayının ortalamasıdır, dördün değil. Tek uzunlukla bakan bir karşılaştırma bunu "aynı" sayardı.

### "Farklı" demek

13. **Formülün döndürülen şey hakkında olduğu kesin olmalıdır.** Bir açıklama başka büyüklüklerden de söz eder. Bu yüzden `differs` ancak şunlar birlikteyse yazılır:
    - formül en olağan biçimiyle okunmuştur, içinde işlevin bir girdisi vardır ve hangi girdiler için söylendiği anlaşılmıştır;
    - kod bir şey hesaplıyordur; nesnede saklanan bir sayıyı geri vermekle yetinmiyordur;
    - başka bir formül, solundaki adı kullanıp hesaba devam etmiyordur;
    - formüldeki her harfin karşılığı bellidir: harfi açıklayan formül okunabilmiştir, liste olan bir `x` için `x_0` yazılmamıştır, işlevin kendi hesapladığı bir büyüklük için söylenen tutuyordur;
    - sonuç, başka adla yazılmış bir formülle bütün yollarda tutmuyordur. Alanı döndüren kodun açıklamasında `A = a b` ile `P = 2 (a + b)` yan yana duruyorsa ikincisi çevreyi anlatır;
    - `Returns` bölümü bir ad veriyorsa formülün solundaki ad odur; öyleyse formülün nerede durduğuna bakılmaz. Değilse formül girdilerin hepsinden söz eden tek formüldür ve iki yan aynı büyüklüktedir. `f_f` ile `fd` gibi iki akraba ad aynı şey sayılmaz;
    - formül kendi başına bir satırda ya da ilk cümlede iki noktadan sonra duruyordur. İlk paragrafın bir cümlesindeyse ayrıca iki yan aynı büyüklüktedir ya da formül girdilerin hepsinden söz eden tek formüldür. Sonraki cümlelerin kendi öznesi varsa ("The surface is S = 4 pi r^2") formül o özne hakkındadır. Daha aşağıdaki bir cümledeyse o cümle bir sonuçtan söz ediyordur ("returns", "computes"). "with ``r = y/x``" bir harfi açıklar, "the mean of ``y = a x``" ise `y`'den başka bir sayıdır.

    Biri eksikse yanıt `open` olur. Kural, gerçek bir hatayı kaçırmayı yanlış bir suçlamaya yeğler. Birden çok sayı döndüren işlevde her sayının formülü ayrı sorulur; birinin doğru olması ötekini kurtarmaz.

14. **İçerideki bir büyüklük de sorulur.** Açıklama `G = 1.1 - 0.7*Q` diyor ve işlevin kendisinde aynı adda tek bir büyüklük varsa ikisi karşılaştırılır. Çağrılan bir işlevin içindeki ad sayılmaz, çünkü orada harfler başka şeylerdir. İçerideki eşitlik tutmuyor ama sonucun formülü onunla birlikte tutuyorsa suçlanmaz: kod aynı adı başka bir ara sonuca vermiş, sonunda aynı sayıya varmıştır.

15. **Bazı girdilerde tutan formül özette de gösterilir.** `Q = C (T_in - T_out)` diyen bir açıklamanın kodu `abs` kullanıyorsa ikisi ısı bir yöne akarken aynıdır, öteki yöne akarken değildir. Artı sayılardan oluşan bir girdide böyle bir ayrılık varsa `ykn docs` onu "hold at some inputs and not at others" başlığı altında girdisiyle yazar. Eksi bir uzunlukta ne olduğu kimseyi ilgilendirmez. Formül yalnızca eksi girdiler yüzünden tutmuyorsa artı girdilerle bir daha denenir; tutuyorsa yanıtta "while every input is positive" yazar.

### Cebir, ajan ve düzenleyici

16. **Tek bir işlev sorulunca kesin cebire de sorulur** (`ykn.reading.question`). Tutan eşitlik kodun kendi adlarıyla yeniden yazılır ve `ykn read --is` sorusuna çevrilir. Türetim bulunursa yanıt "by exact algebra" olur. Cebir, rastgele noktaların kaçırdığı bir girdi bulursa o yazılır: `atan(y/x)`, `atan2(y, x)` yerine geçmez, çünkü `x` negatif olabilir. Fark yalnızca negatif uzunluk gibi girdilerdeyse koşul yazılır: "while every input is positive". Sorunun kendisi yanıtın son satırında durur.

17. **Aynı yanıt ajan ve düzenleyici için de vardır** ([ADR-0053](ADR-0053-connections.md)). `ykn mcp`'nin on birinci aracı `check_docstrings` bu komutu çalıştırır. `ykn lsp`, imlecin altındaki işlevin açıklaması kodla aynı şeyi söylüyor mu diye bakar.

## Ne kadar güvenilir

- "Aynı" bir ispat değildir. Göreli olarak 10⁻¹²'den küçük kalan, yalnızca denenmeyen girdilerde ortaya çıkan ya da görülmeyen bir terimde duran fark kaçar.
- Açıklamadaki formül bağımsız bir tanık değildir: çoğu zaman kodu yazan kişi yazmıştır. İkisinin aynı olması formülün doğru olduğunu göstermez ve bir iddianın kanıtı sayılmaz; YKN bunu kanıt günlüğüne yazmaz.
- `differs` hangisinin yanlış olduğunu söylemez. Bulunan farklarda kod da açıklama da haklı olabilir.
- Örnek açıklamaların her birine tek bir yazım hatası konduğunda (bir rakam, bir işaret, ters çevrilmiş bir kesir, başka bir işlev) hiçbiri "aynı" sayılmadı (`tests/unit/test_docstring_check.py`).
- Altı paketin formülünü hesaplayan 562 işlevinin koduna rastgele bir hata konduğunda 501'inin yanıtı değişti. Altmışında yanıt hatanın durduğu yeri denetlemediğini kendisi yazıyordu; birinde hata sonucu değiştirmiyordu.
- 5–15. noktalardaki kuralların çoğu, geliştirilirken yayımlanmış paketlerde ve Uncertis'te görülen yanlış yanıtlardan çıktı. Görülmeyen bir yanlış yanıt türü kalmış olabilir.

Altı pakette ve Uncertis'te bulunanlar V-185'te, sayıları [`benchmarks/docs_packages.py`](../benchmarks/docs_packages.py) ile yeniden üretilebilir.

## Reddedilen seçenekler

- **Dil modeline sormak.** Ajan formülü okuyup `--is` ile sorabilir; yanıtı yine YKN verir. Komutun kendisi modelsiz ve her koşuda aynıdır.
- **SymPy'nin LaTeX okuyucusu.** Bağımlılık getirirdi ([ADR-0001](ADR-0001-name-and-license.md)). Kodun adlarını bilmediği için `Re`'nin tek ad mı, iki harfin çarpımı mı olduğunu seçemez.
- **Yalnızca kesin cebirle karşılaştırmak.** Türetim her zaman bulunmaz, bazen de uzun sürer. Yanlış formül için ise bir sayı yeter. Sayılar bütün projeye, cebir sorulan tek işleve bakar.
- **Farkı yanlış sayıp denetimi durdurmak.** `ykn check` bu sonucu kullanmaz. Açıklama bir iddia değildir; iddiaya dönüştürmek kullanıcının kararıdır.

## Kapsam dışı ve açık kalanlar (`pending`)

- Kodda birim çevirisi olmayan ama formülü başka birimde veren açıklamalar yalnızca birkaç onluk kuvvetiyle denenir; bulunursa `differs` yanıtının altında ipucu olarak yazar.
- Türev ve integral formülün sağında okunmaz. Matris çarpımı, `argmin`, koşullu toplam (`Σ_{i<j}`) ve başka işlevlere gönderme yapan formüller de (`f(x)`).
- 64'ten çok yolu olan ya da okunmayan kod `unread` kalır.
- Açıklaması başka dilde olan projeler. "Returns", "for", "otherwise" gibi sözcükler İngilizce aranır; formüllerin kendisi dile bağlı değildir.
- Bağımsız inceleme.

## Geri alma

Komut hiçbir kayda yazmaz. `src/ykn/commands/docs.py` ile `src/ykn/reading` içindeki `prose`, `meanings`, `tried`, `equations`, `guesses`, `verdicts`, `enough`, `customs`, `units`, `question` ve `docs` modüllerini, ajan ve düzenleyicideki iki çağrıyı kaldırmak yeter. `ykn read` LaTeX'i `books` ile okur, adları `names` ile eşler, girdileri `points` ile seçer; o üçü kalır.
