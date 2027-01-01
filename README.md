# BoxFont

**A playable Sokoban game inside a TrueType font.** Install one font, press any printable ASCII key to start, and move boxes with WASD. No game executable, JavaScript, or internet connection required.

[繁體中文](README.zh-TW.md) · [Download BoxFont.ttf](https://github.com/changrun1/BoxFont/releases/latest/download/BoxFont.ttf)

![BoxFont rendered by HarfBuzz: type x to start; type ddss to push the box](assets/demo.png)

*The two boards above are renderings of the actual font, not an external game engine.*

## Play

1. Download and install `BoxFont.ttf`.
   - Windows: right-click the file → **Install**.
   - macOS: double-click the file → **Install Font** in Font Book. Mac gameplay has not been tested yet.
2. Open Microsoft Word (restart it after installing the font). Choose **BoxFont**, 18–24 pt.
3. Press any printable ASCII key to begin level 1, or type **1**–**5** to choose a level directly. Use an English keyboard.

You can also paste this URL into Chrome or Edge's address bar after installing the font. The page works offline and contains only an HTML text area, no JavaScript:

```text
data:text/html,<textarea autofocus spellcheck=false style="font:24pt BoxFont;width:95vw;height:90vh">
```

| Key | Action |
| --- | --- |
| Any printable ASCII key | Start level 1 when the input is empty |
| 1–5 | Start or restart a specific level |
| W A S D | Move up, left, down, right (uppercase or lowercase) |
| Backspace | Undo the last input |
| Copy the original text | Save your game, e.g. `1ddss`; paste it back and apply BoxFont to resume |

Push all boxes onto the circular targets to clear a level. The first non-level key starts level 1 without moving; other printable non-movement keys are ignored after starting. A game supports up to 400 input turns; further movement inputs are displayed as letters. Non-character keys such as Shift, Escape and the arrow keys cannot be detected by a font. Separate text shaping runs may behave differently. Start another level by typing its number.

## How it works

The OpenType **GSUB** table is the game engine. A starting key or level number expands into a sequence of tile glyphs. Each movement consumes a key, propagates its direction through the board, tests local neighbors for a legal move or push, updates the affected cells, and checks the win condition. Finally, position substitutions arrange the glyphs into the visible game board.

There is **no complete-board-state enumeration**. The same seven lookup stages (75 rules in total) are reused for each of the 400 turns, regardless of how many maps are included. Only the current board is represented in the shaping buffer.

A text editor needs to apply OpenType's `ccmp` feature to Latin text. Undo and saves work because shaping recomputes the result from the raw character sequence.

## Compatibility

| Environment | Status |
| --- | --- |
| Microsoft Word 16 on Windows | Tested using programmatic text input |
| Chrome / Edge on Windows | Tested offline, with JavaScript disabled |
| HarfBuzz | Tested against an independent Sokoban simulator, including randomly generated unseen maps |
| Traditional Win32 or RichEdit text fields | Not supported in tests |
| macOS, iOS, Android, Firefox, LibreOffice | Not verified |

If the font is installed but the preview does not appear, fully close and reopen the application. When updating, uninstall the earlier font before installing the new one. Version 1.2 starts from any printable ASCII character and preserves the literal BoxFont font-picker preview. Version 1.1 enlarged ordinary letters.

## Build and verify

The included font is ready to use; **Python is only required to build or validate it yourself**, not to play.

```sh
python -m pip install -r requirements.txt
python tools/build.py
python tools/verify.py audit
python tools/verify.py play 94751 30
python tools/verify.py unseen 78251 30
```

Edit `levels.txt` to change the maps. The generator accepts 6×6–8×8 maps (up to 8×8; the last row and column must be external walls or outside space) with one or two boxes. The independent simulator checks board layouts after both legal and illegal moves and verifies wins and undo.

The font contains a bounded 400-turn shaping program, not an unbounded general-purpose game engine.
