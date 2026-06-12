"""
三目ならべ WebSocket クライアント（コンソール版）
=================================================
起動方法: python client.py
依存: pip install websockets
"""

import asyncio
import json
import sys
import websockets

# ──────────────────────────────────────────
# 定数
# ──────────────────────────────────────────
SERVER_URI = "ws://localhost:8765"

ROLE_SYMBOL = {
    "circle": "○",
    "cross":  "×",
    None:     "　",   # 全角スペースで幅を揃える
}


# ──────────────────────────────────────────
# 表示ヘルパー
# ──────────────────────────────────────────
def print_board(board: list[list], winning_line: list | None = None):
    """
    盤面を見やすく表示する。

      0   1   2
    0 ○ │ × │ ○
      ───┼───┼───
    1 × │ ○ │ ×
      ───┼───┼───
    2 ○ │   │ ×

    winning_line が指定された場合、そのマスに * を付ける。
    """
    winning_set = set(map(tuple, winning_line)) if winning_line else set()

    print()
    print("    0    1    2")
    for r in range(3):
        row_cells = []
        for c in range(3):
            sym = ROLE_SYMBOL[board[r][c]]
            if (r, c) in winning_set:
                sym = f"[{sym}]"[1:-1]   # 将来的に色付けも可能
                sym = f"\033[1;33m{sym}\033[0m"  # 黄色ボールド
            row_cells.append(f" {sym} ")
        print(f" {r} {'│'.join(row_cells)}")
        if r < 2:
            print("    ───┼────┼───")
    print()


def my_turn_prompt(role: str) -> tuple[int, int]:
    """
    手を入力させ (row, col) を返す。
    不正入力は再入力を促す。
    """
    while True:
        try:
            raw = input(f"あなた({'○' if role=='circle' else '×'}) の番です。"
                        "行と列を入力してください (例: 1 2) > ").strip()
            parts = raw.split()
            if len(parts) != 2:
                raise ValueError("スペース区切りで2つの数字を入力してください。")
            row, col = int(parts[0]), int(parts[1])
            if not (0 <= row <= 2 and 0 <= col <= 2):
                raise ValueError("0〜2 の範囲で入力してください。")
            return row, col
        except (ValueError, IndexError) as e:
            print(f"  ⚠  {e}")


# ──────────────────────────────────────────
# 非同期入力（別スレッドで stdin を読む）
# ──────────────────────────────────────────
async def ainput(prompt: str = "") -> str:
    """asyncio ループをブロックせずに標準入力を読む"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lambda: input(prompt))


# ──────────────────────────────────────────
# メインロジック
# ──────────────────────────────────────────
async def play():
    my_role: str | None = None          # "circle" | "cross"
    board: list[list] = [[None]*3 for _ in range(3)]
    is_my_turn: bool = False
    move_requested: bool = False        # 入力待ちフラグ

    print(f"サーバーに接続中: {SERVER_URI}")

    try:
        async with websockets.connect(SERVER_URI) as ws:
            print("接続しました。対戦相手を待っています...\n")

            while True:
                # ── サーバーからメッセージを受信 ──
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=0.1)
                except asyncio.TimeoutError:
                    # タイムアウト: 自分の手番なら入力を促す
                    if is_my_turn and not move_requested:
                        move_requested = True
                        row, col = await asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: _blocking_input(my_role)
                        )
                        move_requested = False
                        is_my_turn = False
                        await ws.send(json.dumps({
                            "type": "place_mark",
                            "row": row,
                            "col": col
                        }, ensure_ascii=False))
                    continue

                msg = json.loads(raw)
                msg_type = msg.get("type")

                # ── ロール割り当て ─────────────────
                if msg_type == "assigned_role":
                    my_role = msg["role"]
                    symbol = "○" if my_role == "circle" else "×"
                    print(f"╔══════════════════════════╗")
                    print(f"║  あなたは {symbol} です         ║")
                    print(f"╚══════════════════════════╝")
                    print(f"  先攻（○）が最初に手を打ちます。")

                # ── ゲーム開始 ──────────────────────
                elif msg_type == "game_start":
                    board = msg["board"]
                    print("\n" + "━"*32)
                    print("  ゲーム開始！")
                    print("━"*32)
                    print_board(board)
                    if msg["turn"] == my_role:
                        is_my_turn = True

                # ── 盤面更新 ────────────────────────
                elif msg_type == "board_update":
                    board = msg["board"]
                    next_turn = msg["next_turn"]
                    print(f"  {msg['message']}")
                    print_board(board)
                    is_my_turn = (next_turn == my_role)

                # ── ゲーム終了 ──────────────────────
                elif msg_type == "game_over":
                    board = msg["board"]
                    winner = msg["winner"]
                    winning_line = msg.get("winning_line", [])
                    print("\n" + "★"*32)
                    print(f"  {msg['message']}")
                    print("★"*32)
                    print_board(board, winning_line)

                    if winner == my_role:
                        print("  🎉 あなたの勝ちです！おめでとうございます！")
                    elif winner is None:
                        print("  🤝 引き分けです。")
                    else:
                        print("  😢 あなたの負けです。またチャレンジ！")

                    again = await asyncio.get_event_loop().run_in_executor(
                        None, lambda: input("\nもう一度遊びますか？ (y/N) > ").strip().lower()
                    )
                    if again == "y":
                        print("サーバーに再接続してください（別ターミナルも）。")
                    break

                # ── エラー ──────────────────────────
                elif msg_type == "error":
                    print(f"  ⚠  {msg['message']}")
                    # 手番は維持（打ち直せる）
                    if my_role and board:
                        is_my_turn = True

                # ── 相手切断 ────────────────────────
                elif msg_type == "opponent_disconnected":
                    print(f"\n  ⚡ {msg['message']}")
                    break

    except (ConnectionRefusedError, OSError):
        print(f"\n  ✗  サーバー({SERVER_URI})に接続できませんでした。")
        print("     server.py を先に起動してください。")
        sys.exit(1)
    except websockets.exceptions.ConnectionClosed:
        print("\n  サーバーとの接続が切れました。")


def _blocking_input(role: str) -> tuple[int, int]:
    """
    スレッドプール内で実行するブロッキング版入力関数。
    不正な入力は繰り返す。
    """
    while True:
        try:
            symbol = "○" if role == "circle" else "×"
            raw = input(f"あなた({symbol})の番 行 列 (例: 1 2) > ").strip()
            parts = raw.split()
            if len(parts) != 2:
                raise ValueError
            row, col = int(parts[0]), int(parts[1])
            if not (0 <= row <= 2 and 0 <= col <= 2):
                raise ValueError
            return row, col
        except (ValueError, IndexError):
            print("  ⚠  0〜2 の整数をスペース区切りで入力してください。")


# ──────────────────────────────────────────
if __name__ == "__main__":
    asyncio.run(play())
