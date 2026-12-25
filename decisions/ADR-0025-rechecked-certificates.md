# ADR-0025: Denetimin kesin aritmetikle yeniden denetlediği sertifikalar

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

Sayısal bir sonucun doğruluğu bugüne kadar iki yoldan gösterilebiliyordu: bir testin toleransı ya da dış bir aracın aralığı (`enclosure`). İkincisinde YKN aracın rigorunu yeniden denetleyemez; biçimsel güvence bu yüzden yalnızca bağımsız incelemeyle karşılanır ve kapsamlı profilin `rigor: checked` düzeyi boş duruyordu ([ADR-0021](ADR-0021-scoped-assurance.md)).

Bazı sonuçlar ise kendi kanıtını taşıyabilir: yaklaşık bir ters matris, bir Lyapunov matrisi, doğrusal programın eş çözümü. Böyle bir tanığı denetlemek onu bulmaktan çok daha kolaydır ve kayıttaki sayılar üzerinde sonlu bir hesaptır.

## Kaynaklar ve okunma derecesi

Ayrıntı [literatür notunun](../research/04_literature_2026-12.md) "Yedinci tur" bölümünde; ikisi de bir metin çıkarma aracının aktarımından okundu.

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Rump, "Verification methods: Rigorous results using floating-point arithmetic", Acta Numerica 2010 | Bölüm 1.1, 10.3, 10.8.1; teorem 10.2 (denklem 10.9), lemma 10.13 | `‖I − RA‖ < 1` iken tekillik dışı olma ve hata sınırı; pozitif tanımlılığın Cholesky ile doğrulanması |
| McConnell, Mehlhorn, Näher ve Schweitzer, "Certifying Algorithms" | Bölüm 1, 4, 5.1–5.2, 6 | Tanık, denetleyicinin basitliği ve doğruluğu, doğrusal programlamada eş çözüm |

Aktarımda norm işaretleri bozuktu. Bu yüzden teorem 10.2 dahil her biçimin dayandığı eşitsizlik `ykn.evidence.certificates` modülünün başında iki satırla ayrıca ispatlanır.

## Karar

1. **`certificate` çalışması.** `observe_study("certificate", form=..., ...)` bir sonucu ve tanığını bildirir. Denetim teoremin koşulunu tam sayı aritmetiğiyle hesaplar; yuvarlama yoktur.

   | Biçim | Veri | Gösterdiği |
   |---|---|---|
   | `linear_system` | `matrix`, `rhs`, `solution`, `inverse`, `error_bound` | Matris tekil değildir ve çözüm kesin çözüme `error_bound` kadar yakındır (sonsuz norm) |
   | `positive_definite` | `matrix`, `lower_bound` | Simetrik matrisin bütün özdeğerleri `lower_bound`un üstündedir |
   | `stability` | `matrix`, `lyapunov`, `time`, `rate` | Özdeğerler `−rate`in solundadır (sürekli) ya da `rate` yarıçaplı çemberin içindedir (ayrık) |
   | `eigenvalue` | `matrix`, `value`, `vector`, `error_bound` | Simetrik matrisin verilen değere `error_bound` kadar yakın bir özdeğeri vardır |
   | `linear_program` | `cost`, `matrix`, `rhs`, `solution`, `dual`, `gap` | Çözüm uygundur ve amaç değeri en iyiye `gap` kadar yakındır |

   Hüküm `values["shows"]` alanında cümle olarak yazılır. Koşul sağlanmıyorsa sonuç yanlış demek değildir: verilen tanık onu göstermez (`not_verified`).

2. **Sayıların anlamı.** Bir sayı, yazılı ondalığa en yakın binary64 değeridir; testin verdiği kayan noktalı sayı budur. Tam sayılar ve `"1/3"` biçimindeki kesirler kesindir. Sınırlar yuvarlanmadan karşılaştırılır, rapora yukarı yuvarlanarak yazılır.

3. **Kapsam.** Sertifika kendi sayıları hakkında bir teoremdir. Kapsamı aralık yazan bir kayıt sertifikaya dayanamaz: eklenti testi durdurur, denetim çalışmayı `invalid` sayar.

4. **Biçimsel güvence.** Doğrulanmış sertifika taşıyan kayıt, bağımsız incelenmiş kayıtla birlikte karar verir ve boyutun `rigor` değeri `checked` olur. İddia hedef kapsam yazmıyorsa tek örneklerin sertifikaları boyutu en çok `partial` yapar (yeni not kuralı SA106); bir sistemin çözümü, çözücünün her girdide doğru olduğunu göstermez. SA007 değiştiği için politika adı `scoped-assurance/2` oldu; sertifika taşımayan iddiaların kararları aynıdır, özetleri değişir.

5. **Sınırlar.** Mertebe en çok 64. Girdilerin büyüklükleri tam sayı elemesini saniyelerin ötesine taşıyacak kadar dağılıyorsa çalışma `invalid` olur.

## Reddedilen seçenekler

- **Doğrusal sistemi denetimde kesin çözmek:** tanık gerekmezdi, ama denetleyici çözücüye dönüşür ve büyürdü. Tanıkla denetim iki çarpım ve bir karşılaştırmadır.
- **Kayan noktalı aralık aritmetiği:** daha hızlıdır, yönlü yuvarlama ister ve standart kütüphanede yoktur. Mertebe 64'te kesin hesap bir saniyenin altında kaldı.
- **Polinom kökü ve genel doğrusal olmayan denklem (Krawczyk) biçimleri:** ikincisi türev aralığı, yani çalıştırılacak kod ister; denetim proje kodu çalıştırmaz.

## Kapsam dışı ve açık kalanlar (`pending`)

- Sertifikanın gösterdiği cümle ile iddianın önermesi arasındaki bağ testin yazarının sorumluluğudur. `shows` alanı incelemeyi kolaylaştırır, yerine geçmez.
- Aralıklı veri (`A` ve `b` belirsizken), seyrek ve büyük sistemler, simetrik olmayan özdeğer sorunları.
- `ykn.evidence.certificates` modülünün doğruluğu testlerle sınandı, Lean'de ispatlanmadı.

## Geri alma

Çalışma türü ve SA106 eklemedir. Geri alınırsa politika adı `scoped-assurance/1`e döner.

## Sonuçlar

- Yeni bağımlılık ve şema değişikliği yoktur.
- Kanıt: `tests/unit/test_certificates.py`. Karşılaştırmalar testte ayrı yazılmış yöntemlerle yapıldı: Cramer kuralı ve Leibniz determinantı kesirlerle, 2×2 özdeğerler kapalı biçimde, elle çözülmüş bir doğrusal program. Kayan noktalı Cholesky'nin tanımlı saydığı, kesin determinantı negatif olan bir matris reddedilir.
