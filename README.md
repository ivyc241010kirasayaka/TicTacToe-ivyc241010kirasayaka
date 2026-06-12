# 三目ならべ WebSocket ゲーム

Python の `websockets` ライブラリを使ったクライアント・サーバー型の○×ゲームです。  
授業でのプロトコル設計学習を目的としています。

## ファイル構成

```
tictactoe/
├── server.py   # サーバー（勝敗判定・状態管理）
├── client.py   # クライアント（コンソール UI）
└── README.md   # このファイル
```

## 動かし方

```bash
# 1. ライブラリのインストール（初回のみ）
pip install websockets

# 2. サーバーを起動
python server.py

# 3. 別ターミナルで1人目のクライアント
python client.py   # → 「あなたは ○ です」と表示

# 4. さらに別ターミナルで2人目のクライアント
python client.py   # → 「あなたは × です」と表示
# → 2人揃った瞬間にゲーム開始！
```

---

## プロトコル仕様（JSON）

### 設計の原則
- 全メッセージに `"type"` フィールドを持たせ、受け取った側が何をすべきか判断できるようにする
- 盤面はサーバーが「真」を持ち、クライアントは毎回送られてきた board を表示するだけ
- クライアントは「どこに置きたい」だけをサーバーに送り、結果はサーバーが判断して返す

---

### クライアント → サーバー

#### `place_mark`（手を置く）

```json
{
  "type": "place_mark",
  "row": 1,
  "col": 2
}
```

| フィールド | 型  | 説明           |
|-----------|-----|----------------|
| row       | int | 行 (0〜2)      |
| col       | int | 列 (0〜2)      |

---

### サーバー → クライアント

#### `assigned_role`（ロール割り当て）
接続直後に1度だけ送られる。

```json
{
  "type": "assigned_role",
  "role": "circle",
  "message": "あなたは ○ です"
}
```

| フィールド | 型     | 値                      |
|-----------|--------|-------------------------|
| role      | string | `"circle"` または `"cross"` |
| message   | string | 表示用メッセージ          |

---

#### `game_start`（ゲーム開始）
2人揃ったら両クライアントへ送られる。

```json
{
  "type": "game_start",
  "board": [[null,null,null],[null,null,null],[null,null,null]],
  "turn": "circle",
  "message": "ゲーム開始！○の番です。"
}
```

| フィールド | 型        | 説明                          |
|-----------|-----------|-------------------------------|
| board     | 3×3 array | null / "circle" / "cross"     |
| turn      | string    | 最初に打つロール               |

---

#### `board_update`（盤面更新）
誰かが手を打つたびに両クライアントへ送られる。

```json
{
  "type": "board_update",
  "board": [["circle",null,null],[null,"cross",null],[null,null,null]],
  "next_turn": "cross",
  "message": "× の番です。"
}
```

---

#### `game_over`（ゲーム終了）
勝敗または引き分けが確定したら両クライアントへ送られる。

```json
{
  "type": "game_over",
  "board": [["circle","circle","circle"],["cross","cross",null],[null,null,null]],
  "winner": "circle",
  "winning_line": [[0,0],[0,1],[0,2]],
  "message": "勝負あり！○ の勝ちです！"
}
```

| フィールド    | 型        | 説明                                |
|-------------|-----------|-------------------------------------|
| winner      | string/null | 勝者ロール。引き分けの場合は `null` |
| winning_line | array    | 勝利ラインのセル座標 `[[r,c], ...]` |

---

#### `error`（エラー通知）
不正な操作（手番違い・埋まっているマスなど）をしたクライアントのみに送られる。

```json
{
  "type": "error",
  "message": "そのマスはすでに埋まっています。"
}
```

---

#### `opponent_disconnected`（相手切断）

```json
{
  "type": "opponent_disconnected",
  "message": "相手が切断しました。再接続を待っています..."
}
```

---

## 課題：自分で改造してみよう

1. **再戦機能**  
   ゲーム終了後に両者が "再戦" と送ったらリセットするメッセージ (`rematch_request` / `rematch_accepted`) を設計・実装せよ。

2. **観戦モード**  
   3人目以降の接続を「観戦者」として受け入れ、盤面更新を送るよう改造せよ。

3. **タイムアウト**  
   30秒以内に手を打たなかったら相手の勝ちにする機能を追加せよ。

4. **GUI クライアント**  
   `tkinter` または `pygame` を使ってマウス操作できるクライアントを作れ。  
   プロトコル（JSON）はそのまま流用できる。

---

## 盤面の座標

```
    col: 0   1   2
row 0:   ○ │ × │ ○
         ───┼───┼───
row 1:   × │ ○ │ ×
         ───┼───┼───
row 2:   ○ │   │ ×
```

入力例: `1 2` → 1行・2列のマス
