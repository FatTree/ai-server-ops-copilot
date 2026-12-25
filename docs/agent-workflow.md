# Agent 工作流設計（參考 Cursor Cloud Agents / Grok Bot 演講筆記）

> 來源：`~/Downloads/cursor_grokbot_agent_workflow_notes.md`（2026-12-19 讀）。
> 本文件把演講的觀念對應到本專案。狀態：已併入 spec.md（§10.5 M6）與 plan.md（2026-12-19）。

## 1. 觀念 → 專案對照

| 演講觀念 | 專案裡怎麼做 | 現況 | 優先 |
|---|---|---|---|
| Outer Loop / Inner Loop | Copilot Orchestrator（判斷、分派、驗證）＋ 工具呼叫（Inner Loop） | 部分有（單一 Agent） | 高 |
| Event Trigger（Automation） | 某盤某步驟變 ❌ → 後端自動啟動「Auto-Triage」，先分析好放在格子上 | 沒有 | 高 |
| Deterministic Checks 先做 | 狀態由規則引擎判定，不由 LLM 判定；LLM 只解釋 | 已有 | — |
| 結果驗證，不信 LLM 自稱完成 | Agent 回答要能對回工具結果；更新後自動重新比對版本 | 部分有 | 高 |
| 工作紀錄（9.3） | `agent_runs` 表 + Agent Run Log 頁 | 只有 audit_log | 高 |
| Scope / 權限分層（8.4） | 權限表：讀 / 提案 / 人確認後執行 | 已有（韌體更新） | — |
| Retry / Escalate | 工具失敗重試 2 次；資料不夠 → 標「需要人」 | 沒有 | 中 |
| Human-in-the-loop | 韌體更新提案卡 | 已有 | — |
| Schedule Trigger | 每天 08:00 產生「昨天卡住的櫃」摘要 | 沒有 | 低（之後） |
| Shared Context vs RAG | `agent/principles.md` 當共用規則（system prompt）；`kb/` 是 RAG 資料 | 只有 RAG | 中 |
| MCP | 工具一份，Agent、Claude Desktop、Cursor 共用 | 已規劃（M5） | — |
| 少量 Agent 起步（9.1） | 只做 1 個 Orchestrator + Auto-Triage 流程，不做多 Agent | 符合 | — |

## 2. 產品流程（加上 Outer Loop）

```text
Simulator 狀態改變（某盤 L10 ❌）
   |
   v
規則引擎（Deterministic）判定狀態、寫 DB
   |
   v  事件：step_failed
Orchestrator（Outer Loop）
   |  判斷：要不要分析？用哪條流程？（重複事件 10 分鐘內只分析一次）
   v
Auto-Triage（Inner Loop：呼叫工具）
   |  get_blockers → get_gpu_inventory / get_nvlink_status / compare_firmware → search_docs
   v
驗證（Deterministic）
   |  回答裡的盤號、版本、GPU 數是否和工具結果一致？有附來源嗎？
   +-- Pass  --> 摘要貼在格子上（🧠 圖示）
   +-- Fail  --> 重試 1 次 → 仍失敗：標「需要人」
   +-- 需要動機器（韌體） --> 建立提案卡，等人確認
```

## 3. 新增的資料表：agent_runs

| 欄位 | 說明 |
|---|---|
| run_id | 唯一 ID |
| trigger | `user_chat` / `event:step_failed` / `schedule` |
| rack_id, tray_id, step | 對象 |
| tool_calls | JSON：工具名、參數、耗時、結果摘要 |
| status | running / passed / failed / needs_human |
| verify_result | 驗證通過或哪一項沒過 |
| retry_count | 重試次數 |
| proposal_id | 若有建立韌體提案 |
| approval_status | pending / approved / rejected / expired |
| created_at, completed_at | 時間 |

Agent Run Log 頁：列表 + 點開看每一步工具呼叫（像 trace）。

## 4. 權限分層（對照筆記 8.4）

| 動作 | 本專案 | 誰能做 |
|---|---|---|
| 讀 Redfish、讀 log、查文件 | 唯讀工具 | Agent 自動 |
| 分類、摘要、Auto-Triage | Orchestrator | Agent 自動 |
| 建立韌體更新提案 | `propose_firmware_update` | Agent 自動（只建提案） |
| 執行韌體更新 | 後端 `/approve` | 人確認後 |
| 重開機、改測試設定、電源 | 不做 | 無任何工具 |

## 5. 開發方式（怎麼用 AI 寫這個專案）

這部分不是產品功能，是 case study 的素材（TSMC、Appier 職缺都看重）。

| 演講觀念 | 開發時怎麼做 |
|---|---|
| Principles / Shared Context | repo 根目錄放 `AGENTS.md`：架構、規則、資料政策、不能做的事 |
| Coordinator + Worker | 一次只給 AI 一個明確 Task（例如「Simulator 的 Thermal API + 測試」） |
| Deterministic Checks | 每個 PR 都要過 CI：ruff、pytest、ESLint、typecheck、Agent 考題 |
| Non-deterministic Checks | AI 先做第一輪 PR review，人最後決定 merge |
| 工作紀錄 | case study 記下：哪些交給 AI、哪裡 AI 寫錯、怎麼抓到 |

## 6. 不做的（避免範圍爆掉）

| 不做 | 原因 |
|---|---|
| 多個專門 Agent（Backend / Frontend / QA Agent） | 筆記 9.1：先少量；面試講清楚「為什麼不拆」更加分 |
| Slack / Ticket 整合 | 8 週內做不完；放「之後再做」 |
| Computer Use、雲端 VM Agent | 跟產品無關 |

## 7. 時程影響（建議）

| 週 | 加什麼 | 多花 |
|---|---|---|
| W1 | `AGENTS.md` | 半天 |
| W5 | `agent_runs` 表 + 驗證步驟 + 重試 | 1–2 天 |
| W6 | 事件觸發 Auto-Triage + 格子上的摘要 | 2 天 |
| W8 | Agent Run Log 頁 | 1 天 |
| 之後 | 每日摘要（Schedule） | — |

換時間的方法：W7 Agent 考題從 20 題減到 15 題；Fleet 詳情頁圖表先做 2 種。
