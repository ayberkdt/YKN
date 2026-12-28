# Bağlantılar: ajan, düzenleyici, GitHub

`ykn`'nin yanıtları üç yere bağlanabilir. Hiçbiri yeni bir şey hesaplamaz; [ilk adımlardaki](00_first_steps.md) iddiaları ve [kuramları](03_theories.md) çalıştığın yere taşır. Karar: [ADR-0053](../decisions/ADR-0053-connections.md), öneri durumunda.

Üçünde de `ykn` kurulu olmalı ve komut satırından çağrılabilmelidir. Sanal ortam kullanıyorsan `ykn` yerine ortamdaki tam yolu yaz, örneğin `/home/sen/proje/.venv/bin/ykn`.

## Ajan

`ykn mcp`, Model Context Protocol konuşan ajanlara on iki soru açar: ne gösterildi, bunu kesin diye söyleyebilir miyim, bu işlev hangi formülü hesaplıyor, açıklamasındaki o mu, kod nerede kendisiyle çelişiyor, neye dayanıyor, bir varsayım düşerse ne düşer. Araçların hepsi yalnızca okur. Projenin kodunu çalıştırmaz, dosya yazmaz, ağa çıkmaz.

Projenin köküne `.mcp.json` adıyla şu dosyayı koy:

```json
{
  "mcpServers": {
    "ykn": {
      "type": "stdio",
      "command": "ykn",
      "args": ["mcp"]
    }
  }
}
```

Claude Code ve VS Code bu dosyayı projenin kökünden okur. Claude Code'da aynı dosyayı komutla da yazabilirsin:

```sh
claude mcp add --scope project ykn -- ykn mcp
```

Sunucu bir projeden başlar. Ajan sunucuyu başka bir dizinden başlatıyorsa projeyi adıyla ver: `"args": ["mcp", "--project", "/home/sen/proje"]`.

Her yanıtın ilk satırı komuttur, son satırı çıkış kodudur:

```text
$ ykn verification assertable '--claim=orbits.kepler.period#main'
[established] orbits.kepler.period#main is supported at its whole target (tested_points).
state no more than the line above says
exit code 0
```

Aynı satırı uçbirimde sen de koşabilirsin. Test koşmak ve iddia dosyası yazmak araçların arasında yoktur; ajan bunları uçbirimde, senin gördüğün yerde yapar. Ajanın bu araçlarla nasıl çalışacağını [ajan becerisi](../agents/skills/ykn/SKILL.md) anlatır.

## Düzenleyici

`ykn lsp`, Language Server Protocol konuşan düzenleyicilere şunları gösterir:

| Nerede | Ne görünür |
|---|---|
| İşlevin üstünde | İddiaları: `✓` gösterildi, `○` henüz gösterilmedi, `✗` karşısında bir kayıt var. Kuram dosyası onu adlandırıyorsa `gives T of kepler.theory.toml: follows from third_law` |
| İmlecin altında, kodda | İşlevin formülü, açıklamasının aynı şeyi söyleyip söylemediği ve iddiaları |
| İmlecin altında, kuram dosyasında | Büyüklüğün, varsayımın ya da sonucun anlamı ve hangi sonuçların onu kullandığı |
| Satırın altı çizili | Kod kuramdan ayrıldı, bir kayıt iddiaya karşı, ya da sonuç varsayımlardan çıkmıyor |

Dosyayı kaydedince ya da `ykn test` yeni kayıt yazınca yeniden bakar. Kuramın denetimi birkaç saniye sürebilir; o zamana kadar iddialar görünür, kuramın sözü arkadan gelir.

Neovim 0.11 ve sonrası:

```lua
vim.lsp.config('ykn', {
  cmd = { 'ykn', 'lsp' },
  filetypes = { 'python', 'toml' },
  root_markers = { 'pyproject.toml' },
})
vim.lsp.enable('ykn')
```

Helix, `languages.toml` içinde (var olan sunucuların yanına ekle):

```toml
[language-server.ykn]
command = "ykn"
args = ["lsp"]

[[language]]
name = "python"
language-servers = ["ruff", "ykn"]
```

Bu iki ayar düzenleyicilerin belgelerinden yazıldı ve denenmedi. Sunucunun kendisi, `pygls` istemcisiyle sınanıyor. VS Code bir dil sunucusunu ancak bir eklentiyle başlatır; böyle bir eklenti henüz yok.

## GitHub

Bu deponun kökündeki eylem, iddiaların testlerini bir iş akışında koşar:

```yaml
name: claims
on: [push, pull_request]
permissions:
  contents: read
jobs:
  claims:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { persist-credentials: false }
      - uses: actions/setup-python@v7
        with: { python-version: "3.13" }
      - run: python -m pip install -e .
      - uses: ayberkdt/YKN@main
```

Koşu sayfasında özet durur. Gösterilmeyen ya da karşısında kayıt bulunan her iddia, değişikliğin yanında işlevinin satırına not olarak düşer. Test düşerse ya da bir kayıt iddiaya karşıysa adım başarısız olur; `strict: "true"` henüz gösterilmemiş iddiada da düşürür. `@main` yerine bir commit kimliği yazarsan eylem sen değiştirene kadar aynı kalır.

| Girdi | Anlamı |
|---|---|
| `working-directory` | `pyproject.toml` dosyasının dizini |
| `strict` | `"true"`: gösterilmemiş iddia da başarısızlık sayılır |
| `badge` | Rozet dosyası: resim için `.svg`, shields.io uç noktası için `.json` |
| `pytest-args` | pytest'e geçen seçenekler |

Eylem kayıtlara imza atmaz ve onları saklamaz. Kimsenin fark edilmeden değiştiremeyeceği kayıtlar için [kanıt şablonunu](../templates/04_evidence_ci.md) kullan.

Başka bir CI'da ya da kendi bilgisayarında aynı çıktıları komut verir:

```sh
ykn test --summary summary.md --badge claims.svg
ykn test --no-run          # hiçbir şey koşmaz; eldeki kayıtlar bugünkü kod için ne gösteriyor
```
