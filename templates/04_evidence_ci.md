# Kanıtı CI'da üretmek ve korumak

GitHub Actions için iki iş. `record` ana dala giren her değişiklikte işaretli testleri koşar, kanıtı `ci_attested` olarak kaydeder, kontrol noktası ekler ve günlüğü `release` politikasıyla denetler. `kept` her birleştirme isteğinde hedef dalın kanıt günlüğündeki kayıtların silinmediğini denetler. Dayandıkları kararlar [ADR-0028](../decisions/ADR-0028-log-checkpoints.md) (kontrol noktaları) ve [ADR-0037](../decisions/ADR-0037-run-manifest.md) (koşu bildirimi).

İki betiği `tests/integration/test_ci_recipe.py` bu dosyadan okur ve geçici bir Git deposunda koşturur. İş akışının kendisi GitHub'da denenmedi.

## Hazırlık

1. Kanıt dizini Git'e girer, çünkü `kept` onu hedef dalda arar. `ykn init` `.science/` dizinini yok saydığı için kanıta başka bir yer verilir:

   ```toml
   [tool.ykn]
   evidence = "evidence"
   ```

2. `evidence/index.json` türetilmiş bir dosyadır ve yok sayılır. Ham çıktılar bayt bayt karşılaştırılır; Git'in satır sonlarını değiştirmesi onları bozar.

   ```gitignore
   /evidence/index.json
   ```

   ```gitattributes
   /evidence/** -text
   ```

3. En az 32 baytlık rastgele bir anahtar, depo gizlisi olarak `YKN_ATTESTATION_KEY` adıyla eklenir. Anahtarı bilen herkes, koşan testler de, kayıt imzalayabilir ([tehdit modeli](../architecture/04_threat_model.md)).
4. Aşağıdaki `COMMIT` yerine projenin denediği YKN commit'i yazılır.

## İş akışı

```yaml
name: Evidence

on:
  push:
    branches: [main]
    paths-ignore: ["evidence/**"]
  pull_request:

permissions:
  contents: read

jobs:
  record:
    if: github.event_name == 'push'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: python -m pip install -e . pytest "ykn @ git+https://github.com/ayberkdt/YKN@COMMIT"
      - name: Record and audit
        shell: bash
        env:
          YKN_ATTESTATION_KEY: ${{ secrets.YKN_ATTESTATION_KEY }}
        run: |
          # A failing test is evidence too: the log is closed and judged whatever pytest says.
          status=0
          python -m pytest --ykn-evidence || status=$?
          python -m ykn evidence checkpoint | tee -a "$GITHUB_STEP_SUMMARY"
          # The release policy wants a clean work tree. This commit stays on the runner.
          git add evidence
          git -c user.name=record -c user.email=record@localhost commit --quiet -m "Evidence"
          python -m ykn evidence audit --policy release || status=$?
          exit "$status"
      - uses: actions/upload-artifact@v7
        if: always()
        with:
          name: evidence
          path: evidence

  kept:
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: python -m pip install "ykn @ git+https://github.com/ayberkdt/YKN@COMMIT"
      - name: Compare with the target branch
        shell: bash
        env:
          TARGET: origin/${{ github.base_ref }}
        run: |
          base="$(mktemp -d)/base"
          git worktree add --quiet --detach "$base" "$TARGET"
          python -m ykn evidence audit --config "$base/pyproject.toml" --json > "$base.json" || true
          git worktree remove --force "$base"
          python -I - "$base.json" > "$base.heads" <<'PYTHON'
          import json, sys
          with open(sys.argv[1], encoding="utf-8") as report:
              print(*(f"--expect-head {head}" for head in json.load(report)["log"]["heads"]))
          PYTHON
          # An open question of the project is no reason to stop here; a lost record is.
          python -m ykn evidence audit --policy development $(cat "$base.heads")
```

## Bir kişiye kalanlar

- **Kanıtı eklemek.** İşin depoya yazma yetkisi yoktur. Bir kişi paketi indirir (`gh run download RUN_ID --name evidence --dir evidence`), kalan testleri okur ve dizini bir commit ile ekler. Dosyalar içerikleriyle adlandırıldığı için var olan bir kaydın üzerine yazılmaz. Bir test kaldıysa paket yine yüklenir ve kayıt yine eklenir; hata düzeltildikten sonraki koşu onu onarır.
- **İki koşu birlikte eklenirse** günlükte iki baş kalır. Sonraki kontrol noktası ikisini de izler.
- **İş akışını değiştiren bir istek** `kept` işini de değiştirebilir. Onu bir kişi okur.

`kept` işi, hedef dalda henüz kontrol noktası yoksa karşılaştıracak bir şey bulamaz ve yalnızca günlüğün kendi içinde tutarlı olduğuna bakar.
