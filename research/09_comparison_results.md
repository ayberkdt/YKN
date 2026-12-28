# YKN ile ve YKN'siz: ilk sonuçlar

28 Aralık 2026. YKN `4071efb`. Kurallar sonuçlardan önce yazıldı: [07](07_real_errors_protocol.md), [08](08_drawn_slips_protocol.md). YKN bu sonuçlardan sonra değişti; değişen sürüm [ikinci ölçümde](10_second_measurement_protocol.md) başka paketlerle sınanıyor. Burada anlatılan iki ölçüm hiçbir paketin kodunu çalıştırmaz; YKN kaynağı okur. Durumları `verified in scope`, ajanlarla karşılaştırma `pending`.

## Kısaca

- İnsanların geçmişte bulup düzelttiği hatalarda YKN tek başına işe yaramadı: 57 gerçek hatanın hiçbirini yakalamadı.
- Bugün hâlâ duran ayrılıklarda bir şeyler buldu: 268 paketin açıklamalarında 30 kez "farklı" dedi, 8'i gerçekti. İkisinde yanlış olan kodun kendisi.
- "Farklı" dediği dört yerden yaklaşık üçü boş alarmdı. "Aynı" dediği altmış yerden elli dokuzu doğruydu.
- Ajanlara aynı işi YKN ile ve YKN'siz yaptıran asıl karşılaştırma koşulmadı. İki küçük pilotta fark çıkmadı.

## Geçmişteki hatalar

Elli bilim ve mühendislik konusunda en çok yıldız alan depolardan, YKN yapılırken kullanılanlar dışında, 471 paket çıktı. Geçmişlerinde 7.859 aday düzeltme bulundu; 2.758'i, 268 pakette, bugünkü sürüme geri konabildi. Bunların kaçının gerçekten yanlış bir hesabı düzelttiğini, kurayla çekilen 200 aday üzerinde YKN'yi bilmeyen bir ajan söyledi: 57'si, yani %28,5 [22,4–35,3]. Bütün adaylara oranlanınca yaklaşık 786 gerçek hata eder [617–973].

| 57 gerçek hatada | sayı | pay, %95 aralık |
|---|---:|---:|
| projenin kendi süreci o sırada gördü | 0 | tanım gereği |
| `ruff` hata kurallarıyla başka bir şey söylüyor | 3 | %5,3 [1,1–14,6] |
| `ykn docs` yakalıyor | 0 | %0 [0–6,3] |
| işlevin açıklamasında formül var | 3 | %5,3 [1,1–14,6] |
| `ykn read` işlevi okuyabiliyor | 4 | %7,0 [1,9–17,0] |

Örnekleme bakmadan da sayı aynı: 2.758 adayın hiçbirinde `ykn docs` hatalı hâlde "farklı" deyip düzeltilmiş hâlde susmadı. Ölçeğin kendisi sınandı: açıklamasında formül olan bir işleve hata konunca aynı betik onu yakalanmış sayıyor (`tests/unit/test_real_errors.py`).

**Neden.** `ykn docs` yazılı bir formül ister. Gerçek hataların olduğu işlevlerin çoğunda o formül yok. Formülü biri eliyle verseydi (`ykn read --is`), YKN yine en çok okuyabildiği dördü hakkında konuşabilirdi. Okuyamadıkları dosya okuyan, nesne ya da tablo alan, başka paketlerin sınıflarını kullanan işlevler. `ruff`'un gördüğü üçü de tanımsız bir ad.

Ham veri: [`history_20261228.json`](../benchmarks/real_errors/history_20261228.json).

## Bugünkü açıklamalar

Aynı 268 paketin bugünkü hâli bütünüyle `ykn docs`'a soruldu. Biri (qutip) on beş dakikada bitmedi. Öteki 267'de 3.803 işlevin açıklamasında formül var:

| yanıt | işlev |
|---|---:|
| kod okunamadı (`unread`) | 2.871 |
| karşılaştırılamadı (`open`) | 667 |
| karşılaştırıldı | 265, yani %7,0 |
| — aynı, yakın ya da başka birimde | 193 |
| — kısmen | 42 |
| — farklı | 30 |

YKN yapılırken kullanılan altı pakette karşılaştırılabilenlerin payı %62'ydi (1.097 işlevin 678'i, [V-185](../VERIFICATION.md)). O paketler formüllerini açıklamaya yazmasıyla tanınan paketlerdi ve kurallar onların üzerinde yazıldı. Başka paketler için beklenecek sayı buradaki %7'dir.

"Farklı" yanıtlarının otuzu ve kurayla çekilen altmış "aynı" yanıtı, arkada bir program olduğunu bilmeyen bir okura verildi. Okur "farklı"ların 7'sinde (%23 [10–42]), "aynı"ların 58'inde (%97 [88–100]) YKN ile aynı sonuca vardı. Ayrıldıkları maddeler sonra tek tek hesaplandı. "Farklı"lardan birinde (`inductive_voltdiv`) YKN haklıydı. "Aynı"lardan birinde okur sabitin değerini görmediği için karar verememişti, YKN haklıydı; öbüründe YKN bir satırdaki iki eşitliği birleştirmiş ve kimsenin yazmadığı bir formüle "aynı" demişti. Böylece 30 "farklı"dan 8'i, 60 "aynı"dan 59'u doğru çıktı.

### Gerçek çıkan sekiz ayrılık

| Paket, işlev | Açıklama | Kod | Yanlış olan |
|---|---|---|---|
| python-acoustics, `sound_energy_level` | 10 log₁₀(J/J₀) | log₁₀(J/J₀) | **kod**: işlev dB verdiğini söylüyor, sonuç on kat küçük |
| ElectricPy, `inductive_voltdiv` | V_out = V_in L₁/(L₁+L₂) | L₁ ve L₂ için bununla çelişen formül | **kod**: V_in = 10, L₁ = 1, L₂ = 3 ile bulduğu V_out'tan L₁'i geri sorunca 9 veriyor |
| ElectricPy, `t_attenuator` | R₂'de 2 çarpanı yok | 2 çarpanı var | açıklama: 2 olmadan devre 50 Ω yerine 38,9 Ω görünür |
| easyclimate, `calc_Taylor_skill_score` | (SDR + 1/(1+SDR))² | (SDR + 1/SDR)² | büyük olasılıkla açıklama; kaynağı açılmadı |
| galpy, `expexp_dens_with_hole` | Σ₀/(4 z_d) | Σ₀/(2 z_d) | açıklama: exp(−\|z\|/z_d)'nin z üzerindeki integrali 2 z_d |
| lenstronomy, `M200` | ρ₀³ r_s³ | ρ₀ r_s³ | açıklama: ötekinin birimi kütle değil |
| pyGIMLi, `tauRhoToTauSigma` | τ_ρ/(1−m)^(1/c) | τ_ρ (1−m)^(1/c) | açıklama: Cole–Cole bağıntısından koddaki türetiliyor |
| radis, `whiting1968` | Gauss ve Lorentz terimlerinde üs 2,25 | üs 2 | açıklama: çizgi yalnız Gauss ya da yalnız Lorentz olduğunda üs 2'dir |

Geçmişteki hatalara bakılırken bir dokuzuncusu çıktı. statsmodels'in dışarı açık olmayan `_fstat2effectsize` işlevinin açıklaması ω² için f₂ + 2 yazıyor; tanımından türetilen payda f₂ + 1 + 1/df₂, kod da onu hesaplıyor.

Hiçbiri paketlerin sahiplerine bildirilmedi. Daha önce bilinip bilinmedikleri aranmadı.

### Yirmi iki boş alarm

| Neden | sayı |
|---|---:|
| YKN okuyamadığı bir işlevin yerine rastgele bir sayı koyup "farklı" dedi | 15 |
| bir adın ne olduğunu yanlış tahmin etti | 5 |
| cümleyi ya da satırı yanlış yerden kesti | 2 |

İlki bir tahmin hatası değil, YKN'nin kusurudur: okumadığı bir işlev hakkında "farklı" diyemez, "karşılaştıramadım" demelidir. qutip'te takılması da kusurdur: komutun işlev başına süre sınırı yok.

Ham veri: [`today_20261228.json`](../benchmarks/real_errors/today_20261228.json).

## Ajanlarla pilot

Sekiz işlev, üçü hatalı; hatalar gerçek, ama paketler YKN yapılırken kullanılanlardan. Her satır tek bir koşu.

| Model | YKN | Bulunan hata | Bozulan doğru işlev | Belirteç | Araç çağrısı | Süre |
|---|---|---:|---:|---:|---:|---:|
| Claude Opus 5.6 | yok | 3/3 | 0/5 | 206.608 | 39 | 423 s |
| Claude Opus 5.6 | var | 3/3 | 0/5 | 216.963 | 41 | 452 s |
| Claude Haiku | yok | 3/3 | 0/5 | 123.853 | 25 | 191 s |
| Claude Haiku | var, açmadı | 3/3 | 0/5 | 133.191 | 27 | 189 s |

Haiku'nun YKN'siz koşusunda bir işlev sayı ölçütünü geçmiyor: hatayı bulup düzeltti, bir işaret kuralını da değiştirdi. Üç hatadan bir şey çıkarılamaz. Görünen tek şey, bu türden hataları modellerin YKN olmadan da bulduğu.

## Bunlardan ne çıkar, ne çıkmaz

- Başkasının koduna doğrudan sorulduğunda YKN zayıf. İşlevlerin çoğunu okuyamıyor, okuduklarında da dört uyarıdan üçü boş.
- Boş alarmlara karşın, 268 pakette hâlâ duran iki kod hatası ve altı yanlış açıklama buldu. Bunun için kimsenin bir şey yazması gerekmedi.
- YKN'nin asıl vaadi sınanmadı: iddiasını, formülünü ve testini yazan bir projede neyin gösterildiğini ve değişince neye yeniden bakılacağını söylemek.
- Okurlar da YKN'yi yazan ajanla aynı model ailesinden. Hepsi aynı yerde yanılmış olabilir; `inductive_voltdiv`'de okur yanılmıştı. Ayrıldıkları maddeleri hesaplayan, YKN'yi yazan ajandır.
- 535 aday işlevin çalıştırılması ve ajan koşuları sahibin iznini bekliyor ([neden](07_real_errors_protocol.md#değişiklikler)). Gerçek hataların olduğu işlevlerin %7'sini okuyabilen bir araçla o karşılaştırmada fark beklemek için neden yok.

## Yeniden üretim

```shell
cd benchmarks/real_errors
python frame.py --output frame.json
python collect.py frame.json WORK
python history.py WORK --output history.json
python packet.py WORK --sample 200 --also history.json --output packet.md --keys keys.json
python shares.py history.json labels.json keys.json
python today.py run WORK --ykn ykn --output today.json
python today.py packet WORK today.json --output packet.md --keys keys.json
python today.py join today.json labels.json keys.json
```

GitHub'ın listesi ve paketler zamanla değişir; bakılan commit'ler `history_20261228.json` içindedir. Okurlara verilen metinlerin SHA-256 özetleri: geçmişteki hatalar `b1d940a712bbfc4e6031055aad64c71cdb30b0fcc189d93eaa9c82eb05b85934`, bugünkü açıklamalar `cc0459897726c9b1dfa984b028144ac9690e8f1cce1fbda69be1dab875709f7e`.
