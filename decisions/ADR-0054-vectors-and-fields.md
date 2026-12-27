# ADR-0054: Kuramlarda vektörler ve alanlar

Durum: Önerildi (2026-12-27; uygulandı) · Tarih: 2026-12-27 · Karar sahibi: depo sahibi

## Bağlam

Kuram dosyaları ([ADR-0045](ADR-0045-theories.md)) yalnızca sayıları tanıyordu. Bir yörünge üç koordinat denklemi, açısal momentum üç tanım, dışmerkezlik vektörü üç uzun satır demekti. Uncertis için yazılan iki cisim kuramı böyleydi ve okuyan kişi vektör yasasını satırların arasından çıkarmak zorundaydı. Yere göre değişen büyüklükler ise hiç yazılamıyordu: Maxwell denklemleri, akışkanlar, dalgalar ve Schrödinger denklemi kapsam dışıydı.

Fizikte varsayımların en çok gizlendiği yer burası. "Sürtünme yok", "akışkan sıkışmaz", "akım yok" gibi kabuller bir alan denkleminden terim siler; hangi sonucun hangi terime dayandığı çoğu kitapta yazmaz.

## Kaynak

| Kaynak | Ne kadarı okundu |
|---|---|
| W. Hereman, P. J. Adams, H. L. Eklund, M. S. Hickman, B. M. Herbst, "Direct Methods and Symbolic Software for Conservation Laws of Nonlinear Equations", arXiv:0803.0083 | Arama sonucunda görünen özeti. Yöntemi (bilinmeyen katsayılı yoğunluk, ölçek ağırlıkları) bu özetten ve genel bilgiden biliyoruz; makalenin tamamı okunmadı, kod alınmadı |

Vektör özdeşlikleri ve örneklerdeki sonuçlar ders kitabı bilgisidir. Doğruluklarını kaynak değil türetim gösterir: hepsi testte türetiliyor, örneklerin eşitliklerini Lean de denetliyor.

## Karar

1. **Dosya biçimi genişler, eskisi değişmez.** Büyüklüklere üç anahtar eklenir. `vector = 3` (düzlemde 2) bileşen sayısıdır, `field = true` büyüklüğün yere bağlı olduğunu söyler, `place = true` yerin kendisini (`x`, `y`, `z`) bildirir. Bu anahtarları kullanmayan bir kuram eskisi gibi okunur; `norm` ya da `div` adlı bir büyüklüğü olan da.

2. **Formüller kitaptaki gibi yazılır.** `dot`, `cross`, `norm`, `vec`, `grad`, `div`, `curl`, `lap`, `along(v, f)` ve `d(f, x)`. `r.x` bileşen, `u_xx` ise `d(u, x, x)` demektir. Vektörlerin yalnızca eşit olduğu söylenebilir. Skaler ile vektör toplanınca, iki vektör yıldızla çarpılınca okuma ne yazılması gerektiğini söyleyerek durur.

3. **Cebir yalnızca sayı görür.** Bir vektör formülü okunurken bileşenlerine açılır; operatörler dik ve sabit eksenlerdeki tanımlarıyla yazılır (`theory/vectors.py`). Arama, denetim ve Lean aktarımı bileşenlerle çalışır, yeni bir cebir gerekmez. Kişiye her zaman kendi yazdığı gösterilir; varsayım listesinde vektör yasası tek satırdır.

4. **Bir denklem değişimleriyle birlikte gelir.** `div(E) = rho/eps` her yerde ve her an tutuyorsa zamana göre ve `x` boyunca değişimi de tutar. Yükün korunumu bu değişimlerden çıkar. Türetimde en çok iki kez değişim alınır; hangisinin alındığı kaydedilir (`ampere.x` yasasının `x` boyunca değişimi gibi) ve "varsayım `delta` kadar şaşarsa" yanıtında da yazar.

5. **Karşı örnek bir noktadaki değerlerdir.** Bir noktada bir vektör alanının kendisi 3, birinci değişimleri 12, ikinci değişimleri 30 sayıdır ve denklemler bunları birbirine bağlar. Harflerle çözmek bu yüzden dakikalar sürüyordu. Değerler artık sırayla konuyor: önce büyüklükler, sonra birinci değişimler, sonra ikinciler (`theory/jets.py`). Denklem en yüksek değişimlerinde doğrusal olduğu için her adım doğrusal bir denklem takımıdır. Akışkan örneğinde beş dakikada bitmeyen soru üç saniyenin altına indi.

6. **Kaybolmayan yoğunluklar akışlarıyla bulunur.** `ykn theory constant` bir alan kuramında `(yoğunluk)' + div(akış) = 0` arar (`theory/currents.py`). Yoğunluk ile akış, katsayıları bilinmeyen çarpımların toplamıdır. Varsayımların tuttuğu rastgele noktalarda, bir asal sayıya göre, katsayılar doğrusal bir takımın çözümüdür. Bulunan her çift sonra kuramdan türetilir; türetilemeyen yazılmaz. Kendisi bir diverjans olan yoğunluk hiçbir şey söylemediği için listeye girmez.

7. **Kod bağı dizileri tanır.** `def acceleration(r, mu)` işlevindeki `r` dizisi, `r` vektörünün bileşenleridir; `gives = "r''"` yazmak yeter. Dizilerin okunması [ADR-0050](ADR-0050-reading-code.md)'dadır.

8. **Başka bir varsayımla sonuç bileşen bileşen yazılır.** Noktasal çekim yerine basık gezegen konunca `h' = 0` sonucunun yerini `h.x' = -3*J2*R^2*mu*r.y*r.z/norm(r)^5` ve öteki iki bileşen alır. Her satır yeni varsayımdan türetilmiştir.

## Ne gösterir, ne göstermez

- **"Follows"** önceki anlamındadır: denetlenmiş bir türetim var. Vektör sonucunda her bileşenin türetimi vardır.
- **"Does NOT follow"** bir noktadaki sayılardır. Bu sayılar denklemleri ve ikinci dereceye kadar değişimlerini sağlar, sonucu bozar. O noktanın çevresinde denklemleri çözen bir alanın varlığını göstermez. Dolayısıyla "gerekli" sözü de bu değişimlerle kurulabilen türetimler içindir.
- **Kaybolmayan yoğunluk listesi** istenen çarpımlarla sınırlıdır. Akış da sınırlı çarpımlar arasında arandığı için çıktı "there can be others" der.
- Integral, sınır koşulu, tensör, eğri koordinat ve ortalama yazılamaz. Tensör bileşen bileşen yazılabilir.

## Reddedilen seçenekler

- **Vektörler için ayrı bir cebir** (bileşensiz, özdeşlik kurallarıyla). Türetimler daha kısa olurdu. Buna karşılık hangi özdeşliklerin yeteceğini bilmek gerekir ve "çıkmıyor" denemezdi. Bileşenlerde var olan arama ve denetim olduğu gibi işler.
- **Eğri koordinatlar.** Küresel koordinatlarda `div` ve `lap` için ölçek çarpanları gerekir. Kuram zaten `r = sqrt(x^2 + y^2 + z^2)` yazabiliyor; ihtiyaç görülürse ayrı karar olur.
- **Karşı örnekten çözüm kurmak.** Noktadaki değerlerden bir kuvvet serisi büyütülebilir, ama her denklem takımında yakınsamaz. Olmayan bir şeyi vaat etmektense sınırı yazdık.
- **Mathematica ya da SymPy ile yoğunluk aramak.** Zorunlu bağımlılık sıfır kalıyor ([ADR-0001](ADR-0001-name-and-license.md)).

## Kapsam dışı ve açık kalanlar (`pending`)

- Alanlar için işlev bağı. Bir ızgaradaki türevi hesaplayan kod yaklaşıktır; ne kadar yaklaştığı bu kararın konusu değil.
- Bileşeni çok olan bir takımda yoğunluk araması büyür. 420'den çok çarpım aynı türdense o tür atlanır ve çıktı bunu söyler.
- Bağımsız bir gözün incelemesi.

## Geri alma

Üç anahtar, operatörler ve üç modül (`vectors`, `jets`, `currents`) kaldırılır. Bunları kullanan kuram dosyaları okunmaz olur; bileşenleriyle yeniden yazılabilirler. Kayıtlar kuram dosyasına bağlı olmadığı için etkilenmez.
