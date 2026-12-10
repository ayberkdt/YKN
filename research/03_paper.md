# Yayın stratejisi

## Makale A (önce)

Çalışma başlığı: *Scientific Method Contracts for Evidence-Aware Discovery in Numerical Software*.

Katkı: içe aktarmasız statik yöntem kaydı, uygulanabilirlik ve kanıt anlambilimi ve birden çok alanda denetimli ajan deneyi. Karşılaştırma olağan depo aramasıyla, eşit içerikli RAG ile, yalnızca atıf üstverisiyle ve anlamsal araç kayıtlarıyla yapılır. Evrensel bir ispat ve iz sisteminden daha ulaşılabilir bir hedeftir ve yalnızca P0–P3 ile E1'i gerektirir.

İyileşme ölçülmezse bulgu olduğu gibi yayımlanır ya da katkı mimariye daraltılır. Olası yerler: yazılım ölçütlerini karşılıyorsa çalışan SDK için JOSS; yöntem ve değerlendirme için Journal of Computational Science ya da Computing in Science & Engineering. Derginin kapsamı ve güncel gönderim kuralları gönderim sırasında denetlenir; burada doğrulanmamıştır.

## Makale B (P6–P7'den sonra)

Çalışma başlığı: *Goal-Oriented Scientific Provenance: Scoped Evidence Propagation and Selective Revalidation*.

Olası katkılar: sınırlı çizge üzerinde tipli kanıt çizgesi için biçimsel anlambilim, sağlam sınır yayılımı ve uygulanabilirlik denetleyicisi, korumacı geçersiz kılma ve eniyilemeye dayalı plan, bağımsız karşılaştırma. Çekirdek yineleme bilinmektedir; makale en yakın çalışmalara göre yeni bir bağ, teorem, algoritma ya da ampirik iyileşme göstermek zorundadır. Sayısal yöntem katkısı yeterince güçlüyse ACM TOMS ya da SIAM SISC, sistem katkısı ağır basıyorsa iş akışı ve köken dergileri düşünülür. Kabul ya da çeyreklik dilim vaadi yoktur.

## Makale iskeleti

1. Giriş: problem, kapsam, araştırma soruları
2. İlgili çalışmalar: atıflı yetenek matrisi
3. Tanımlar: yöntem kimliği, uygulama sürümü, iddia ve kanıt, koşullar, çizge anlambilimi, sınırlılıklar
4. Yöntem: statik çıkarım, sorgu, kanıt politikası, isteğe bağlı nicel algoritma, karmaşıklık, varsayımlar, varsa ispat
5. Uygulama: public SDK, bağdaştırıcılar, tehdit modeli, birlikte çalışabilirlik
6. Değerlendirme: ön kayıtlı taban çizgileri, görevler, alanlar, ölçütler, istatistiksel çözümleme
7. Sonuçlar: birincil ölçütler, belirsizlik, başarısızlıklar, kol karşılaştırmaları, ek yük, nitel örnekler
8. Tartışma: geçerlilik tehditleri, açıklama maliyeti, model kayması, iz eksikliği, aktarılabilirlik
9. Sonuç: yalnızca ölçülmüş katkılar; tekrar üretim çıktıları

## İddia kaydı

Makalede bir iddia yazılmadan önce sağdaki kanıt elde olmalıdır.

| İddia | Gereken kanıt |
|---|---|
| Belirteç tüketimini azaltır | Eşit erişimle eşlenmiş belirteç ölçümü; maliyet hesabı |
| Daha iyi bilimsel yanıt verir | Bağımsız bilimsel değerlendirme ölçeği; belirsizlik ve başarısızlık çözümlemesi |
| Yinelenen kodu azaltır | Görev düzeyinde eşdeğerlik etiketleri; fark incelemesi |
| Bayat kanıtı saptar | Mutasyon ve etki testleri; açık kapsam anlambilimi |
| Sertifikalı sınır verir | Sağlamlık ispatı, doğru denetleyici, geçerli varsayımlar, yuvarlama denetimi |
| Yeniden doğrulama maliyetini düşürür | Gerçek maliyetler, taban çizgisi, kabul edilemez kritik kaçırma yok |
| Yenidir | Sistematik tarama ve en yakın çalışmayla karşılaştırma |
| Genellenebilir | Birden çok alan ve en az bir dış yazılım vakası |

Bu tablo makalenin `claims.json` dosyasının kaynağıdır ([SSS-DOC-007](../standards/05_docs_governance.md)).

## Tartışmada yer alacak sınırlılıklar

Geçerlilik tehditlerinin azaltma yolları [02_experiments.md](02_experiments.md) içindedir; makale ayrıca şunları açıkça yazar. Kendi depolar aynı tasarım alışkanlıklarını paylaşır; işlem sözlüğünün kapsamı sınırlıdır; başka diller sınanmamıştır. Belirteç sayısı nitelik değildir; testin geçmesi doğruluk değildir; kaynağın var olması türetim değildir; bilinen soy bütün ilgiyi vermez. Açıklama ve bakım süresi raporlanır: 500 belirteç kazandıran ama pahalı elle derleme gerektiren bir kayıt net fayda sağlamayabilir.
