# ADR-0013: Koşul akıl yürütmesinde çözücü katmanı

Durum: Önerildi · Tarih: 2026-12-13 · Karar sahibi: depo sahibi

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

## Karar bekleyen noktalar

- `tests/unit/test_packaging.py` bugün isteğe bağlı bağımlılık grubu olmadığını sınar. Ek eklenirse bu kural ve [paketleme](../standards/04_release_security.md) belgesi birlikte değişir.
- `z3-solver` ikili tekerlek boyutu ve platform kapsamı (özellikle Python 3.15) kurulumdan önce ölçülmelidir; bu ADR'de ölçülmedi.
- Kısıt dili sözleşme şemasını (`schemas/method.schema.json`) değiştirir; şema sürümü artar.

## Kabul testi

Kabul edilirse: kısıtı olan iki yöntemin birleşimi, çelişen kısıtlarda unsat çekirdeğini ve `review_required` durumunu, ek kurulu değilken `unknown` durumunu veren bir test; temel kurulumun hâlâ bağımlılıksız kurulduğunu gösteren `tools/check_install.py`.
