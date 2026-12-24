# Yöntem sözleşmesi

Atıf, bir işlevin hangi kaynağa dayandığını söyler; ne hesapladığını ve hangi koşulda geçerli olduğunu söylemez. Aynı denklemden farklı yaklaşıklıklar uygulanabilir; bir uygulama yalnızca `float64` skaler, bir başkası türevlenebilir ve toplu olabilir. Ajan ya da kullanıcı doğru yöntemi addan çıkaramaz. Sözleşme işlemi, anlamsal girdi ve çıktıyı, uygulanabilirlik koşullarını ve kanıt gereksinimini ayrı alanlarda taşır.

## MethodSpec alanları

| Alan | İçerik |
|---|---|
| `method_id`, `revision` | Kavramsal kimlik ve sözleşme sürümü |
| `operation` | Denetimli sözlükten işlem adı |
| `implementations` | İçe aktarma simgesi, arka uç, kaynak özeti |
| `citations` | Kaynak, konum, ilişki, inceleme durumu |
| `inputs`, `outputs` | Anlamsal tip, biçim eksenleri, birim, çerçeve, `dtype`, girdi değişimi |
| `conditions` | Koşul kimliği, türü, açıklaması, denetleyicisi |
| `capabilities` | Belirlenimci, toplu, türevlenebilir, kesinlik derecesi gibi bildirilen özellikler |
| `limitations` | Desteklenmeyen dağılımlar, tanım kümeleri, tekillikler |
| `required_claims` | İddia, önermesi, hangi durumlar için kurulduğu (`scope`) ve kanıt gereksinimi |
| `lifecycle` | `experimental`, `stable`, `deprecated` |

`scope` şemada isteğe bağlıdır, ama yazılmadığında hiçbir test iddiayı destekleyemez ([ADR-0041](../decisions/ADR-0041-claims-name-their-cases.md)). Sözleşme dekoratörle ya da kodun yanındaki bir `*.method.json` dosyasıyla yazılır. Yan dosyada `implementations` girdisinin arka ucu ve kaynak özeti yazılmayabilir; ikisi taranan koddan alınır.

Biçim: [method.schema.json](../schemas/method.schema.json); doğrulanmış örnek: [method.example.json](../schemas/examples/method.example.json). Kuramsal karmaşıklık `capabilities` içinde adlandırılmış girdi boyutlarıyla yazılır; ölçülmüş başarım ayrı bir `benchmark` kanıtıdır.

İşlem sözlüğü hiyerarşiktir, ad alanlıdır ve sürümlenir. `uq.covariance.propagate` ile `probability.pushforward` ilişkilidir ama özdeş değildir; ilişki elle kaydedilir. MVP evrensel bir ontoloji kurmaz. Dış sözlükler (biyoinformatik için EDAM, birimler için QUDT) uygun olduğu alanda eşlenir; bir alan kendisine uymayan ontolojiye zorlanmaz. Gömme (embedding) tabanlı arama yalnızca aday getirir; bilimsel uyumluluğun kanıtı değildir.

## Dört koşul türü

| Tür | Örnek | Nasıl değerlendirilir |
|---|---|---|
| `executable` | Kovaryans belgelenmiş tolerans içinde simetrik ve pozitif yarı tanımlı (tolerans matris ölçeğine göreli, varsayılan `1e-12`, en çok `1e-6`; daha büyük, negatif ya da sayı olmayan tolerans `unknown` verir) | Denetleyici çalışır |
| `analytic` | Dönüşüm bölgede türevlenebilir; Lipschitz sabiti geçerli | İspat ya da türetim kanıtı; yoksa `unknown` |
| `empirical` | Gürültü Gauss dağılımlı; ölçümler bağımsız | Veriyle çelişebilir, veriyle kanıtlanamaz |
| `intended_use` | Çalışma rejimi, ölçüm belirsizliği, uygulama emniyeti | İnsan incelemesi |

Çalıştırılabilir koşul `C.`, diğerleri `A.` önekini alır. Ampirik varsayım için beş durum ayrı tutulur: bildirildi, değerlendirildi, desteklendi, çelişildi, bilinmiyor. Sonlu örnek bir dağılım ya da bağımsızlık varsayımını çürütebilir ama genel olarak kanıtlayamaz.

### SSS-PRV-003: Bilinmeyen, bilinmeyen olarak kalır

- MUST: Bir koşulun değeri `pass`, `fail`, `unknown` ya da `not_applicable`tır. Eksik bilgi hiçbir zaman `pass` üretmez.
- MUST: `not_applicable` yalnızca uygulanamazlığı gösteren açık bir kural ve gerekçeyle verilir.
- MUST: Koşullar şu kurallarla birleştirilir: "ve" bağlacında herhangi bir `fail` sonucu `fail` yapar, uygulanabilir bütün koşullar `pass` ise sonuç `pass`, aksi hâlde `unknown`dur; "veya" bağlacında herhangi bir `pass` sonucu `pass` yapar, uygulanabilir bütün koşullar `fail` ise sonuç `fail`, aksi hâlde `unknown`dur.
- MUST: Üstverideki ifade çalıştırılmaz (`eval` yok). Denetleyici, izinli kimlik listesinden (`covariance.psd`) seçilir ve güvenilen kodda yaşar; güvenilmeyen katalog yalnızca bildirim taşır.
- MUST: Zorunlu bir alan boş bırakılmaz; bilinmiyorsa `null` ve gerekçesi yazılır.

Bu kurallar `src/ykn/contracts/logic.py` içinde uygulanmıştır (P2'de `prototypes/logic3.py` dosyasından taşındı). Dokuz girdi birleşimi ve uzunluğu dörde kadar bütün birleşimler üzerinde `unknown` değerinin hiçbir yolda `compatible` üretmediği (`match_status`, `assess` ve `method find` yolları) `tests/unit/test_logic.py` içinde sınanır. Sözleşme kaydı `MethodSpec` ve elle yazılmış doğrulayıcı `src/ykn/contracts/spec.py`, güvenilen denetleyici listesi (`shape.compatible`, `covariance.psd`) `src/ykn/contracts/checkers.py` dosyasındadır; listede olmayan denetleyici çalıştırılmaz, koşul `unknown` kalır.

| Girdiler | "ve" | "veya" |
|---|---|---|
| `pass`, `pass` | `pass` | `pass` |
| `pass`, `fail` | `fail` | `pass` |
| `pass`, `unknown` | `unknown` | `pass` |
| `fail`, `unknown` | `fail` | `unknown` |
| `fail`, `fail` | `fail` | `fail` |
| `unknown`, `unknown` | `unknown` | `unknown` |
| `pass`, `not_applicable` | `pass` | `pass` |
| yalnızca `not_applicable` ya da boş | `not_applicable` | `not_applicable` |

Keşif sorgusu yöntemin koşullarının "ve" sonucunu üç sınıfa çevirir: `pass` ya da `not_applicable` ise `compatible`, `unknown` ise `conditional`, `fail` ise `incompatible`.

## Gereğinden güçlü koşul da hatadır

```python
@scientific_method(
    "example.uq.linear_covariance",
    operation="uq.covariance.propagate",
)
def propagate_covariance(jacobian, covariance): ...
```

Doğrusal dönüşümde `Cov(AX) = A P Aᵀ` özdeşliği sonlu ikinci momenti olan her dağılım için geçerlidir; Gauss varsayımı gerekmez. Doğrusal olmayan dönüşümün birinci mertebe yaklaşıklığı ise yerel doğrusallaştırmanın yeterliliğini gerektirir. İkisi ayrı yöntemler ya da ayrı iddialar olarak kaydedilir; birincisine Gauss koşulu eklemek yöntemi gereksiz yere `conditional` yapar ve yanlış bir bilimsel beyandır.

Sayısal toleransla yapılan pozitif yarı tanımlılık denetimi kesin bir ispat değildir. Denetleyicinin maliyeti çekirdeğinkini aşabilir; bu yüzden üç kip vardır: `off` (varsayılan; yalnızca üstveri), `boundary` (public sınırda ucuz denetimler) ve `audit` (bütün çalıştırılabilir koşullar). API geçerli girdi gerektiriyorsa ucuz korumalar kipten bağımsız olarak zorunludur.

## Anlamsal tipler ve bileşim

Bir kapının tipi anlamsal sınıf, biçim kısıtı, birim, çerçeve, zaman ölçeği, belirsizliğin anlamı ve değişebilirlikten oluşur. `Covariance[StateECI]`, Jacobian ya da dönüşüm olmadan `Covariance[KeplerianElements]` ile uyumlu değildir. Birim dönüşümü çizgede açık bir düğümdür. Gürültü bağıntı grubu ve ortak gizli kaynak kimlikleri veriyle birlikte taşınır.

`FisherInformation` kendiliğinden `ParameterCovariance` değildir: tersinirlik ve yorum (Cramér–Rao alt sınırı mı, örnekleme kovaryansı mı) koşulları sağlanmalıdır. İş akışı bileşimi dönüşüm ya da değerlendirme düğümü önerebilir; aynı biçimdeki iki matrisi hiçbir zaman eş saymaz.

### Sınırlı akıl yürütme (`ykn.catalog.reasoning`)

Bildirilmiş sözleşmeler üzerinde dört soru yanıtlanır; hiçbir şey çalıştırılmaz ya da ispatlanmaz, yanıt kanıt değildir:

- **Bu sonuç hangi varsayıma dayanıyor?** `ykn trace assumptions RUN ÇIKTI` çıktının soyundaki yöntemlerin koşullarını kimliğe göre birleştirir; `ykn method assumptions` aynısını yöntem listesi için yapar. Sözleşmesi eksik yöntem `undeclared` listesine girer ve sonuç `unknown` kalır; aynı koşul kimliği iki türle bildirilmişse `conflict` işaretlenir. Soy eksikse komut 3 ile çıkar.
- **Bu varsayım kaldırılabilir mi?** `ykn method alternatives ID --without KOŞUL` aynı `operation` için o koşulu bildirmeyen yöntemleri `known` altındaki eşleşme sınıfıyla verir. Başka yol eşdeğer yol değildir.
- **İddiaları birleşince ne söylenebilir?** Bu soru sözleşmeyle değil bileşim belgesiyle yanıtlanır: `ykn verification compositions` ([ADR-0029](../decisions/ADR-0029-composition.md)).
- **İki yöntem birleştirilebilir mi?** `ykn method compose A B` A'nın çıktılarını aynı `semantic` taşıyan B girdileriyle eşler; `unit`, `frame`, `dtype` eşitse `pass`, bir yanda yoksa `unknown`, farklıysa `fail`. Şekilde B'nin simgesel ekseni A'nın o eksenine bağlanır (iki yöntemin simge adları birbirine bir şey söylemez); aynı simge iki girdide ya da bir girdinin iki ekseninde (`[n, n]`, kare matris) iki farklı sayıya bağlanırsa `fail`, iki farklı A eksenine bağlanırsa `unknown`; A'nın simgesel eksenine karşı B'nin sabit sayısı `unknown`, iki farklı sayı `fail`dir. Bir girdiyi birden çok çıktı besleyebiliyorsa çıktıların girdilere bütün atamaları (en çok 4096) simgeler birlikte bağlanarak denenir; en az `fail`, sonra en az `unknown` veren atama seçilir, eşitlikte çıktı adı belirler, bildirim sırası değil (`chosen`, `assignment_search`). Aynı denetim sonuçlarını ve aynı simge boyutlarını veren adaylar tek aday sayılır. Sınır yine aşılırsa her girdi kendi en iyi eşleşmesini tutar ve çıktı bunu söyler; o zaman yalnızca girdiler arası simge çakışmasından doğan bir `fail` kanıtlanmış sayılmaz, `unknown` olarak raporlanır (`unsettled_by: assignment_search_limit`) ve yanıt `conditional` olur. Her eşleşen girdi seçilen eşleşmesiyle değerlendirilir: `compatible` için hepsi `pass` olmalı, tek bir `fail` girdi bütün yanıtı `incompatible` yapar (`inputs_failed`). Hiçbir çıktının beslemediği girdiler `inputs_external`'dır ve yanıt `partial` işaretlenir: durum yalnızca eşleşen girdiler içindir, bütün iş akışının geçerliliği değildir. Bileşik, iki yöntemin koşullarının birleşimine dayanır; iki yöntemin aynı koşul kimliğini farklı tanımlaması (`condition_conflicts`) ya da kısıtların çelişmesi `review_required` verir ve durumu `compatible` olmaktan çıkarır.
- **İspat için ne eksik?** `ykn evidence audit` her iddia için `obligations` verir: gereksinimi karşılayacak en küçük kanıt türü kümeleri (üst kümesi olan seçenek atılır, en çok 16 seçenek, kesilirse `truncated`). Uygulanabilir bir `fail` varken gereksinimi karşılamak iddiayı `review_required` yapar.

Koşullar arasındaki ilişkileri sözleşme bilmez; bir kişi `--rules DOSYA` ile yazar: `{"schema_version": "1", "rules": [{"kind": "implies", "if": A, "then": B, "reason": ...}, {"kind": "excludes", "a": A, "b": B, "reason": ...}]}` (en çok 512 kural). Kurallar verilince `assumptions` (ve `trace assumptions`) üç şey ekler: dayanılan koşulların gerektirdiği koşullar `implied` altında listelenir ve onlar da sağlanmalıdır; birbirini dışlayan iki dayanak `contradictions` altına girer ve durum `fail` olur; `known` denetimleri kurallar boyunca sabit noktaya kadar yayılır (`A` gerektirir `B`: `A` geçerse `B` geçer, `B` kalırsa `A` kalır; `A` dışlar `B`: biri geçerse öteki kalır). Hem `pass` hem `fail` çıkan koşul `inconsistent` listesine girer ve durumu `pass` olmaktan alıkoyar. Kural bir kişinin beyanıdır, kanıt değildir; kurallar önerme mantığıdır, niceleyici yoktur.

Nicel koşullar ([ADR-0013](../decisions/ADR-0013-condition-solver.md)): bir koşul `constraints` alanında doğrusal kısıtlar bildirebilir, örneğin `{"terms": {"n": 1}, "op": ">=", "value": 30}`; böyle bir sözleşmenin `schema_version` değeri `"1.1"`dir. `assumptions` dayanılan koşulların kısıtlarını birlikte denetler ve yanıtın `constraints` alanında `sat`, `unsat`, `unknown` ya da `none` verir. Tek değişkenli kısıtlar temel kurulumda rasyonel aritmetikle kesin olarak karara bağlanır; birden çok değişkenli kısıtlar isteğe bağlı `ykn[solver]` eki (z3) kuruluysa onunla, değilse `unknown`. Çelişki (`unsat`) çelişen kısıtları listeler, `review_required` doğru olur ve durum `pass` olamaz; koşul kendiliğinden `fail` sayılmaz, çünkü kısıt bir beyandır. `sat` kanıt değildir. Karara bağlanamayan kısıtlar (`unknown`) da durumu `pass` olmaktan çıkarır. Datalog ya da Lean yükümlülüğü yoktur.

Değişken kimliği ([ADR-0014](../decisions/ADR-0014-quantity-identity.md)): koşul `variables` alanında kısıt değişkenlerinin hangi niceliği gösterdiğini bildirebilir, örneğin `{"n": {"quantity": "stats.sample_size", "unit": "1", "domain": "integer"}}`; böyle bir sözleşmenin `schema_version` değeri `"1.2"`dir. Bildirilmiş değişkenin kimliği niceliğidir: iki adla bildirilen tek nicelik tek değişkendir, tek adla bildirilen iki nicelik iki değişkendir. Bildirilmemiş bir ad yalnızca kendi koşul kimliği içinde tek değişkendir; kısıtlar ancak bu adlar koşullar arasında tek nicelik sayılınca çelişiyorsa yanıt `unknown` ve `possible_conflict` olur, inceleme ister. Aynı nicelik iki birimle ya da iki tanım kümesiyle bildirilmişse karşılaştırılmaz (`problems`). `integer` değişkenler tamsayılar üzerinde karara bağlanır (`n > 3` ile `n < 4` çelişir). Bir koşul kimliği iki yöntemde farklı tanımlanmışsa (tür, denetleyici, kısıt ya da değişken) her tanımın kısıtları sayılır ve satır `conflict: true`, `differs_in` verir; açıklama metnindeki fark sayılmaz.

## Değerlendirme arayüzü

`assess(method_id, inputs_summary, assertions, scope)` her koşul için durum, gerekçe ve güvenliyse gözlenen değeri döndürür; ham veri varsayılan olarak döndürülmez. `find` yalnızca bildirilmiş alanları kullanır: `positive_weights=true` isteği, adından çıkarımla değil yöntemin `capabilities` alanıyla eşleşir.

## P2 kabul testleri

Biçim ve çerçeve uyuşmazlığı; `unknown` yayılımı; gerekçesiz `not_applicable` reddi; üstveri ifadesinin çalıştırılmaması; ortak gürültü uyuşmazlığı; seçilen arka uçta türev yeteneği; kesin ve yaklaşık yöntem ayrımı; şema ve sözlük sürümü göçü. Ayrıca bir inceleyici, örneklenen sözleşmeleri kaynak ve kodla karşılaştırır: yanlış bir üstveri beyanı yazım hatası değil bilimsel kusurdur.
