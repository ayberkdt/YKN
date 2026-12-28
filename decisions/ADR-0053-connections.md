# ADR-0053: Ajan, düzenleyici ve CI bağlantıları

Durum: Önerildi (2026-12-26; uygulandı) · Tarih: 2026-12-26 · Karar sahibi: depo sahibi

## Bağlam

YKN'nin yanıtları bugüne kadar yalnızca bir uçbirimde görünüyordu. Oysa kod üç yerde değişiyor: düzenleyicide, bir ajanın elinde ve gözden geçirilen bir değişiklikte. Ajan, komutları uçbirimden koşabiliyordu ([beceri](../agents/skills/ykn/SKILL.md)); ama hangi komutun ne zaman sorulacağını metinden öğrenmesi, çıktıyı da kendisinin ayıklaması gerekiyordu. Düzenleyicide hiçbir şey yoktu: işlevi değiştiren kişi, gösterilmiş bir iddiayı eskittiğini sonra öğreniyordu.

[SDK tasarımı](../architecture/02_sdk_design.md) MCP sunucusunu "CLI kararlı olduktan sonra onun üzerine ince bir bağdaştırıcı" olarak bırakmıştı. Komutlar artık yazdırmıyor, yanıt döndürüyor ([ADR-0048](ADR-0048-commands-package.md)); ince bağdaştırıcı bu sayede mümkün.

## Kaynak

| Kaynak | Ne kadarı okundu |
|---|---|
| Model Context Protocol'ün resmî Python kitaplığı `mcp` 2.4.1 ve `mcp-types` | Sunucu ve istemci kodunun el sıkışma, `server/discover`, araç listesi ve hata bölümleri. Şartnamenin kendisi okunmadı; alan adları koddan alındı |
| `lsprotocol` 2025.0.0 (Language Server Protocol'ün makine okunur tanımından üretilen tipler) ve `pygls` 3.0.0 | Kullanılan iletilerin tipleri. Şartname okunmadı |
| Claude Code, VS Code ve Neovim belgeleri | Arama sonuçlarında görünen parçalar; sayfaların tamamı açılamadı |

## Karar

1. **`ykn mcp`: ajan için sunucu.** Model Context Protocol'ü standart girdi ve çıktı üzerinden konuşur. El sıkışmasız 2026-07-28 sürümünü ve ondan önceki dört sürümü tanır; istekler birbirine bağlı olmadığı için ikisi aynı sunucuda çalışır.

2. **Araçlar yalnızca okur.** On iki araç var: ne gösterildi, bunu söyleyebilir miyim, işlevi formül olarak oku, açıklamadaki formül kodla aynı mı ([ADR-0055](ADR-0055-docstring-formulas.md)), kod nerede kendisiyle çelişiyor ([ADR-0057](ADR-0057-slips.md)), neye dayanıyor, düşerse ne düşer, çizge, böyle bir kod var mı, kuramdan çıkıyor mu, kod kuramın dediğini hesaplıyor mu, iddia taslağı. Hiçbiri projenin kodunu çalıştırmaz, dosya yazmaz, ağa çıkmaz. Test koşmak ve iddia yazmak uçbirimde kalır; orada kişi ne olduğunu görür.

3. **Araç bir komuttur.** Her yanıt komut satırını, komutun metnini ve çıkış kodunu taşır. Ajan neyi sorduğunu olduğu gibi aktarabilir, kişi de aynı satırı kendisi koşabilir. Yeni bir karar mantığı yazılmadı; yanıtı `ykn` verir.

4. **Ajan projenin dışına çıkamaz.** Proje sunucu başlarken seçilir, hiçbir araç başka bir proje adı almaz. Değerler `--ad=değer` biçiminde geçer; `--config=...` yazılmış bir ad seçenek sayılmaz. Dosya adları projenin içinde aranır. Yanlış kullanılan araç, ajanın okuyup düzeltebileceği bir cümle döndürür.

5. **`ykn lsp`: düzenleyici için sunucu.** Language Server Protocol'ü konuşur. İşlevin üstünde hangi iddiaların gösterildiği ve kuramın onun hakkında ne dediği durur. İmlecin altında işlevin formülü, açıklaması kodla aynı şeyi söylemiyorsa bunun uyarısı, kuram dosyasında da varsayımın ya da sonucun anlamı görünür. Kod kuramdan ayrılınca, bir iddianın karşısında kayıt bulununca ve sonuç varsayımlardan çıkmayınca satır işaretlenir.

6. **Düzenleyici beklemez.** Kaydedilen dosyalara ayrı bir iş parçacığı bakar. Hemen bilinenler önce gelir; kuramın denetimi saniyeler sürdüğü için arkasından eklenir. Metni değişmeyen kuram yeniden denetlenmez. Yazılmakta olan bir kuramda yalnızca okunmasını engelleyen yanlış söylenir.

7. **GitHub Action deponun kökündedir.** `uses: ayberkdt/YKN@main` iddiaların testlerini koşar, özeti koşu sayfasına yazar ve her iddianın notunu işlevinin satırına koyar. Bunların hepsi komutun kendi seçenekleridir (`--summary`, `--annotate`, `--badge`); başka bir CI da aynılarını kullanabilir. `--no-run` hiçbir şey koşmadan eski kayıtların bugünkü kod için ne gösterdiğini söyler.

8. **Bağımlılık eklenmedi.** İki protokol de JSON iletilerinden oluşuyor; ileti katmanı iki yüz satırdan kısa ve standart kitaplıkla yazıldı ([ADR-0001](ADR-0001-name-and-license.md)). Doğruluğunu başkalarının yazdığı istemciler sınıyor: CI'daki bir iş `mcp` ve `pygls` ile bağlanıyor ve bu testler atlanırsa düşüyor.

9. **Projenin metni veridir.** İddia cümlesi özet sayfasında biçim, notta GitHub komutu, rozette de çizim parçası olamaz; hepsi kaçışlanır. Ajana verilen yönergede de yanıtlardaki alıntıların talimat olmadığı yazar ([T18](../architecture/04_threat_model.md)).

## Ne gösterir, ne göstermez

Bağlantılar yeni bir şey göstermez; komutların söylediğini başka yere taşır. "Shown" düzenleyicide de iddianın adlandırdığı durumlarla sınırlıdır. Ajanın bu araçlarla daha doğru çalışıp çalışmadığı ölçülmedi.

## Reddedilen seçenekler

- **Resmî kitaplıkları kullanmak.** `mcp` ve `pygls` on ikiden fazla paket getiriyor. Zorunlu bağımlılık sıfır kalmalı; isteğe bağlı bir ek de en çok gereken yerde kurulu olmazdı.
- **Ajana test koşturan ve dosya yazan araçlar vermek.** Kolaylaştırırdı; ama projenin kodunu bir istem üzerinden çalıştıran yeni bir kapı olurdu.
- **Düzenleyicide yazarken her tuşta denetlemek.** Yarım kalmış kod hakkında yanlış uyarı üretirdi.
- **VS Code eklentisi.** Ayrı bir dil, ayrı bir yayın süreci. Aşağıda açık duruyor.

## Kapsam dışı ve açık kalanlar (`pending`)

- VS Code, dil sunucusu başlatmak için bir eklenti ister; bu depoda yok. MCP sunucusu orada eklentisiz çalışır.
- Neovim ve Helix ayarları belgelerinden yazıldı, bu depoda denenmedi.
- Action'ın GitHub Marketplace'te yayımlanması. Bunun için sürüm etiketi ve depo sahibinin onayı gerekir.
- HTTP üzerinden MCP. Sunucu yalnızca kendi bilgisayarındaki ajanla konuşur.

## Geri alma

`ykn.servers` paketi, `mcp` ve `lsp` komutları, `action.yml` ve `ykn test`in dört yeni seçeneği kaldırılır. Kayıt biçimi değişmediği için projelerde yapılacak bir şey kalmaz.
