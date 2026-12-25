# Architecture — AI Server Test Monitor Platform (v2)

> 依 `spec-v2.md`（2026-12-19）。GitHub 會直接把下面的 Mermaid 畫成圖。

## 1. System overview

```mermaid
flowchart LR
  subgraph Users
    OP[產線人員<br/>Operator]
    MG[產線管理者<br/>Manager]
    DE[除錯工程師<br/>Debug Eng.]
  end

  subgraph FE["Frontend · Nuxt 3 / Vue 3 / TS"]
    P1[測試列表<br/>L10 / L11 切換]
    P2[Check-in]
    P3[單機 / Rack 詳情]
    P4[韌體更新<br/>+ 提案卡]
    P5[Log 與 AI 分析]
    P6[報表]
    P7[歷史搜尋]
    P8[Agent Run Log]
  end

  subgraph BE["Backend · FastAPI"]
    API[REST API + SSE]
    DET[BMC Detector<br/>每 10 秒 · 逾時 5 分]
    RULE[Rule Engine<br/>Deterministic 判定]
    FW[Firmware Service<br/>提案 → 確認 → 執行]
    TEST[Test Runner<br/>L10 / L11]
    LOG[Log Collector]
    EVT[(Event Bus<br/>stage_failed)]
    ORC[Orchestrator<br/>Outer Loop]
    VER[Verifier<br/>結果驗證 · 重試 · needs_human]
    RAG[RAG Retriever]
  end

  subgraph AI
    MCP[MCP Server<br/>唯讀工具 + 提案工具]
    LLM[Ollama<br/>qwen2.5:14b]
  end

  subgraph Data["PostgreSQL + pgvector"]
    DB[(Projects · WorkOrders · Racks · Nodes<br/>StageRuns · FirmwareJobs · LogBundles<br/>Analyses · agent_runs · audit_log · settings)]
    VEC[(KB vectors)]
  end

  SIM[Redfish Simulator<br/>FastAPI · 假 BMC<br/>DHCP · FW update · L10/L11 · 故障注入]
  KB[kb/ 公開文件<br/>NVIDIA XID · DMTF Redfish]
  EXT[Claude Desktop / Cursor]

  OP --> P1 & P2 & P3 & P4 & P5
  MG --> P1 & P6 & P7
  DE --> P5 & P7 & P8
  FE <--> API

  API --> DET & FW & TEST & LOG & RAG
  DET & FW & TEST & LOG <--> SIM
  DET & TEST & LOG --> RULE --> DB
  RULE --> EVT --> ORC
  API --> ORC
  ORC <--> LLM
  ORC <--> MCP
  MCP --> DB
  MCP --> SIM
  MCP --> RAG
  ORC --> VER --> DB
  ORC -. 提案 .-> FW
  RAG --> VEC
  KB --> VEC
  EXT <--> MCP
```

## 2. L10 / L11 stage flow

```mermaid
flowchart LR
  A[1 接線 + Check-in<br/>人] --> B[2 BMC 取得 IP<br/>自動偵測]
  B --> C[3 韌體安裝 / 更新<br/>人操作]
  C --> D[4 L10 或 L11 測試<br/>系統追蹤]
  D --> E[5 收集 logs<br/>自動]
  E --> F[6 完成]
  B -- 逾時 --> X[失敗 → 產 log]
  C -- 失敗 --> X
  D -- Fail --> X
  E -- 缺檔 --> X
  X --> AI[AI 初步分析]
  AI --> OPF[產線：下一步 + 原因]
  OPF -- 排除成功 --> R[重跑該階段]
  OPF -- 排除失敗 --> DBG[轉除錯工程師]
```

## 3. Firmware update — human-in-the-loop

```mermaid
sequenceDiagram
  participant U as 產線人員
  participant FE as Nuxt UI
  participant ORC as Orchestrator
  participant MCP as MCP tools
  participant FW as Firmware Service
  participant SIM as Redfish Simulator

  U->>FE: 為什麼韌體是 ⚠️？
  FE->>ORC: chat
  ORC->>MCP: compare_firmware(rack)
  MCP-->>ORC: 3 個 node 版本不符
  ORC->>MCP: propose_firmware_update(nodes, target)
  MCP-->>FE: 提案卡（只建提案，不執行）
  U->>FE: 取消 1 個、確認 2 個
  FE->>FW: POST /api/proposals/{id}/approve
  FW->>SIM: Redfish SimpleUpdate
  SIM-->>FW: Task 進度
  FW-->>FE: SSE 進度條
  FW->>FW: 重新比對版本 · 寫 audit_log
```

## 4. 元件說明

| 元件 | 職責 | 技術 |
|---|---|---|
| Frontend | 8 個頁面、L10 / L11 切換、即時更新 | Nuxt 3、Vue 3、TS、Tailwind、Pinia、ECharts |
| Backend API | REST + SSE，給前端用 | FastAPI |
| BMC Detector | Check-in 後每 10 秒問模擬器；逾時（預設 300 秒）標紅 | asyncio，同時偵測多台 |
| Rule Engine | 用規則判 Pass / Fail，不交給 LLM | Python |
| Firmware Service | 版本比對、提案、人確認、執行、audit | FastAPI + Redfish |
| Test Runner | 啟動 / 停止 / 重跑 L10、L11 | 呼叫模擬器 |
| Log Collector | 收 log 包，檢查是否完整 | Python |
| Event Bus | 階段失敗發 `stage_failed` 事件 | Postgres LISTEN/NOTIFY |
| Orchestrator | 收事件或聊天 → 呼叫工具 → 交給 Verifier | LLM tool calling |
| Verifier | 回答裡的編號、版本要和工具結果一致；重試；needs_human | Python |
| MCP Server | 工具一份，Agent 和外部 AI 共用 | MCP Python SDK |
| RAG | 查公開文件，回答附來源 | pgvector + nomic-embed-text |
| Redfish Simulator | 假 BMC，可注入 E1–E5 | FastAPI |
| CI/CD | lint、測試、Agent 考題、建 image | GitHub Actions、GHCR |

## 5. 權限分層（AI 能做什麼）

| 動作 | AI | 人 |
|---|---|---|
| 讀狀態、讀 log、查文件 | ✅ 自動 | ✅ |
| 分類錯誤、寫排除建議 | ✅ 自動 | ✅ |
| 建立韌體更新提案 | ✅ 只建提案 | ✅ |
| 執行韌體更新 | ❌ | ✅ 確認後 |
| 重開機、改設定、電源 | ❌ 沒有工具 | 平台外 |
