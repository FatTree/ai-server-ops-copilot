# §12 測試流程與規模（2026-12-14 確認）

> 本節補充 spec.md。

## 規模
| 項目 | 數字 |
|---|---|
| 櫃數 | 20（R01–R20） |
| 每櫃 | 18 Compute Tray + 9 NVLink Switch Tray |
| 總盤數 | 540 |
| 每輪要抓的 BMC | 540 個（後端要同時抓，不能一台一台） |

## 4 步驟與故障對照（使用者已確認）
| 步驟 | 1 接線 | 2 韌體更新 | 3 L10 | 4 L11 |
|---|---|---|---|---|
| 單位 | 每盤 | 每盤 | 每盤 | 整櫃 |
| 通過條件 | BMC 連得上 | 版本符合標準版本表 | GPU 4 顆都在 | NVLink 全通 |
| 常卡的故障 | F4 BMC 連不上 | F3 版本不一致 | F2 GPU 認不到 | F1 NVLink 異常 |
| 狀態 | ⏸ 未開始 / 🔄 進行中 / ✅ 通過 / ⚠️ 部分失敗 / ❌ 失敗 | 同左 | 同左 | 同左 |

## 首頁：Rack Progress Board
- 20 列（櫃）× 4 欄（步驟），每格顯示狀態與「失敗盤數」。
- 點一格 → 該櫃 27 盤在這一步的狀態清單。
- 上方摘要：各步驟完成櫃數、卡住最多的步驟。

## Agent 新問題範例
- 「哪幾櫃卡住？卡在哪一步？」
- 「R05 還差什麼才能跑 L11？」
- 「R02 韌體那步為什麼是 ⚠️？」

## 韌體更新：Agent 建議、人確認（選項 C，已確認）

### 流程
1. 使用者問：「R02 韌體那步為什麼是 ⚠️？」
2. Agent 呼叫 `compare_firmware("R02")`，發現 3 盤 BMC 版本不對。
3. Agent 呼叫 `propose_firmware_update([...3 盤], 目標版本, 原因)`，建立「待確認提案」。
4. UI 顯示提案卡：哪幾盤、現在版本 → 目標版本、原因、資料來源。
5. 人可以：取消勾選某幾盤、按「確認更新」或「拒絕」。
6. 按確認後，後端呼叫 Simulator 的 Redfish 更新 API，每盤顯示進度條。
7. 完成後自動重新比對版本；R02 韌體格變 ✅。

### 安全規則
| 規則 | 做法 |
|---|---|
| Agent 不能執行 | Agent 和 MCP 都沒有執行工具，只有提案工具 |
| 一定要人確認 | 執行 API 只接受「已確認的提案 ID」 |
| 提案會過期 | 15 分鐘沒確認就失效；版本若已改變也失效 |
| 留紀錄 | 誰提案、誰確認、何時、結果，存在 `audit_log` 表 |
| 一次上限 | 一個提案最多 27 盤（一櫃） |

### Simulator 端點（依 Redfish 公開規格簡化）
- `POST /redfish/v1/UpdateService/Actions/UpdateService.SimpleUpdate`
- `GET /redfish/v1/TaskService/Tasks/{id}`（更新進度）
- 可注入「更新失敗」，Demo 失敗時的畫面

### Backend API
- `GET /api/proposals`、`GET /api/proposals/{id}`
- `POST /api/proposals/{id}/approve`（可帶要排除的盤）
- `POST /api/proposals/{id}/reject`
- `GET /api/updates/{task_id}`（進度，SSE 推給前端）

### Demo 劇本加一段
R02 有 3 盤韌體不對 → 問 Copilot → 出現提案卡 → 人取消 1 盤、確認 2 盤 → 進度條跑完 → 格子變色（未更新的那盤仍是 ⚠️）。

## 新工具
| 工具 | 做什麼 |
|---|---|
| `get_rack_progress(rack_id?)` | 各櫃 4 步驟狀態 |
| `get_blockers(rack_id)` | 這櫃進不了下一步的原因（列出盤和故障） |
| `propose_firmware_update(tray_ids, target_version, reason)` | 只建立待確認提案，不執行 |
