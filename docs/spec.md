# AI Server Operations Copilot — 產品規格 v0.1

> ⚠️ 2026-12-19：產品範圍已由 `spec-v2.md` 取代。本檔保留作為 v1 紀錄；技術選擇、MCP（M5）、CI/CD、Agent Orchestration（M6）仍沿用。

> 狀態：草稿。標 【待確認】 的地方要一起決定。
> 資料規則：全部用公開資料（DMTF Redfish 公開規格、公開硬體文件）或自建假資料。不用現職公司任何資料。

## 1. 問題

AI Server 機櫃一出問題，工程師要：
1. 登 BMC 網頁或打 `ipmitool` / Redfish 一台一台查。
2. 翻 PDF 手冊和內部 wiki 找錯誤碼。
3. 自己把感測器數字和文件對起來，判斷原因。

痛點：
- 資料散在多個地方，查一台要好幾分鐘。
- 新人看不懂感測器數字和錯誤碼。
- 排查經驗在老手腦中，沒有留下來。

## 2. 使用者

> 作者背景：我是維護 AI Server 測試檢測系統的工程師，每天支援測試工程師。
> 這個產品就是「我會幫測試工程師做的下一代工具」。

| 角色 | 情境 | 最想要 |
|---|---|---|
| A. Burn-in 測試工程師（主要，已確認） | L10/L11 燒機時盯一整排機器 | 一眼看出哪台異常、為什麼 |
| A2. 檢測系統維護工程師（我自己的角色） | 測試工程師來問「這台怎麼了」 | 少被打斷，問題能自助查 |
| B. 資料中心維運工程師 | 管已上線的 GPU 機群 | 快速定位故障、知道下一步 |
| C. 新進工程師 | 還不熟錯誤碼和流程 | 用問的就能查文件 |

## 3. 產品目標

- 從「發現異常」到「知道可能原因」：5 分鐘以上 → 1 分鐘內。
- 每個 AI 回答都附資料來源（哪支 API、哪份文件第幾段）。
- AI 只讀資料、只給建議；不能自己執行任何會改變機器的動作。
- 唯一例外是韌體更新：AI 只能「提出更新提案」，人在 UI 上確認後，才由後端執行（Human-in-the-loop，見 §12）。

## 4. 範圍

### MVP（8 週內一定做）
| 模組 | 內容 |
|---|---|
| M3 Redfish Simulator | 模擬 BMC，提供 Systems / Thermal / Power API，可注入故障 |
| M1 Dashboard | 機群總覽、伺服器列表、詳情頁、警告紀錄 |
| M2 Troubleshooting Agent | 用 Tool Calling 查 API + 查文件，回答原因與排查步驟 |
| M4 Knowledge Base | 上傳自寫文件，RAG 搜尋，回答附來源 |
| M5 MCP Server | 把 M2 的工具包成 MCP server，Claude Desktop / Cursor 等 MCP client 也能直接用 |
| M6 Agent Orchestration | 事件觸發 Auto-Triage、結果驗證、重試與轉交、agent_runs 工作紀錄 + Run Log 頁（見 docs/agent-workflow.md） |
| CI/CD | GitHub Actions：每次 push 自動跑 lint、測試、建 Docker image |

### 之後再做（不在 8 週內）
- LangGraph 多步驟流程
- 真實硬體 / 真 BMC 串接
- 帳號權限（多角色 RBAC）
- 告警推播（Slack / Email）
- 歷史趨勢預測

## 5. 使用者故事

| # | 身為 | 我想要 | 以便 | 模組 |
|---|---|---|---|---|
| US1 | 測試工程師 | 一頁看到所有機器的狀態燈號 | 馬上知道哪台有問題 | M1 |
| US2 | 測試工程師 | 點進一台看 GPU 溫度、功耗、風扇 | 確認哪個零件異常 | M1 |
| US3 | 測試工程師 | 看警告紀錄依時間排序 | 知道問題何時開始 | M1 |
| US4 | 測試工程師 | 問「GB200-002 為什麼警告？」 | 不用自己查 API 和文件 | M2 |
| US5 | 新人 | 問「錯誤碼 X 是什麼意思？」 | 不用翻手冊 | M4 |
| US6 | 所有人 | 看到 AI 回答的資料來源 | 能自己驗證、信任它 | M2/M4 |
| US7 | Demo 展示者 | 在模擬器注入一個故障 | 現場示範整個流程 | M3 |

## 6. 功能需求

### M3 Redfish Simulator
- 端點（依 DMTF Redfish 公開 schema 簡化）：
  - `GET /redfish/v1/Systems`
  - `GET /redfish/v1/Systems/{id}`
  - `GET /redfish/v1/Chassis/{id}/Thermal`
  - `GET /redfish/v1/Chassis/{id}/Power`
  - `GET /redfish/v1/Systems/{id}/LogServices/EventLog/Entries`（事件紀錄）
- 測試階段：L10（Compute Tray 單盤）與 L11（整櫃）。
- 平台：GB200 NVL72、GB300 NVL72、Vera Rubin（依 NVIDIA 公開資料建模）。
- 假機群：1 櫃 NVL72 = 18 個 Compute Tray（每盤 2 CPU + 4 GPU）+ 9 個 NVLink Switch Tray；液冷。【待確認】
- 數值每 5 秒小幅波動，像真的感測器。
- 故障注入（Demo 用）：`POST /sim/faults` 選 Tray + 故障類型。
- 故障情境（已確認，L10/L11 最常碰到的 4 種）：
  | # | 故障 | 模擬方式 | Agent 要能看出 |
  |---|---|---|---|
  | F1 | NVLink 異常 | 某條 link 狀態 down / 速度降級 | 哪個 GPU、哪條 link、連到哪個 Switch Tray |
  | F2 | GPU 認不到 | Processors 少一顆（4 → 3） | 哪個位置的 GPU 不見、何時開始 |
  | F3 | 韌體版本不一致 | 某盤 BMC / GPU 韌體版本和其他盤不同 | 跟「標準版本表」比對，列出差異 |
  | F4 | BMC 連不上 | 該盤 Redfish 回 timeout / 503 | 分清「機器壞」還是「查不到資料」 |
- 不做：液冷故障、壓力測試不過（實務上少碰到）。
- 額外端點（支援上面故障）：
  - `GET /redfish/v1/Systems/{id}/Processors`（GPU 清單）
  - `GET /redfish/v1/Fabrics/NVLink/...`（NVLink 狀態，簡化）
  - `GET /redfish/v1/UpdateService/FirmwareInventory`（韌體版本）

### Backend API（FastAPI）
- 每 10 秒向 Simulator 拉一次資料，存進 PostgreSQL。
- 規則判斷狀態：OK / Warning / Critical（門檻寫在設定檔）。
- 對前端提供：
  - `GET /api/servers`
  - `GET /api/servers/{id}`
  - `GET /api/servers/{id}/metrics?range=1h`
  - `GET /api/alerts`
  - `POST /api/chat`（串流回答）
  - `POST /api/docs`（上傳文件）

### M1 Dashboard（Nuxt 3）
| 頁面 | 內容 |
|---|---|
| Fleet Overview | 總數、OK/Warning/Critical 數量、機櫃格狀圖 |
| Server List | 表格：名稱、型號、狀態、最高 GPU 溫度、功耗；可篩選排序 |
| Server Detail | GPU 溫度圖、NVLink 狀態（MVP 先做 2 種圖）、事件紀錄 |
| Agent Run Log | 每次 Agent 執行：觸發來源、工具呼叫、驗證結果、狀態 |
| Alerts | 警告列表，可依嚴重度和時間篩選 |
| Copilot 面板 | 每頁右側都能開；在詳情頁自動帶入目前機器 |

### M2 Troubleshooting Agent
- 工具（Tool Calling）：
  | 工具 | 做什麼 |
  |---|---|
  | `list_servers(status?)` | 列出機器 |
  | `get_server_health(id)` | 狀態總覽 |
  | `get_thermal(id)` | 溫度與風扇 |
  | `get_power(id)` | 功耗與 PSU |
  | `get_gpu_inventory(id)` | GPU 數量與位置（F2） |
  | `get_nvlink_status(id)` | NVLink 狀態與速度（F1） |
  | `compare_firmware(id?)` | 和標準版本表比對（F3） |
  | `ping_bmc(id)` | BMC 能不能連（F4） |
  | `get_event_log(id, since?)` | 事件紀錄 |
  | `search_docs(query)` | 查知識庫 |
- 回答固定格式：**現象 → 可能原因（依可能性排序）→ 排查步驟 → 來源**。
- 只讀工具 + 1 個提案工具 `propose_firmware_update(tray_ids, target_version, reason)`：只建立「待確認提案」，不會更新任何東西。
- Agent 沒有任何執行或控制工具；執行只發生在人按下確認之後，由後端呼叫 Simulator。
- 資料不夠時要說「不知道」，不能亂猜。

### M4 Knowledge Base
- MVP 只做 2 類文件（為了換出韌體更新的時間）：故障排查指南（F1–F4）、錯誤碼表（取自 NVIDIA XID、DMTF Redfish Message Registry 等公開文件，用自己的話改寫）。
- 之後再補：Burn-in 流程、Redfish API 說明。
- 切段 → Embedding → 存向量 → 問題來時找最近的 5 段。
- 回答引用格式：`[文件名 § 段落標題]`。

### M5 MCP Server
- 用官方 MCP Python SDK（`mcp`，FastMCP）寫，和 FastAPI 共用同一套工具程式碼。
- 提供 M2 全部工具：唯讀工具 + `propose_firmware_update`（只建立提案）。MCP 上沒有任何執行工具。
- 兩種連法：`stdio`（本機 Claude Desktop / Cursor）、Streamable HTTP（給 Agent 服務用）。
- M2 Agent 也改成透過 MCP 呼叫工具，證明「工具一份，多個 AI 都能用」。
- README 附一段：在 Claude Desktop 設定後，直接問「哪幾盤 NVLink 有問題？」。

### CI/CD（GitHub Actions）
| 觸發 | 做什麼 |
|---|---|
| 每次 push / PR | 後端：ruff + pytest（Simulator、API、MCP 工具）；前端：ESLint + `nuxi typecheck` + Vitest |
| PR | 跑 15 題 Agent 考題（用 mock LLM，不花錢），答對率掉下來就失敗 |
| merge 到 main | 建 Docker image，推到 GitHub Container Registry（免費） |
- README 放 CI 狀態徽章。

## 7. 技術選擇（依「只用免費工具」）

| 層 | 選擇 | 原因 |
|---|---|---|
| Frontend | Nuxt 3 + Vue 3 + TypeScript + Tailwind + Pinia | 原本就會；華碩、仁寶、Profet AI、Qualcomm 都接受 Vue |
| 圖表 | ECharts（vue-echarts） | 免費、大量資料也順 |
| 工具協定 | MCP Python SDK | 仁寶、Qualcomm、Appier 列為要求或加分 |
| CI/CD | GitHub Actions + GHCR | 免費；4 個目標職缺要 CI/CD |
| Backend | FastAPI | 目標技能 |
| DB | PostgreSQL + pgvector | 資料和向量放同一個 DB，少一個服務 |
| LLM | 本機 Ollama `qwen2.5:14b`（開發機 Apple M6、32GB，支援 Tool Calling）；Live Demo 用 Gemini 或 Groq 免費額度 | 不花錢；程式寫成可換供應商 |
| Embedding | Ollama `nomic-embed-text` | 免費、本機 |
| 部署 | Docker Compose；Demo 放免費主機【待確認】 | 一個指令跑起來 |

## 8. 非功能需求
- 一個指令啟動：`docker compose up`。
- Dashboard 資料延遲 ≤ 15 秒。
- Agent 回答 ≤ 15 秒（本機模型）。
- 不存任何真實密碼；API key 放 `.env`，不進 git。

## 9. 成功標準（作品集用）
- Demo 影片 3 分鐘內走完：注入故障 → 燈號變紅 → 問 Copilot → 得到原因和來源。
- README 讓陌生人 10 分鐘內在自己電腦跑起來。
- 至少 15 題測試問題，記錄 Agent 答對率與驗證通過率。

## 10. Demo 劇本
1. 開 Dashboard，整櫃 18 盤全綠。
2. 對 Compute Tray 07 注入「NVLink 異常」，對 Tray 12 注入「GPU 認不到」。
3. 30 秒內兩盤變黃 / 紅。
4. 點進 Tray 07，問 Copilot「為什麼警告？」。
5. Copilot 呼叫 `get_nvlink_status` + `get_event_log` + `search_docs`，回答：GPU 2 的某條 link down → 可能原因排序 → 排查步驟，附來源。
6. 再問「整櫃韌體版本一致嗎？」，Copilot 呼叫 `compare_firmware`，列出不一致的盤。

## 10.5 M6 Agent Orchestration（2026-12-19 加入）
詳細設計：`docs/agent-workflow.md`。

| # | 功能 | 做法 |
|---|---|---|
| 1 | 事件觸發 Auto-Triage | 某盤某步驟變 ❌ → 發 `step_failed` 事件 → Orchestrator 自動分析，摘要貼在格子上；同一盤 10 分鐘內只分析一次 |
| 2 | 結果驗證 | Agent 回答中的盤號、版本、GPU 數要和工具結果一致，且附來源；不符就算失敗 |
| 3 | 重試與轉交 | 工具錯誤重試 2 次；驗證失敗重試 1 次；仍失敗 → 狀態 `needs_human` |
| 4 | 工作紀錄 | `agent_runs` 表（trigger、tool_calls、status、verify_result、retry_count、proposal_id、approval_status、時間）+ Run Log 頁 |

- 不做：多個專門 Agent、Slack / Ticket 整合、Computer Use。
- 之後再做：每日 08:00 卡住櫃摘要（Schedule trigger）。

## 11. 待確認問題
- 已決定：主要使用者 = A 測試工程師；故障 = F1–F4；前端 = Nuxt；加 MCP 與 CI/CD（2026-12-14）
- 已決定（2026-12-14）：規模 20 櫃（540 盤）；流程與故障對照見 §12；首頁為「20 櫃 × 4 步驟」進度格子
- 已決定（2026-12-14）：韌體更新 = 選項 C「Agent 建議、人確認後執行」（§12）；RAG 文件減為 2 類換時間
- 資料規則補充：錯誤訊息、錯誤碼只用公開文件（NVIDIA XID、DMTF Redfish Message Registry、DCGM、OpenBMC），不抄公司系統畫面；工作經驗只用來挑「哪類故障」與寫一般排查步驟
4. LLM 用本機 Ollama 可以嗎？電腦記憶體多少？
5. Live Demo 要不要放網路上？
