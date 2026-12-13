# ADR-0012: P4.2 durdurma ölçütünün sayısal eşiği

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-13 · Karar sahibi: depo sahibi

## Bağlam

ROADMAP'in daraltma tablosu P4.2 için "açık çizge kurmak gerçek bir hesapta kullanılamayacak kadar zahmetli" satırını taşır, ama sayısal eşik yazılmamıştı. [Uncertis iz pilotu](../adoption/uncertis_trace.md) bu yüzden ölçütü **karar verilemez** olarak bıraktı. Aynı gün yapılan ölçümler (el ile yazılmış listelerle 17/17 yakalama ve 53/60 yanlış alarm; durağan çağrı kapanışıyla 15/17 yakalama ve 47/60 yanlış alarm) bu kararın yazılmasından önce görülmüştür. Ölçümün düzenlemelerini, ölçümü yapan ve kapanışı yazan aynı ajan seçmiştir ([SSS-AGT-004](../AGENTS.md)).

## Karar

P4.2'nin etki çözümlemesi, kullanıcının elle bağımlılık listesi yazmadığı yolda (`static-dependencies`) şu iki eşiği birlikte sağlarsa yararlı sayılır:

- kaçırma oranı, gerçekten etkilenen çıktılar içinde **en çok yüzde 10**;
- yanlış alarm oranı, etkilenmeyen çıktılar içinde **en çok yüzde 50**.

Eşikler yalnızca **bağımsız** bir ölçümde uygulanır: düzenlemeleri ve gerçek etkilenmeyi uygulayıcıdan ayrı biri seçer ve ölçüm koşulmadan önce bu eşikler, düzenleme listesi ve yeniden yürütme ölçütü kayda geçer. 13 Aralık 2026 ölçümü bu koşulu sağlamadığı için eşiklerle değerlendirilmez. Bu karar, sonuçları görüldükten sonra yazıldığı için yalnızca ileriye dönük uygulanır.

Bağımsız ölçüm yapılana kadar P4.2'nin durumu `pending` kalır. Bağımsız ölçüm iki eşiği de sağlamazsa ROADMAP'teki daraltma uygulanır: P4 araştırma ad alanına alınır, P6–P7 sentetik çizgelerde sürer.

## Sonuçlar

- Mevcut ölçüm bu eşiklerin yalnızca kaçırma tarafına yakındır (2/17, yaklaşık yüzde 12); yanlış alarm tarafı (47/60, yaklaşık yüzde 78) uzaktır. Bu bir öngörü değil, bağımsız olmayan ölçümün kaydıdır.
- Yanlış alarm oranını düşürmek yöntem düzeyinden daha ince olay gerektirir; bu, bağımsız ölçümden önce yapılabilir, ama eşik değiştirilmez.

## Kabul testi

Ön kaydı ölçümden önce depoya işlenmiş, uygulayıcıdan ayrı seçilmiş düzenlemelerle koşulan bir `benchmarks/uncertis_trace.py` (ya da başka bir gerçek kütüphane) ölçümü, kaçırma ve yanlış alarm oranlarını bu iki eşikle karşılaştırır ve sonucu ROADMAP'e yazar.
