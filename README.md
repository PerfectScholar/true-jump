# 真跳 · True Jump

**每次都從空白對話開始，模型還會用自己寫過的工具嗎？**

Bolt 曾經寫出一個重排清單的函數。隔了好幾輪實驗，它在另一道題的修稿裡呼叫了這個舊函數。研究端保留修稿，只讓舊函數改回傳空清單。**256 筆保留測試中有 188 筆改變了答案。**

這次舊技能確實參與運算。更難的問題是，系統能否靠累積的經驗，在下一批陌生任務中更常選對工具、找出錯誤、修好程式？

![第 277 期的清單重排技能。把 1 與 2 移到最前面，保留兩組內原有的次序。](demo/preview.png)

**看五頁互動展示**　下載儲存庫並解壓，用瀏覽器開啟 [demo/bolt.html](demo/bolt.html)，按左右方向鍵或畫面按鈕。可離線使用。GitHub 檔案頁顯示原始碼。

[研究沿革](docs/history.md) · [58 份階段紀錄索引](docs/catalog.md) · [工具重用與查證](replay/README.md) · [失敗後的修稿](repair/README.md) · [早期框架](framework/README.md)

## 這次實驗觀察誰在學習？

- **模型**在單次請求中提出程式、測試輸入或修訂稿。後期使用本機 Nemotron-3.5-Bolt-E4B-4GB，權重固定，請求之間不保留對話。
- **外部框架**保存可以再次使用的技能和回執。部分實驗透過 Soar 取回技能或先前選定的策略。調度程式決定下一次給模型看什麼。
- **驗收端**編譯提交內容、比對輸出。部分批次會把失敗或反例送回模型。研究端另外寫的 Lean 證明用來事後核對，不算模型自己完成的證明。
- **研究者與 Codex**設計任務、工具、選項、回饋與評分，也會跨階段修改框架。這些改動和系統在固定規則內學到的選擇分開記錄。

## 兩個值得一起看的結果

| 實驗 | 同一批任務下的比較 | 可以支持的結論 |
|---|---|---|
| [第 292–295 期](replay/README.md) | 32 份首稿原有 11 份合格。從回執學習的調度和預先平衡的調度最終各 15 份合格，隨機測試為 13 份。 | 學習組多抓出一份錯稿，最終合格數與平衡組持平。 |
| [第 338–339 期](repair/README.md) | 提供失敗訊息、提供具體反例各救回同一份稿。事前選定的獨立重寫在新批次為 50/96，與原路徑持平。 | 有一次可核對的成功修正。未觀察到所選策略在新批次提高整體通過率。 |

不同條件下的呼叫和 token 成本不同。各期任務與規則也有變化。現有資料足以展示特定技能的重用與修正，還不足以證明系統持續自主成長。

## 在本機核對

在儲存庫根目錄執行，測試環境為 Python 3.12。預設只用標準函式庫，無需帳戶、GPU、模型或網路。

```sh
python check.py
```

這會執行 13 項早期環境測試，重播兩次調度與評分，並核對第 339 期修稿與 Lean 定義的文字。也可以分開執行 `python replay/replay.py` 和 `python repair/replay.py`。重播以精選回執為輸入，無需重新生成模型答覆。188/256 是原始替換實驗的統計，離線版另提供可現算的單筆例子。

已安裝 Lean 4.19.0 時可加入五份 Lean 檢查。若執行檔不在 PATH，可設定 `LEAN_EXE` 為其絕對路徑。

```sh
python check.py --lean
```

| 檔案 | 核對範圍 |
|---|---|
| [Recheck.lean](lean/Recheck.lean) | 早期 15 個清單函數，合計 360 個具體測例 |
| [sensitivity.lean](lean/sensitivity.lean) · [boundary.lean](lean/boundary.lean) | 改變清單或截斷位置後，哪些輸入仍無法區分兩種運算 |
| [History.lean](lean/History.lean) | 第 337 期有限歷史表上的測例覆蓋 |
| [VerifiedRepair.lean](lean/VerifiedRepair.lean) | 第 339 期舊稿的反例，以及把 `take` 換成 `drop` 後對所有自然數和自然數清單成立的等式 |

## 封存範圍

本版整理至第 339 期。[早期可執行框架](framework/README.md) 使用 Qwen3 4B、Ollama、Soar 和 Lean，另有一份 [Soar 取回規則樣本](soar/selector.soar)。後期 Bolt 實驗提供展示、精選回執與重播程式。要從零重做後期模型推理，仍需原實驗環境、生成腳本和完整資料。

本版未收錄私人對話、完整請求紀錄、資料庫、權重、第三方執行環境或其他研究專案。

---

**True Jump** studies whether a fixed-weight language model can reuse earlier skills across fresh sessions. The repository includes an offline browser demo, two receipt-based replays, selected Lean 4 checks and an early experimental framework. The evidence supports specific instances of reuse and repair. Sustained improvement on new tasks remains an open question.
