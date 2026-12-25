# ADR-0036: Plan önce var olan kaydı onarır

Durum: Kabul edildi (2026-12-25; 2026-12-23'te önerildi ve uygulandı) · Tarih: 2026-12-23 · Karar sahibi: depo sahibi

Bu karar [ADR-0015](ADR-0015-verification-coverage.md)'in "Boşlukları kapatacak adımlar, ucuzdan pahalıya" listesini genişletir: "boyutu yazılmamış kaydı yeniden kaydet" adımından önce iki adım gelir. ADR-0015'in öteki hükümleri aynen geçerlidir.

## Bağlam

Bulgu, Uncertis'in bütün test takımının kanıt kaydından geldi ([deneme raporu](../adoption/uncertis_full_audit.md)): 9.248 iddia, 9.248 kayıt. `verification plan --policy release` şunu diyordu:

| Planın verdiği adım | Sayı | Gerçekte eksik olan |
|---|---|---|
| Yeni kanıt | 4.304 | Bağımsız test geçmiş ve o senaryoyu kapsıyor. Oracle'ının sınanan kodla ne paylaştığı yazılmamış (`SE4017`) |
| Yeni kanıt | 70 | Test var, araç kurulu olmadığı ya da uzun sürdüğü için atlanmış |
| Yeni kanıt | 4 | Yakınsama testi geçmiş, sayıları bildirilmemiş (`SE4015`) |
| Yeni kanıt | 1 | Fiziksel ölçüm; doğru adım bu |

Planı izleyen biri 4.378 test daha yazardı ve bunların 4.304'ü aynı nedenle yine sayılmazdı. Ayrıca başlık 9.248 adımdan söz ediyordu; bunların 4.868'i boşluğu olmayan iddialar için "sonraki basamak" önerisiydi.

ADR-0015'teki `refresh_stale` adımı aynı dersin ilk örneğidir: o zaman da boşlukların çoğu yeniden koşulacak bayat kayıtlardı ve plan yeni kanıt istiyordu.

## Karar

1. **Nedenin adı.** Denetim, saymadığı kaydın satırına `excluded_by` alanını ekler. Değer sabit bir listeden gelir (`ykn.evidence.audit.EXCLUSIONS`): `artifact`, `study`, `independence`, `range`, `oracle_revision`, `alignment`, `trust`, `withdrawn`, `revoked`, `superseded`. `excluded` alanındaki açıklama metni değişmedi. Kaydın başka eksikleri de varsa adları `excluded_also` alanında durur (23 Aralık 2026'da eklendi). İlk sürüm yalnızca ilk nedeni tutuyordu; ikinci eksik, birincisi giderilip test yeniden koşunca görünüyordu.

2. **`mend_record` adımı.** Eksik türden bir kayıt o senaryoda geçmiş ama sayılmıyorsa plan yeni kanıt istemez; kaydın adını, bütün nedenlerini ve ne yapılacağını verir. Nedenlerden biri bile onarılamıyorsa yeni kanıt istenir. Geri çekilen, yerine yenisi konan ya da geri çekilmiş bir varsayıma dayanan kayıt onarılamaz ve yeni kanıt istenir. Aralık yazdığı için sayılmayan bir testin koştuğu değerler yazılsa bile aralık kapsanmaz; hedef aralıksa yine yeni kanıt istenir.

3. **`run_skipped` adımı.** Eksik türden bir test atlanmışsa plan onu koşulabileceği yerde koşmayı söyler.

4. **Sıra.** Başarısızlığı incele, bayat kaydı yeniden koş, kaydı onar, atlanan testi koş, kapsamı yaz, yeni kanıt üret. Bir senaryo ve bir tür için ilk uyan adım verilir.

5. **Öteki komutlar.** `verification gaps` aynı bilgiyi boşluğun altında yazar. `verification compile` onarılacak ya da atlanmış kayıt için iskelet yazmaz; yapılacak işi ve testin komutunu yorum olarak bırakır.

6. **Çok iddialı projede metin.** Plan 40'tan çok adımda önce eylem başına sayıyı yazar ve sonraki basamak önerilerini ayrı sayar. `evidence audit` her tanı kodundan ilk 20 satırı gösterir, 100'den çok iddiada yalnızca desteklenmeyenleri listeler ve sonda kod başına sayıyı verir. `verification assumptions` 100'den çok iddiada paylaşım bildirenleri yazar. JSON çıktısı ve `--output` dosyası eksiksizdir. Uncertis'te denetim metni `development` altında 18.369 satırdan 166'ya, `release` altında 25.722 satırdan 217'ye indi.

## Reddedilen seçenekler

- **Nedeni açıklama metninden ayıklamak:** metin insan içindir ve değişir.
- **`hand_derivation` oracle'ını beyan istemeden bağımsız saymak:** Uncertis'teki 4.304 kaydın 2.998'i bu türdendir. Elle türetilen değer de sınanan kodla aynı makalenin denklemine ya da aynı programa dayanabilir; beyan bunu söyler. Kuralı gevşetmek sahibin kararıdır.
- **Atlanan testi boşluk saymamak:** koşmayan test bir şey göstermez.

## Kapsam dışı ve açık kalanlar (`pending`)

- Bir testin neden atlandığı koşu dosyasında yazılı değildi; [ADR-0037](ADR-0037-run-manifest.md) ile yazılıyor ve planda görünüyor.

## Geri alma

`excluded_by`, `excluded_also`, `uncounted` ve `skipped` alanları ile iki eylem ekleme niteliğindedir; silinirse plan eski adımlarına döner.

## Doğrulama

[VERIFICATION](../VERIFICATION.md) V-134.
