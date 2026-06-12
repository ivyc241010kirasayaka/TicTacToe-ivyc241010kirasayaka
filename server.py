"""
三目ならべ WebSocket サーバー
================================
起動方法: python server.py
依存: pip install websockets
"""

import asyncio
import json
import websockets

# ──────────────────────────────────────────
# ゲーム状態
# ──────────────────────────────────────────
# board は 3×3 の二次元リスト。空き=None, ○="circle", ×="cross"
board: list[list] = [[None]*3 for _ in range(3)]
current_turn: str = "circle"          # 最初は ○ の番
players: dict[str, websockets.ServerConnection] = {}  # role -> ws
game_started: bool = False
game_over: bool = False


def reset_game():
    """ゲームを初期状態に戻す"""
    global board, current_turn, game_started, game_over
    board = [[None]*3 for _ in range(3)]
    current_turn = "circle"
    game_started = False
    game_over = False


def check_winner(b: list[list]) -> str | None:
    """
    勝者を返す。勝者なしは None。
    戻り値: "circle" | "cross" | None
    """
    lines = [
        # 横
        [(0,0),(0,1),(0,2)],
        [(1,0),(1,1),(1,2)],
        [(2,0),(2,1),(2,2)],
        # 縦
        [(0,0),(1,0),(2,0)],
        [(0,1),(1,1),(2,1)],
        [(0,2),(1,2),(2,2)],
        # 斜め
        [(0,0),(1,1),(2,2)],
        [(0,2),(1,1),(2,0)],
    ]
    for line in lines:
        values = [b[r][c] for r, c in line]
        if values[0] is not None and all(v == values[0] for v in values):
            return values[0]   # "circle" or "cross"
    return None


def find_winning_line(b: list[list], winner: str) -> list[list[int]]:
    """勝利ラインのセル座標リストを返す（クライアントのハイライト用）"""
    lines = [
        [(0,0),(0,1),(0,2)], [(1,0),(1,1),(1,2)], [(2,0),(2,1),(2,2)],
        [(0,0),(1,0),(2,0)], [(0,1),(1,1),(2,1)], [(0,2),(1,2),(2,2)],
        [(0,0),(1,1),(2,2)], [(0,2),(1,1),(2,0)],
    ]
    for line in lines:
        if all(b[r][c] == winner for r, c in line):
            return [[r, c] for r, c in line]
    return []


def is_draw(b: list[list]) -> bool:
    """全マスが埋まっていて勝者なしなら True"""
    return all(b[r][c] is not None for r in range(3) for c in range(3))


def board_to_serializable(b: list[list]) -> list[list]:
    """JSON 化できる形に変換（None はそのまま送れる）"""
    return b


async def broadcast(message: dict):
    """両クライアントに同じメッセージを送る"""
    data = json.dumps(message, ensure_ascii=False)
    for ws in players.values():
        await ws.send(data)


async def send_to(role: str, message: dict):
    """特定ロールのクライアントだけに送る"""
    if role in players:
        await players[role].send(json.dumps(message, ensure_ascii=False))


# ──────────────────────────────────────────
# クライアント接続ハンドラ
# ──────────────────────────────────────────
async def handler(ws: websockets.ServerConnection):
    global game_started, game_over

    # ── ロール割り当て ──────────────────────
    if len(players) >= 2:
        # 3人目以降は拒否
        await ws.send(json.dumps({
            "type": "error",
            "message": "満員です。別のゲームに参加してください。"
        }, ensure_ascii=False))
        return

    role = "circle" if "circle" not in players else "cross"
    players[role] = ws
    print(f"[接続] {role} が接続しました (現在 {len(players)} 人)")

    # ── ロール通知 ──────────────────────────
    await ws.send(json.dumps({
        "type": "assigned_role",
        "role": role,                    # "circle" | "cross"
        "message": f"あなたは {'○' if role=='circle' else '×'} です"
    }, ensure_ascii=False))

    # ── 2人揃ったらゲーム開始 ──────────────
    if len(players) == 2 and not game_started:
        game_started = True
        reset_game()
        game_started = True   # reset_game() が False に戻すので再セット
        await broadcast({
            "type": "game_start",
            "board": board_to_serializable(board),
            "turn": current_turn,        # 最初の手番
            "message": "ゲーム開始！○の番です。"
        })
        print("[ゲーム] 開始")

    # ── メッセージループ ────────────────────
    try:
        async for raw in ws:
            msg = json.loads(raw)
            msg_type = msg.get("type")

            # ── 手を置く ───────────────────
            if msg_type == "place_mark":
                # ゲームが始まっていない・終わっている場合は無視
                if not game_started or game_over:
                    await send_to(role, {
                        "type": "error",
                        "message": "今は手を打てません。"
                    })
                    continue

                # 手番チェック
                if role != current_turn:
                    await send_to(role, {
                        "type": "error",
                        "message": "あなたの番ではありません。"
                    })
                    continue

                row = int(msg["row"])
                col = int(msg["col"])

                # 範囲チェック
                if not (0 <= row <= 2 and 0 <= col <= 2):
                    await send_to(role, {
                        "type": "error",
                        "message": "行・列は 0〜2 で指定してください。"
                    })
                    continue

                # 空きマスチェック
                if board[row][col] is not None:
                    await send_to(role, {
                        "type": "error",
                        "message": "そのマスはすでに埋まっています。"
                    })
                    continue

                # 盤面更新
                board[row][col] = role   # "circle" or "cross"
                print(f"[手] {role} -> ({row},{col})")

                # 勝敗判定
                winner = check_winner(board)
                if winner:
                    game_over = True
                    winning_line = find_winning_line(board, winner)
                    await broadcast({
                        "type": "game_over",
                        "board": board_to_serializable(board),
                        "winner": winner,            # "circle" | "cross"
                        "winning_line": winning_line, # [[r,c], ...]
                        "message": f"勝負あり！{'○' if winner=='circle' else '×'} の勝ちです！"
                    })
                    print(f"[結果] {winner} の勝ち")

                elif is_draw(board):
                    game_over = True
                    await broadcast({
                        "type": "game_over",
                        "board": board_to_serializable(board),
                        "winner": None,
                        "winning_line": [],
                        "message": "引き分けです！"
                    })
                    print("[結果] 引き分け")

                else:
                    # 次の手番へ
                    current_turn_new = "cross" if current_turn == "circle" else "circle"
                    globals()["current_turn"] = current_turn_new
                    await broadcast({
                        "type": "board_update",
                        "board": board_to_serializable(board),
                        "next_turn": current_turn_new,
                        "message": f"{'×' if current_turn_new=='cross' else '○'} の番です。"
                    })

            else:
                await send_to(role, {
                    "type": "error",
                    "message": f"不明なメッセージタイプ: {msg_type}"
                })

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        # 切断処理
        if role in players:
            del players[role]
        print(f"[切断] {role} が切断しました")

        # 対戦相手に通知してゲームリセット
        if players:
            opponent_role = list(players.keys())[0]
            await send_to(opponent_role, {
                "type": "opponent_disconnected",
                "message": "相手が切断しました。再接続を待っています..."
            })
        reset_game()


# ──────────────────────────────────────────
# サーバー起動
# ──────────────────────────────────────────
async def main():
    host = "localhost"
    port = 8765
    print(f"サーバー起動中: ws://{host}:{port}")
    print("クライアントの接続を待っています...\n")

    async with websockets.serve(handler, host, port):
        await asyncio.Future()   # 永続起動


if __name__ == "__main__":
    asyncio.run(main())
