# Sözlük

Belgelerde her kavram için tek terim kullanılır. Alan adları, enum değerleri ve kimlikler İngilizcedir ve çevrilmez; tam listesi [veri modelindedir](architecture/03_data_model.md).

| Terim | İngilizce | Tanım |
|---|---|---|
| Açıklama | docstring | İşlevin ilk satırlarındaki metin; içindeki formül koda sorulabilir (`ykn docs`), ama bağımsız bir tanık değildir |
| Akı | flux | Bir yoğunluğun birim zamanda nereye aktığı; `ykn theory constant` alanlarda yoğunlukla birlikte yazar |
| Aksiyom | axiom | Bellekte türetilmeden kabul edilen not; dayanağı `basis` alanıdır |
| Alan | field | Yere ve zamana bağlı büyüklük; kuram dosyasında `field = true` |
| Altın veri | golden data | Testte beklenen çıktı olarak saklanan veri |
| Atıf bağlantısı | citation link | Bir yöntemi bir kaynağın belirli konumuna bağlayan kayıt |
| Baş | head | Kanıt günlüğünün son kontrol noktasının özeti; kendisinden önceki her şeyi sabitler |
| Bayat | stale | Konu sürümü sorulan sürümle uyuşmayan kanıt |
| Bileşim | composition | Bileşen iddialarının garantilerinden bütünün iddiasını çıkaran, kesin aritmetikle denetlenen belge |
| Bir anda tutan varsayım | momentary assumption | Yalnızca tek bir an için geçerli koşul; değişim hızı kullanılmaz (`momentary = true`) |
| Boşluk | gap | Bir notta gösterilmemiş adım; üzerine kurulan her nota taşınır |
| Bütünleştirme kipi | integration mode | Bir kütüphanenin SDK'ya bağlanma biçimi: M0, M1, M2 |
| Dayanak | uses | Bir notun sürümüyle andığı başka not |
| Dayanak izi | footprint | Bir notun nihayetinde dayandığı aksiyom, gözlem, kaynak ve boşluklar |
| Deneme | attempt | Bir hedefe yönelik girişimin ve sonucunun kaydı |
| Destek | support | Bir iddianın kanıt gereksiniminin karşılanma durumu; türetilir |
| Doğrulama | verification | Denklemin doğru uygulandığının ve hesabın sayısal hatasının gösterilmesi |
| Formül çalışması | formula study | Bir aralığın tamamı için: işlevin verilen formülü hesapladığı türetilir, yuvarlama hatası sınırlanır (`prove_formula`) |
| Geçerleme | validation | Modelin amaçlanan gerçek dünya kullanımıyla uyumunun ölçülmesi |
| Genişletilmiş belirsizlik | expanded uncertainty | Standart belirsizliğin genişletme katsayısıyla çarpımı; model hatası aralığının yarı genişliği |
| Genişletme katsayısı | coverage factor | İstenen güvenilirlik düzeyi ve hata dağılımı için standart belirsizliğin çarpanı (`k`) |
| Güven düzeyi | trust | Kanıt kaydını kimin ürettiği: elle, CI ya da bağımsız inceleyici |
| Güvenilirlik düzeyi | level of confidence | Bir aralığın ya da sınırın tutma olasılığı (`confidence`); kaydı kimin ürettiğini söyleyen güven düzeyinden ayrıdır |
| Güvence vakası | assurance case | Bir iddianın gerekçesi, varsayımları ve karşısındaki şüpheler; denetim raporundan üretilir |
| İddia | claim | Bir yöntem, uygulama ya da çıktı hakkında kapsamı belirli önerme |
| İlgi niceliği | quantity of interest (QoI) | Hata sınırının hedeflediği çıktı |
| Kanıt | evidence | Tek bir denetimin sürüm ve kapsamla kaydedilmiş sonucu |
| Kanıt gereksinimi | evidence requirement | Bir iddianın desteklenmesi için gereken kanıt türlerinin ifadesi |
| Kapı (faz) | gate | Bir fazın kapanma koşulu |
| Kapı (yöntem) | port | Bir yöntemin anlamsal tipli girdisi ya da çıktısı |
| Kapsam | scope | Kanıtın ya da isteğin geçerli olduğu boyut–kısıt eşlemesi |
| Kapsama (aralık) | enclosure | Değerin içinde kaldığı kanıtlanmış küme |
| Karşı örnek | counterexample | Varsayımların tuttuğu, sonucun tutmadığı sayılar; ya da iki formülün ayrıldığı girdi |
| Katalog | catalog | Bir deponun yöntem, bağlantı ve uygulama kayıtlarının statik dizini |
| Konum | locator | Kaynak içindeki yer: denklem numarası, bölüm, sayfa |
| Kontrol noktası | checkpoint | Kanıt günlüğündeki olayları özetleriyle listeleyen ve bir öncekini adlandıran dosya |
| Koşul | condition | Yöntemin uygulanabilirliği için gereken ön koşul ya da varsayım |
| Kısmi okuma | reading in part | Okunamayan çağrıyı « » içinde adıyla bırakıp işlevin gerisini okuma; söylenen, o çağrı ne verirse versin geçerlidir |
| Kuram | theory | Büyüklükleri, adı olan varsayımları ve onlardan çıkması beklenen sonuçları tutan dosya |
| Muafiyet | exemption | Public bir simgenin bilimsel hesap yapmadığının gerekçeli beyanı |
| Not | note | Belleğin tek bildirimi: kimlik, tür, sürüm, ifade, dayanaklar |
| Okuma | reading | İşlevin kaynağından, çalıştırmadan, hesapladığı formülü ve işlem listesini çıkarma (`ykn read`) |
| Oracle | oracle | Testte beklenen değerin bağımsız kaynağı |
| Önsel olasılık | prior probability | Veri görülmeden önce bir modele verilen olasılık |
| Sertifika | certificate | Bir sınırın bağımsız denetleyiciyle doğrulanabilir kaydı |
| Shim | shim | Projeye kopyalanan, yalnızca üstveri iliştiren tek dosyalık dekoratör modülü |
| Sonsal olasılık | posterior probability | Verinin değiştirdiği olasılık; önsel olasılığa ve veriye bağlıdır |
| Soy | lineage | Belirli bir çıktının bağlı olduğu işlem ve kaynaklar |
| Sözleşme | contract | Yöntemin işlem, kapı, koşul ve iddia bildirimi (`MethodSpec`) |
| Sürçme | slip | Kodun kendisiyle çeliştiği yer, örneğin kopyalanan satırda değişmemiş bir ad; `ykn slips` onu soru olarak yazar |
| Test iskeleti | test skeleton | Bir kanıt boşluğu için üretilen, kişinin doldurmadığı yerleri `...` olan ve o zamana kadar atlanan test |
| Şüphe | doubt | Kayıtlar geçerken iddianın neden yanlış olabileceğini söyleyen kayıtlı itiraz |
| Tanı | diagnostic | `SE` kodlu, makinece okunur bulgu |
| Türetim | derivation | Sonucu varsayımların katlarının toplamı olarak yazan ve iki yanı açılarak denetlenen özdeşlik |
| Uygulama | implementation | Bir yöntemin belirli arka uçtaki kodu; özetle kimliklenir |
| Uygulanabilirlik | applicability | Kanıtın sorulan sürüm ve kapsam için geçerli olup olmadığı |
| Üstveri | metadata | Kodun yanında taşınan bildirim |
| Varsayım türü | basis | Bir varsayımın neden yapıldığı: yasa, idealleştirme, incelenen durum, ölçüm, hipotez, atılan terim, tanım, matematik |
| Vektör | vector | Bileşenleri tek adla yazılan büyüklük; kuram dosyasında `vector = true`, üç bileşen |
| Yapısal durum | standing | Dayanak zincirinin durumu: `grounded`, `incomplete`, `stale`; türetilir |
| Yan bildirim | sidecar manifest | Kodu değiştirmeden yöntemi bildiren ayrı JSON dosyası |
| Yöntem | method | `method_id` ile adlandırılan kavramsal matematiksel işlem |
| Yuvarlama hatası | rounding error | Kayan noktalı sonucun, aynı formülün gerçek sayılarla verdiği sonuçtan farkı |
| Zincir | chain | Varsayımdan formüle, işleve, kayda ve iddiaya giden halkalar; `ykn why` ve `ykn impact` izler |

Kısaltmalar: **SSS** Scientific Software Standard; **ADR** mimari karar kaydı; **RFC** yöntem önerisi; **V&V** doğrulama ve geçerleme; **MVP** en küçük kullanılabilir ürün (P0–P3); **RAG** getirme destekli üretim.
