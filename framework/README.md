# 真跳早期框架

這版用清單處理任務測試技能能否重用。例如先學會去掉零，再嘗試計算非零項數和找出第一個非零項。三組分別採用無技能提示、固定規則查找及 Soar 語意記憶查找。模型產生受限的 Lean 表達式，框架負責編譯、測試、保存及回取。這是早期 Qwen 實驗，未涵蓋後續 Bolt 研究。

## 離線檢查

從儲存庫根目錄執行以下命令。只需要 Python 標準函式庫。發行整理時用 Python 3.12.4 通過 13 項環境單元測試及命令列說明檢查，未重跑完整模型實驗。

```sh
cd framework
python -B -X utf8 -m unittest -q test_room
python -B -X utf8 joint_agent.py --help
```

## 重跑完整實驗

自行備妥以下依賴，並在 `framework/` 內執行。儲存庫未附模型權重、第三方執行環境或舊實驗紀錄。

- 本機 Ollama 在 `127.0.0.1:11434` 提供 `qwen3:4b`。原實驗使用 Ollama 0.40.25、Q4_K_M 量化。
- Lean 4.19.0。請讓 `lean` 在臨時目錄中也能執行，或將環境變數 `LEAN_EXE` 設成執行檔絕對路徑。
- 能 `import soar_sml` 的 Python 和相容的 Soar 原生程式庫。預設沿用目前的 Python，也可以用 `SML_PY` 指定另一個 Python 執行檔的絕對路徑。

```sh
python -B -X utf8 joint_agent.py my_run
```

第一次請使用新目錄。相同設定可沿用目錄續跑。完成後查看 `my_run/scores.csv`、`Library.lean` 及 `Recheck.lean`。目錄內也會留下模型請求、回覆和記憶資料庫，請勿直接提交。

已有完整結果時，`--verify` 可重建技能庫、重新核對並改寫報表。若 `validSummary` 已成功登錄，可執行第二行試用。

```sh
python -B -X utf8 joint_agent.py my_run --verify
python -B -X utf8 joint_agent.py my_run --function validSummary --xs '[0,8,8,5,0]'
```

Lean 檢查涵蓋有限測例，不能推論任意輸入皆正確。模型版本及執行環境可能改變結果。表達式篩選不具沙箱隔離效果，請只載入可信的實驗目錄。
