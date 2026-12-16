# darwin-clock

**What:** a clock made only of GitHub Actions. Monday to Friday it presses floor 1 of the private DARWIN repository at exact New York times:

| New York | Press | Why |
|---|---|---|
| 17:05 | `floor1-alpaca-daily.yml` with `clock=data` | the close is downloaded and saved **before** the maintenance hour |
| 20:01 | `floor1-alpaca-daily.yml` with `clock=trade` | all order work is done **inside** 20:00-20:55 |
| 08:05 | `floor1-alpaca-daily.yml` with `clock=recover` | last evening has no FRESH run -> its plan is sent before the 09:30 opening auction; else the gate answers NO (ASK 239). Retries every 2 minutes until 09:00 |

**Why public:** GitHub starts schedules hours late, so the job starts early and waits. In a public repository the waiting costs no Actions minutes of the private repository.

**Safe:** this repository has no code of value and no keys. The one secret, `DARWIN_DISPATCH_TOKEN`, is a fine-grained token that can only start workflows of the private repository (Actions: read and write).

**If it stops:** the private repository falls back to its own schedule (card OPS-5) by itself.

**Options (repository settings → Variables / Secrets; all empty = the three presses above, ours only):**

| Name | Kind | Effect |
|---|---|---|
| `CLOCK_ARM` | variable | `1` = also press `clock=arm` at 14:40 New York (floor 1 then knows the clock is alive today). Switch on only after the driver that knows `arm` is shipped. |
| `DUTCH_TARGET` | variable | `owner/repo` of the Dutch floor 1: every DATA, TRADE and RECOVER press goes there too (ASK 54 choice A; RECOVER since 2026-12-16, any driver from 20261211). ARM stays ours only. |
| `DUTCH_DISPATCH_TOKEN` | secret | their fine-grained token: their repository only, Actions read and write. |
| `DUTCH_WORKFLOW` | variable | their workflow file, if not `floor1-alpaca-daily.yml`. |

**Token end date:** after each TRADE press the clock reads the token's end date from GitHub's answer. 14 days or fewer left -> a warning line and one comment a day on the issue "clock token ends soon" (GitHub mails the owner).

**Test:** Actions → DARWIN clock → Run workflow → test = `data`: one DATA press now (on a weekend the private gate answers NO: nothing is downloaded or traded).

是什麼：只用 GitHub Actions 做的時鐘。週一到週五紐約 17:05 按一樓的 DATA（維護時段前下載收盤），20:01 按 TRADE（維護時段內下單），08:05 按 RECOVER（昨晚沒有 FRESH 才在 09:30 開盤競價前補單，否則一樓閘回 NO；ASK 239）。公開 repo 等待不花私有 repo 的分鐘；沒有金鑰、沒有有價值的程式。停了，一樓自動退回自己的排程（OPS-5）。

選項：`CLOCK_ARM`=1 → 14:40 多按 ARM（新 driver 出貨後才開）；`DUTCH_TARGET`＋`DUTCH_DISPATCH_TOKEN` → 每次按鍵也按荷蘭的 repo。權杖剩 14 天以內 → 每天在 issue「clock token ends soon」留言一次（GitHub 寄信給擁有者）。
