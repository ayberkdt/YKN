# İlgili çalışmalar ve özgünlük sınırları

Bu belge bir başlangıç haritasıdır; sistematik tarama ya da özgünlük kanıtı değildir. Aşağıdaki çalışmaların hiçbiri bu sürüm hazırlanırken tam metin olarak okunmamıştır. Bibliyografik kayıtların hangilerinin dış kayıtla karşılaştırıldığı [REFERENCES.md](../REFERENCES.md) içinde belirtilir; "bilinen katkı" sütunu v0.1'den aktarılmıştır ve yayın öncesinde kaynağından doğrulanmalıdır.

## En yakın çalışmalar

| Çalışma | v0.1'e göre katkısı | Bu proje için sınır |
|---|---|---|
| DueCredit (2016) | Dekoratörle yazılım, yöntem ve veri atıflarının toplanması | Çalışma zamanında otomatik atıf yeni değildir |
| In-code citation practices (2021) | Araştırma yazılımı kütüphanelerinde kod içi atıf tutarlılığı çözümlemesi | Problem tanımı vardır; sayısal bulgular makaleden doğrulanmadan kullanılmaz |
| AutoCert (2009) | Matematiksel yazılımda doğrulamaya dayalı izlenebilirlik | Denklem, kavram, kod ve doğrulama bağı tek başına yeni değildir |
| noWorkflow | Python yürütme kökeni ve çözümlemesi | Dinamik soy ve dilimleme var olan bir alandır |
| FAIRSCAPE | Makinece yorumlanabilir kanıt çizgeleri | Bilimsel kanıt çizgesi özgünlük iddiası olamaz |
| W3C PROV | Köken veri modeli standardı | Yeni çizge biçimi yerine uzantı |
| Workflow Run RO-Crate | İş akışı yürütme üstverisi | Tekrar üretilebilirlik dışa aktarımı için var olan standart |
| FORCE11, CFF, CodeMeta | Yazılım atıf üstverisi | Atıf ile yürütme kökeni ayrı şeylerdir |
| EDAM, bio.tools | İşlem ve veri tipleri, anlamsal keşif, iş akışı bileşimi | Anlamsal araç kaydı ve bileşim yeni değildir |
| Hedefe yönelik hata kestirimi, doğrulanmış sayısal hesap | İlgi niceliği hatası, eşlenik, sınırlar | Hata yayılım formülü yeni değildir |
| Gerileme testi seçimi, güvence vakaları | Değişiklik etkisi, seçici doğrulama | Test seçimini eniyilemek tek başına yeni değildir |

Son iki satır tekil makale değil araştırma alanıdır; ayrıntılı tarama bir araştırma görevidir.

## Aday katkılar

| | Hipotez | Tür | Sınanacağı yer |
|---|---|---|---|
| H1 | Statik, işlev düzeyinde, sürümlü anlamsal sözleşmeler, kaynak ve kanıt gereksinimleriyle birlikte, bilimsel kodu içe aktarmadan keşif ve denetimi iyileştirebilir | Mühendislik | P2–P3 pilotları |
| H2 | Yapılandırılmış sözleşmeler ve kapsamlı kanıt sorgusu, karşılaştırılabilir belge getirmeye göre yöntem seçimini, varsayım sorgulamayı ve belirteç verimini iyileştirir | Ajan araştırması | E1 |
| H3 | Çıktıya özgü kanıt çizgeleri ile geçerli yerel nicel sınırlar, değişen hesapların kapsama duyarlı korumacı değerlendirmesini sağlar | Biçimsel, sayısal | E2, E4 |
| H4 | Kapsamlı iddia bağımlılıkları ve hedef toleransı, tam yeniden koşudan ve yalnızca bağımlılığa dayalı seçimden daha ucuz yeniden doğrulama planları seçmeye yardım eder; kabul edilemez yanlış negatif üretmeden | Eniyileme | E5 |

Dört hipotezin de özgünlüğü belirsizdir. H2 en kolay sınanabilir olandır ve yalnızca P0–P3'ü gerektirir; bu yüzden yol haritasında öne alınmıştır.

## Yayın öncesi tarama protokolü

**Kaynaklar.** Google Scholar, Crossref ve OpenAlex, arXiv, ACM DL, IEEE Xplore, erişim varsa Scopus ve Web of Science; araçlar için GitHub, PyPI ve Zenodo.

**Sorgu aileleri.**

1. `scientific software function level citation decorator provenance`
2. `equation source code traceability formal verification scientific computing`
3. `output specific provenance dynamic slicing citation`
4. `evidence graph scientific claim invalidation`
5. `scientific semantic tool discovery executable contracts LLM agents`
6. `goal oriented error estimation provenance numerical software`
7. `incremental assurance case regression test selection quantitative risk`

**Kayıt.** Her arama için tarih, veritabanı, sorgu, sonuç sayısı, dahil etme ölçütü, tam metne erişim ve her yetenek için dayanak. Kayıtlar DOI ile tekilleştirilir; dışlananlar gerekçesiyle saklanır. DueCredit, AutoCert, FAIRSCAPE, noWorkflow ve EDAM'ın geriye ve ileriye atıfları izlenir. Formül izleme ve ispat taşıyan bilim başlıklı yakın tarihli ön baskı ve araçlar ada göre değil, gerçek depo ve makale üzerinden incelenir.

## Özgünlük matrisi

Her çalışma için sütunlar: yıl, yazılım ve sürümü, yöntem düzeyinde atıf, içe aktarmasız statik dizin, çalıştırılabilir koşullar, kapsama duyarlı kanıt, dinamik çıktı soyu, sertifikalı nicel sınır, kaynak geçersizleşmesi, eniyilenmiş yeniden doğrulama, ajan deneyi, birlikte çalışabilirlik, sınırlılıklar.

Hücreler `yes`, `no`, `partial`, `unknown` değerlerini alır ve atıflı dayanağa bağlanır; metinde geçmemesi `no` sayılmaz, `unknown` yazılır. En yakın iki ya da üç çalışma aynı test verisiyle yeniden üretilir; zayıf bir karşılaştırma hedefi kurulmaz. Katkının türü (bütünleştirme, ampirik bulgu ya da teorem) açıkça ayrılır. H3 ya da H4 önceki çalışmalarca karşılanmışsa hedef ajan odaklı değerlendirmeye ya da gerçekten açık kalan soruya daraltılır.
