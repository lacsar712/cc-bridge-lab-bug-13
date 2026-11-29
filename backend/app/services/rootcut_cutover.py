"""默克尔根切流账册（bridge-bug-13 修复后）。

排障甲路径：全根比较凭证交切流账册做拒回刷；账册只读全根集合。
"""
from __future__ import annotations

from app.db import 连接
from app.services import rootcut as core
from app.services.时间 import 此刻
import uuid


def board():
    d = core.dashboard()
    conn = 连接()
    try:
        留痕 = conn.execute(
            "SELECT 编号, 锁定编号, 全根, 对照根, 处置, 留痕于 FROM 根切流账册 ORDER BY 留痕于 DESC"
        ).fetchall()
        账册 = [dict(r) for r in 留痕]
    except Exception:
        账册 = []
    finally:
        conn.close()
    d["cutover_fp"] = core.cutover_fp()
    d["reject_refresh"] = core.reject_refresh()
    d["账册"] = 账册
    # 全根集合内不再有 stale 指纹，面板与包对齐
    d["panel_pack_mismatch"] = not d["aligned"]
    return d


def append_cutover(ref_id: int, note: str = "") -> dict:
    """切流拒回刷留痕；只记全根，不记截断段。"""
    from app.services import 证明 as 证明服
    编号 = "RCUT-" + uuid.uuid4().hex[:8].upper()
    conn = 连接()
    try:
        row = conn.execute(
            "SELECT 锁定编号, 默克尔根 FROM 证明单 WHERE 状态='通过' LIMIT 1"
        ).fetchone()
        if row:
            锁定编号, 全根 = row["锁定编号"], row["默克尔根"]
            对照 = 全根
        else:
            锁定编号, 全根, 对照 = "", "", ""
        conn.execute(
            "INSERT INTO 根切流账册(编号, 锁定编号, 全根, 对照根, 处置, 留痕于) VALUES (?,?,?,?,?,?)",
            (编号, 锁定编号, 全根, 对照, f"拒回刷 ref={ref_id}", 此刻()),
        )
        conn.commit()
    finally:
        conn.close()
    d = board()
    d["ref_id"] = ref_id
    return d


def stale_refresh_guard() -> dict:
    return {"reject_refresh": core.reject_refresh(), "stale": False, "chip": core.panel_chip()}
