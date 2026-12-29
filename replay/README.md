# 真跳第 292–295 期 · Offline replay

從儲存庫根目錄執行以下指令。只需要 Python 3.9 以上的標準庫，資料隨程式附上。

```sh
python replay/replay.py
```

This replays 46 recorded choices by an external UCB1 scheduler, scores three strategies on the same 32 drafts and recalculates the six demonstration inputs. It uses a curated extract of the original receipts. No model, Lean installation, Soar runtime or network access is required. Aggregate validation and mutation counts come from the original run.

## 看得到什麼

Bolt 寫出排序後捨棄前 k 項，再求和或反轉的 Lean 運算式。出測試時有兩種選擇，`cold` 可看到當前稿件，`blind` 只看題意和工具資訊。第 292 期用舊實驗的 46 次回執回放 UCB1，每步只讀選中方案是否揭露差異。最後看稿命中 7/17、遮稿命中 16/29，外部調度器依經驗命中率選擇遮稿。固定題序和不同抽樣次數使這兩個比率無法直接估計因果效果。

第 293 期有四種規格、四個技能分支、兩種技能呈現方式，共 32 份首稿。22 份可執行，當中 11 份通過測例。第 294 期查證時每份至多取得一筆測試輸入。第 295 期只允許測出差異的稿件重交一次，修稿時都能看見原稿和反例。

| 出測試的策略 | 找出錯稿 | 最終通過 | 呼叫 | 輸入與輸出 token 合計 |
|---|---:|---:|---:|---:|
| balanced，預先平衡安排兩種呈現 | 7/11 | 15/32 | 61 | 40,256 |
| learned，沿用第 292 期選擇 | 8/11 | 15/32 | 62 | 40,680 |
| uniform，程式隨機抽輸入 | 6/11 | 13/32 | 38 | 24,345 |

各列包含同一批首稿及各自用到的測試、修稿呼叫，會共用相同請求，不能加總為實際呼叫量。成本只計第 293–295 期。兩個模型出測試組都有舊技能可用。學習組多修好 293/30，也少修好 293/4，全批通過數持平。

## 可重算的部分

- `receipts.json` 的 `history` 保留所選動作與回饋位元。程式檢查每步選擇，在第 20、32、46 步列出命中與使用次數。
- `bank` 按 293/0 至 293/31 排列。`control` 為平衡組事先分配的動作，`scores` 為公測與保留測試命中數，無可執行提交時為 null。程式依 `mismatch` 和 `recheck_passed` 重算替換決定，再按 120 與 256 筆全通過計分。隨機組有一份修稿通過原反例，仍未通過完整測例。
- 293/4、293/30 另附當時提交的短運算式及測試輸入 `[a, b, k, xs]`。程式用等義的 Python 寫法核對首稿和修稿的示範輸出。293/4 把 a、b 移到前面，293/30 移到後面，兩組各自保持原順序。
- 295/4/cold 的示範輸入將舊函數 `queueA` 換成空清單後，答案從 10 變成 0。研究端原先重新編譯測得 36/120 筆公測、188/256 筆保留測試的輸出改變，這兩個統計直接取自獨立驗收紀錄。

## 重播範圍

回執來源為 `route292` 的選擇紀錄、各期提交與查證結果、獨立驗收回執及呼叫用量。僅收入重播所需欄位。完整測例、模型權重、提示與呼叫資料庫均未收錄。重播核對已記錄的決策與算術，原先的推理和編譯結果仍以封存紀錄為依據。有限測例通過不構成一般性證明。
