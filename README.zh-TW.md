# BoxFont：在字型裡玩推箱子

[English](README.md) · [下載 BoxFont.ttf](https://github.com/changrun1/BoxFont/releases/latest/download/BoxFont.ttf)

安裝一個 TrueType 字型，直接打字就能玩推箱子。不需要額外遊戲程式、JavaScript 或網路。

![實際字型渲染：從初始棋盤到移動、推箱子](assets/demo.png)

## 使用方式

1. 下載並安裝 `BoxFont.ttf`。Windows：右鍵 → 安裝；macOS：雙擊後在字體簿安裝（Mac 遊戲相容性尚未實機確認）。
2. 重新開啟 Word，選擇 BoxFont，字級設為 18–24。
3. 切換英文輸入法，按任一可列印 ASCII 字元直接開始第 1 關，或輸入 **1～5** 選關。

也可以把以下網址貼到 Chrome 或 Edge 的網址列。只有 HTML 文字框，離線且不使用 JavaScript：

```text
data:text/html,<textarea autofocus spellcheck=false style="font:24pt BoxFont;width:95vw;height:90vh">
```

- **任意可列印 ASCII 字元**：空白輸入時啟動第 1 關（第一個非數字選關鍵只啟動、不移動）；開始後其他字元視為無操作。
- **WASD**：上下左右移動，大小寫都可以。
- **Backspace**：悔棋。
- **1～5**：切換或重開關卡。
- **存檔**：直接儲存原始輸入文字，例如 `1ddss`。貼回文字並套用 BoxFont 即可恢復。
- 把所有箱子推到圓圈上即可過關。每局最多 400 次輸入回合。Shift、Esc、方向鍵等不產生字元的鍵無法由字型辨識；不同文字塑形區段可能有不同表現。

## 原理

遊戲邏輯全部在 OpenType 的 **GSUB 字形替換表**中。起始字元或選關數字展開初始棋盤，每回合按方向更新相鄰格、處理碰撞和推箱、判斷是否過關，再把格子排成可見的棋盤。

不窮舉完整棋盤狀態。每回合使用同一套 7 個查表步驟、共 75 條規則，重複最多 400 次。改變關卡數量不需要增加移動規則。

## 相容性

Windows 版 Word 16（程式輸入文字）、Chrome、Edge 皆已測試；後兩者以關閉 JavaScript、離線的方式驗證。另以 HarfBuzz 與獨立模擬器比對隨機操作及未見過的地圖。傳統 Win32、RichEdit 文字框不支援；Mac、手機、Firefox、LibreOffice 尚未驗證。

1.2 版新增任意可列印字元開始，並保留 BoxFont 字型名稱預覽；1.1 版調整一般 ASCII 字形，使字型選單預覽清楚。更新字型時，先解除安裝舊版並重新開啟應用程式。

## 自行生成與驗證

```sh
python -m pip install -r requirements.txt
python tools/build.py
python tools/verify.py audit
python tools/verify.py play 94751 30
python tools/verify.py unseen 78251 30
```

編輯 `levels.txt` 可自訂關卡。生成器支援最多 8×8 地圖（邊界為外牆或空白），1～2 個箱子。Python 只用於產生與驗證字型，玩遊戲不需要 Python。
