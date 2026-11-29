"""默克尔根双写两轨（bridge-bug-13 修复后）。

排障乙路径：截断影交只读归档做双写两轨；在线轨读全根集合，冷档只存影子。
"""
from __future__ import annotations

from app.db import 连接
from app.services import rootcut as core


def _冷档条数() -> int:
    conn = 连接()
    try:
        try:
            return conn.execute("SELECT COUNT(*) AS c FROM 根截断影归档").fetchone()["c"]
        except Exception:
            return 0
    finally:
        conn.close()


def dual_board():
    d = core.dashboard()
    d["dual_chip"] = core.panel_chip()
    d["archive_count"] = _冷档条数()
    d["archive"] = core.archive_rows()
    return d


def apply_dualwrite(note: str = "") -> dict:
    core.reconcile_lane(note or "dualwrite")
    out = dual_board()
    out["truth"] = core.truth_flag()
    # 影子只进冷档，在线灯仍由全根轨决定，不再只刷面板
    out["panel_pack_mismatch"] = not out["aligned"]
    return out


def mirror_live_flag(live: str = "") -> dict:
    # 在线全根旗标与影子旗标分流：影子不回灌，mismatch 仅在真值未对齐时出现
    aligned = core.truth_flag() == "全根比较"
    return {
        "live_flag": live or core.truth_flag(),
        "dual_chip": core.panel_chip(),
        "mismatch": not aligned,
    }
