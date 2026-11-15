# darwin-clock

**What:** a clock made only of GitHub Actions. Monday to Friday it presses floor 1 of the private DARWIN repository at exact New York times:

| New York | Press | Why |
|---|---|---|
| 17:05 | `floor1-alpaca-daily.yml` with `clock=data` | the close is downloaded and saved **before** the maintenance hour |
| 20:01 | `floor1-alpaca-daily.yml` with `clock=trade` | all order work is done **inside** 20:00-20:55 |

**Why public:** GitHub starts schedules hours late, so the job starts early and waits. In a public repository the waiting costs no Actions minutes of the private repository.

**Safe:** this repository has no code of value and no keys. The one secret, `DARWIN_DISPATCH_TOKEN`, is a fine-grained token that can only start workflows of the private repository (Actions: read and write).

**If it stops:** the private repository falls back to its own schedule (card OPS-5) by itself.

**Test:** Actions → DARWIN clock → Run workflow → test = `data`: one DATA press now (on a weekend the private gate answers NO: nothing is downloaded or traded).

是什麼：只用 GitHub Actions 做的時鐘。週一到週五紐約 17:05 按一樓的 DATA（維護時段前下載收盤），20:01 按 TRADE（維護時段內下單）。公開 repo 等待不花私有 repo 的分鐘；沒有金鑰、沒有有價值的程式。停了，一樓自動退回自己的排程（OPS-5）。
