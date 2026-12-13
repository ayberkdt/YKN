# ADR-0013: Koşul akıl yürütmesinde çözücü katmanı

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-13 · Karar sahibi: depo sahibi

## Bağlam

Dış değerlendirmenin P2 maddesi, bildirilmiş koşullar üzerinde çıkarım yapan bir motor istedi ve incelenecek teknikler olarak Datalog, kural motorları, SMT çözücüleri, sembolik matematik, varsayıma dayalı doğruluk bakımı ve Lean ispat yükümlülüklerini saydı. 13 Aralık 2026'da `ykn.catalog.reasoning` ile sınırlı bir sürüm uygulandı ([sözleşme](../provenance/02_contracts.md), "Sınırlı akıl yürütme"):

- koşullar kimliğe göre birleştirilir, sözleşmesi eksik yöntem sonucu `unknown` tutar;
- bir kişinin yazdığı `implies` ve `excludes` kuralları sabit noktaya kadar yayılır, çelişen dayanaklar `fail`, iki yönden ulaşılan denetim `inconsistent` olur;
- her iddia için gereksinimi karşılayacak en küçük kanıt kümeleri (`obligations`) hesaplanır.

Bu katman yalnızca önerme mantığıdır ve standart kütüphaneyle yazılmıştır. Şunları yapamaz:

- nicel koşulları karşılaştırmak (`n >= 30` ile `n >= 10`, `sigma > 0` ile `sigma >= 0`);
- bir koşul kümesinin tamamının birlikte sağlanabilir olup olmadığını, ikili kuralların ötesinde karar vermek;
- bir iddianın Lean teoremine eşlenmesini yükümlülük olarak üretmek (Lean denetimi yerel çalışma alanında ayrı yürür, ADR-0010).

Temel kurulumun bağımlılığı yoktur ([depo düzeni](../architecture/01_repository.md)); yeni bağımlılık ve katman değişikliği ADR ister ([SSS-DOC-003](../standards/05_docs_governance.md)).

## Öneri

1. Önerme katmanı temel kurulumda kalır; davranışı bu ADR'den etkilenmez.
2. Nicel koşullar için koşul tanımına isteğe bağlı, makinece okunabilir bir **kısıt** alanı eklenir (doğrusal eşitsizlikler ve sınırlar; örneğin `{"var": "n", "op": ">=", "value": 30}`). Alanı olmayan koşul bugünkü gibi yalnızca kimliğiyle akıl yürütmeye girer.
3. Kısıtları denetleyen çözücü **isteğe bağlı bir ek** olarak gelir (`pip install ykn[solver]`, aday: `z3-solver`). Ek kurulu değilse kısıtlı koşulların birlikte sağlanabilirliği `unknown` döner; hiçbir zaman `pass` değil.
4. Çözücünün `unsat` yanıtı bir çelişki **adayı**dır: hangi kısıtların çeliştiği (unsat çekirdeği) raporlanır, iddia kendiliğinden `fail` olmaz, inceleme ister. `sat` yanıtı kanıt değildir.
5. Datalog ya da tam bir kural motoru eklenmez: ikili kurallar ve sabit nokta bugünkü ihtiyacı karşılıyor; yeni ihtiyaç ölçülmeden genişletilmez.

## Uygulama (13 Aralık 2026)

Depo sahibi öneriyi aynı gün kabul etti. Uygulama öneriden üç noktada ayrılır; üçü de öneriyi daraltmaz:

- **Kısıt biçimi.** Koşul `constraints` alanı alır: `{"terms": {"n": 1}, "op": ">=", "value": 30}`, en çok 16 kısıt, kısıt başına en çok 8 değişken; işleçler `<`, `<=`, `==`, `>=`, `>` (eşitsizlik `!=` dışbükey olmadığı için yok). Değişkenler gerçel sayıdır ve bir bileşimde adla eşleşir. Kısıt bildiren sözleşme `schema_version` `"1.1"` olmalıdır; `"1.0"` sözleşmede kısıt reddedilir, kısıtsız sözleşmeler `"1.0"` kalır ve özetleri değişmez. Şemanın `$id`'si değişmedi, çünkü başka şemalar ona bu adla başvurur.
- **Çözücü olmadan da karar.** Tek değişkenli kısıtlar (`n >= 30` ile `n <= 10`) temel kurulumda, rasyonel aritmetikle kesin olarak karara bağlanır: her değişkenin en sıkı alt sınırı en sıkı üst sınırıyla karşılaştırılır, çelişki o iki kısıttır. Çözücü yalnızca birden çok değişkenli kısıtlar için gerekir; kurulu değilse yanıt `unknown`'dır, tek değişkenli çelişki yine bulunur. Yanıt hiçbir yolda `pass` değildir.
- **İnceleme durumu.** Çelişen kısıtlarda `assumptions` yanıtı `review_required: true` verir ve durum `pass` olamaz (`unknown` kalır, başka bir koşul kaldıysa `fail`). Ayrı bir `review_required` durum değeri eklenmedi; üç değerli mantık korunur.

Katmanlar: kısıt alanı `ykn.contracts.spec`, karar `ykn.catalog.constraints` (yalnızca standart kütüphane), z3 bağdaştırıcısı `ykn.adapters.solver` (z3 ilk denetimde, `importlib` ile yüklenir; modülü içe aktarmak z3'ü yüklemez). CLI `method assumptions` ve `trace assumptions` çözücüyü kuruluysa kullanır. z3'ün bildirdiği çelişen alt küme en küçük olmayabilir; her denetim 5 saniyede durur ve sonra `unknown` döner. Değişkenler gerçel olduğu için yalnızca tamsayılarda var olan çelişki (`n > 3` ile `n < 4`) bulunmaz.

Bağımlılık: `[project.optional-dependencies] solver = ["z3-solver>=5.5"]` (MIT lisanslı; 5.5.0.0 sınandı; tekerlekler `py3-none`, Linux x86_64 ve aarch64, macOS arm64 ve x86_64, Windows amd64 ve arm64; Windows amd64 tekerleği 17,7 MB). Temel kurulum bağımlılıksız kalır. CI'da `Solver extra (z3)` işi eki kurulu sınar, öteki işler kurulu değilken.

## Kabul testi (yerine getirildi)

`tests/unit/test_constraints.py` ve `tests/integration/test_constraint_reasoning.py`: kısıtlı iki yöntemin birleşimi çelişen kısıtları ve `review_required` durumunu, z3 kurulu değilken çok değişkenli kısıtlarda `unknown` durumunu verir; z3 kuruluyken çok değişkenli çelişki ve sağlanabilirlik z3 ile bulunur. Temel kurulum `tools/check_install.py` ile bağımlılıksız kurulur.
