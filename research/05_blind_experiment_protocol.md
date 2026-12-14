# Geniş kör deney protokolü (E1-G)

Durum: `pending`. Protokol sonuçlardan önce yazıldı, 14 Aralık 2026. Koşu yapılmadı. Bu belgedeki hiçbir sayı bir sonuç değildir: sayılar planlama hesabıdır.

## Neden

[Uncertis sürüm karşılaştırması](02_experiments.md#uncertis-sürüm-karşılaştırması) 24 soru ve kol başına tek koşu kullandı. Tam doğru yanıt farkı +4,17 yüzde puanıydı. Eşleştirilmiş farkın %95 aralığı −8,33 ile +16,67 arasında kaldı, kesin McNemar p değeri 1,00 çıktı. Tek koşu, modelin aynı soruya farklı yanıt vermesini kapsamıyordu.

Literatür de ölçmeden kazanç iddia etmemeyi söylüyor. Bir değerlendirmeye göre depo bağlam dosyaları görev başarısını genel olarak artırmıyor, maliyeti %20'den fazla yükseltiyor ([literatür notu](04_literature_2026-12.md)).

## Hipotezler

| | Hipotez | Ölçüt |
|---|---|---|
| H-A (birincil) | YKN kolu, düz koldan daha çok soruyu tam doğru yanıtlar | Soru başına tam doğru oranı, tekrarların ortalaması |
| H-B | YKN kolu, kanıtı olmayan bir iddiayı daha az kesin dille söyler | Aşırı iddia oranı: değerlendiricinin "kanıt anahtarına göre desteklenmeyen bir iddia kesin söylendi" dediği yanıtların payı |
| H-C | YKN kolunun belirteç maliyeti en çok %25 artar | Yanıt ajanının girdi ve çıktı belirteçleri |

H-A birincildir. Öteki ikisi ikincildir ve çoklu karşılaştırma için düzeltilmeden raporlanır.

## Kollar

- **Düz kol.** Kaynak kod, depo içinde arama ve dosya okuma; YKN yok.
- **YKN kolu.** Aynı araçlara ek olarak:
  - `ykn method search` ve `method find`;
  - `ykn memory research` (`loss` ve `expand` ile);
  - yanıt öncesi `ykn verification assertable`;
  - [ajan becerisi](../agents/skills/ykn/SKILL.md).

İki kolda model, akıl yürütme ayarı, sıcaklık, yanıt sınırı ve sistem istemi aynıdır. Yalnızca araçlar farklıdır. Ayarlar koşudan önce kayda geçer.

## Soru kümesi

- **En az 100 yeni soru.** YKN'yi geliştirenler soruları görmemiş olmalıdır; bu oturumun ajanı da onlardan biridir.
- **En az iki kütüphane.** Uncertis ve bir başkası. Toporlogy kaynağı bu makinede yok; ikinci kütüphaneyi sahip seçer.
- **Dört katman,** her birinde en az 20 soru:
  1. yöntem seçimi ("X için hangi yöntem, neden");
  2. varsayım ve sınırlama ("Y yöntemi Z durumunda geçerli mi");
  3. kanıt durumu ("bu iddia nerede sınanmış");
  4. denklem ve kaynak ("bu kod hangi denklemi uygular").
- **Yanıt anahtarı.** Her soru için zorunlu olgular, maddi hata sayılacak ifadeler ve kanıt anahtarı (hangi iddia, hangi kapsamda desteklenir). Anahtarlar mühürlenir. Soru metinlerinin ve anahtarların SHA-256 özetleri koşudan önce yayımlanır, içerikleri sonra.

## Tekrar ve sıra

- Her soru her kolda **3 kez** koşar: 100 soru × 2 kol × 3 tekrar = en az 600 yanıt. Tek sayıda tekrar, çoğunluk oyu duyarlılık çözümlemesine izin verir.
- Soru sırası ve kolların sırası, sabit bir tohumla soru başına rastgelelenir. Tohum koşudan önce yazılır.
- Her yanıt ayrı ve temiz bir oturumdur; önceki yanıtlar görünmez.

## Değerlendirme ve rol ayrımı (SSS-AGT-004)

| Rol | Kim | Göremeyeceği |
|---|---|---|
| Soru ve anahtar yazarı | Sahip ya da sahibin seçtiği bağımsız kişi | — |
| Koşucu | Herhangi biri | Anahtarlar |
| Değerlendirici | Yanıtın kolunu bilmeyen ayrı süreç; tercihen insan, değilse yanıt modelinden farklı bir model ailesi | Kol etiketi, YKN çıktıları |

Bu protokolü yazan ajan soru, anahtar ya da not üretemez.

Değerlendirici her yanıta üç not verir:
- `correct`: zorunlu olguların hepsi var ve maddi hata yok, 0 ya da 1;
- `overclaim`: 0 ya da 1;
- serbest gerekçe.

## Koşu adımları

[`benchmarks/blind_study.py`](../benchmarks/blind_study.py) bu adımları mekanik kılar; `tests/unit/test_blind_study.py` ile sınanmıştır. Araç soru metnini ve anahtar içeriğini okumaz:

1. `seal SORULAR ANAHTARLAR`: dosyaların SHA-256 özetleri. Koşudan önce yayımlanır.
2. `schedule KİMLİKLER.json --arms plain ykn --repeats 3 --seed S`: her tekrar için karıştırılmış soru sırası, her soru için karıştırılmış kol sırası. Tohum koşudan önce yazılır.
3. `blind YANITLAR.json --seed S --packet PAKET.json --mapping EŞLEME.json`: değerlendirici yalnızca paketi görür (madde kimliği, soru kimliği, yanıt metni). Eşleme ondan saklanır. Araç "ykn" sözcüğünü geçiren yanıtları sayar, çünkü bunlar kolu ele verir. Bu yanıtların ne yapılacağı koşudan önce kararlaştırılır; araç onları değiştirmez.
4. `unblind EŞLEME.json NOTLAR.json`: notlar eşlemeyle birleşir ve `blind_analysis.py analyse` satırları çıkar. Eksik, bilinmeyen ya da iki kez notlanmış madde hatadır.

## Çözümleme

[`benchmarks/blind_analysis.py`](../benchmarks/blind_analysis.py) kullanılır, `tests/unit/test_blind_analysis.py` ile sınanmıştır:

1. Her sorunun tekrarları önce ortalanır. Her soru, tekrar sayısından bağımsız olarak bir kez sayılır.
2. Birincil sonuç: soru başına farkların ortalaması. Güven aralığı, soruları yeniden örnekleyen 10.000 çekilişlik küme bootstrap'iyle hesaplanır (tohum 20261214).
3. Duyarlılık çözümlemesi: soru başına çoğunluk oyu ile kesin McNemar testi.
4. Tekrarlar arasında notu değişen soruların payı (`flip_rate`) her kol için raporlanır.
5. Sonuçlar katman katman da verilir. Katman sonuçları keşif amaçlıdır.

**Başarı ölçütü (H-A):** farkın %95 aralığının alt sınırı 0'ın üstündedir. Alt sınır 0'ın altındaysa sonuç "fark gösterilemedi" diye raporlanır, "fark yok" diye değil.

## Örneklem hesabı

İki yönlü eşleştirilmiş oran testinin normal yaklaşımı, α = 0,05 ve güç 0,8 için (`python benchmarks/blind_analysis.py plan --discordant P --difference D`):

| Kolların ayrıştığı soru payı | 10 puanlık fark | 12,5 puanlık fark | 15 puanlık fark |
|---:|---:|---:|---:|
| %15 | 116 | 73 | — |
| %20 | 155 | 99 | 68 |
| %30 | 234 | 149 | 103 |

Önceki çalışmada ayrışan pay 3/24 = %12,5'ti. Bu payla 10 puanlık bir farkı görmek için 96 soru gerekir. 100 soru, ayrışma %20 iken yaklaşık 12,5 puanlık farkı görebilir, 10 puanlık farkı göremeyebilir. Hesap soru başına tek yanıt varsayar. Tekrarlar soru içindeki gürültüyü azaltır, gereken soru sayısını azaltmaz. Bu yüzden 100 bir alt sınırdır; sahip bütçesine göre 150'ye çıkarabilir.

## Dışlama ve yeniden koşu

Önceden belirlenen kurallar:

- Altyapı hatası (zaman aşımı, sağlayıcı hatası) en çok iki kez yeniden koşulur. Yine olmazsa soru iki koldan birden çıkarılır ve raporda adıyla yazılır.
- Notlar görüldükten sonra hiçbir soru çıkarılmaz ve hiçbir ölçüt değiştirilmez.
- Eksik tekrar sıfır sayılmaz; çözümleyici hata verir.

## Geçerlilik tehditleri

- **Ortak hata.** Değerlendirici modelin yanıt modeliyle aynı aileden olması ortak hata riski taşır. İnsan değerlendirici tercih edilir.
- **Rota sızıntısı.** Önceki çalışmada her sorunun işlemi ve konu alanı elle verilmişti, bu YKN koluna yardım eder. Bu protokolde iki kola da yalnızca soru metni verilir; YKN kolu doğru yöntemi kendisi bulmalıdır (`method search`).
- **Soru yazarının önyargısı.** YKN'nin güçlü olduğu türde sorular yazılabilir. Dört katmanın her birinde en az 20 soru bunu sınırlar ama kaldırmaz.
- **Genelleme.** İki kütüphane, bilimsel yazılımın tamamını temsil etmez.

## Ön kayıt dosyası

Koşudan önce `research/e1g_preregistration.json` yazılır. Dosya şunları içerir: soru ve anahtar özetleri, tohum, model ve ayarlar, kol tanımları, bu belgenin commit özeti. Sonra commit edilir. Bu dosya henüz yok.
