# Bilimsel vakalar ve kabul testleri

Dört vaka, SDK'nın gerçek yöntemler üzerinde ne göstermesi gerektiğini somutlaştırır. A ve B ile başlanır; C ve D, SDK kararlı olduktan sonra eklenir. Vakalardaki fizik bilinen fiziktir; yeni sonuç iddia edilmez. Hedef kütüphanelerdeki gerçek yöntem adları ve iddiaları, açıklama eklenmeden önce depoda incelenir.

## Her vakanın ortak kabul listesi

1. Kaynak eşlemesi incelenmiş ve konumu kayıtlı
2. Sürümlü yöntem sözleşmesi
3. En az bir bağımsız oracle
4. Bilinmeyenleri açıkça `unknown` olan varsayımlar
5. İki çıktı ve her birinin soy kapsamı
6. Beklenen etkisi önceden yazılmış bir değişiklik olayı
7. Önce ve sonra test, başarım ve denetim sonuçları
8. Bir ajan görevi

Başarısız olan fiziksel vaka başarısız olarak raporlanır. Taşınabilirliği değerlendirmek için bakımcıya ait olmayan bir dış paket de eklenir.

## Vaka A: Uncertis, kovaryans ve yönlü kübatür

**Soru.** Gauss dağılımlı Kartezyen yörünge durumunun dönüştürülmüş momentleri için, pozitif ağırlıklı ve belirli boyutta bir yöntem seçmek.

**Sözleşme.** Girdi dağılımı, sonlu kovaryans, pozitif yarı tanımlılık, pozitif ağırlıklar, kesinlik iddiası ve tanım kümesi, dönüşümün düzgünlüğü, çıktının anlamı.

**Oracle.** Doğrusal dönüşüm için `A P Aᵀ` ve bağımsız analitik başvuru; doğrusal olmayan dönüşüm için örnekleme güven aralığıyla Monte Carlo; küçük problemlerde yüksek duyarlıklı ya da belirlenimci başvuru.

**Ayrımlar.** Doğrusal olmayan dönüşümde momentler, çıktının tam dağılımına ya da Gauss çarpışma olasılığına eşitlenmez. Kanıt, kesin moment kuralını keyfî doğrusal olmayan dönüşümün doğruluğundan ayırır. Sertifikalı doğrusal olmayan hata sınırı yalnızca geçerli yerel kapsama varsa verilir.

**Ajan görevleri.** Kural seçmek; çerçeve uyuşmazlığını saptamak; kovaryansı ve hedef momenti sormak; yinelemeden kaçınmak. **Eklenen hatalar.** Devriğin yer değiştirmesi, yanlış etiketlenmiş derece, geçersiz kovaryans. **Çıktılar.** Ortalama, kovaryans, ilgi niceliği; köken kapı başına.

## Vaka B: Kozmos, FLRW ve jeodezikler

**Sözleşme.** FLRW modelinin varsayımları: homojenlik ve izotropi, eğrilik, bileşenler, durum denklemi, birimler. Örnek: sabit `w` için yoğunluk yasası `ρ(a) = ρ₀ a^(−3(1+w))`, `a > 0`, bileşen ayrı korunuyor. Kaynak konumu kaynak inceleyici tarafından doğrulanır.

**Testler.** `w = −1` için sabit yoğunluk, `w = 0` için madde, `w = 1/3` için ışınım; bağımsız türev ya da analitik hesap; birim ve tanım kümesi.

**Jeodezikler.** Metrik işareti ve çerçeve, başlangıç koşulları, koordinat tekilliği, korunum denetimleri. Değişmezin korunması yörüngenin doğruluğu için yeterli değildir.

**İki çıktı.** Analitik başlangıç yoğunluğu ve sayısal genişleme yaşı. Tümlev kaynağı, başlangıç yoğunluğunun soyundan yalnızca bağımlılık yoksa çıkarılır. Yaş tümlevi için bağımsız yüksek duyarlıklı hesap ve yakınsama çalışması; sertifikalı tümlev sınırı sonraki iştir. Lean önermesi ve denetlenmiş ispat isteğe bağlıdır; köprü kurulmadan Python'un doğrulandığı iddia edilmez.

## Vaka C: RPL, lüle başarımı

**Sözleşme.** İdeal izentropik gaz modeli ile dengeli ya da donmuş kimya ayrımı; sabit `γ` varsayımı açık; alan–Mach kökünün dalı (ses altı ya da ses üstü); basınç birimleri ve yanma odası koşulları.

**Oracle.** İdeal kapalı biçim; lisans ve erişim izin veriyorsa bağımsız CEA ya da başvuru araçları. Deneysel itki ve özgül itki geçerlemesi yalnızca bağımsız, belgeli, ölçüm belirsizliği ve çalışma aralığı bilinen veriyle yapılır.

**Değişiklik olayı.** Bir bağıntıdaki kaynak güncellemesi; itki çıktısına ve ısı transferi çıktısına etkisi ayrı izlenir. **Eklenen hatalar.** Gösterge ve mutlak basınç, sıcaklık birimi, yanlış kök dalı, uyuşmayan termokimya.

Özgül itki için hedef sınırı yalnızca model ve sayısal sınırlar gerekçelendirilmişse verilir; ampirik uyumsuzluk deterministik güvence olamaz. Gerçek dünya emniyet nitelendirmesi iddia edilmez.

## Vaka D: Toporlogy, mekanik

**Sözleşme.** Önce küçük gerinimli doğrusal elastisite: izotropik malzeme, `E > 0`, `−1 < ν < 0.5`, birimler ve gerinim kuralı, düzlem gerilme ile düzlem gerinim ayrımı, simetrik pozitif tanımlılık koşulları. Doğrusal olmayan malzemeler sonraya kalır.

**Oracle.** Analitik tek eksenli durum, üretilmiş çözüm, bağımsız sonlu eleman başvurusu, ağ yakınsaması.

**İki çıktı.** Yerel bünye gerilmesi ve küresel yer değiştirme. Ağ çözücüsü ikincisini ve ondan türetilen gerilmeleri etkiler; girdileri sabitse yalnızca malzemeye dayanan yerel hesap ondan bağımsızdır.

**Eklenen hatalar.** Mühendislik kayması ile tensör kayması, yanlış düzlem kipi, hatalı sınır koşulları, bayat ağ kanıtı. Ayrıklaştırma, çözücü ve model hatası ayrı tutulur; geçerleme yalnızca deneysel tanım kümesi içindir.
