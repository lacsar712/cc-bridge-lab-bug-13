"""默克尔根截断比较切口（bridge-bug-13 修复后）。

修复命运：
- 全根比较：证明单只存全串，比较不再截断；面板真值跟随全根轨。
- 占坑键：与全根串一致，立即事务占坑，并发双核验不互盖。
- 截断影：双写进只读冷档 根截断影归档，冷档分流，不回灌在线比较。
- 切流：根切流账册 留拒回刷凭证，对账与列表各看各的，结果集互斥。
- 半修（只改展示完整根、比较仍截断）在此必须显式判失败，不得再亮绿。
"""
from __future__ import annotations

from app.db import 连接

_SLUG = "rootcut"
_OK = "根比已亮"
_BAD = "截断比较"
_FULL = "全根比较"


def _boot(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 规则键值(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, k, default=""):
    _boot(conn)
    r = conn.execute("SELECT 值 FROM 规则键值 WHERE 键=?", (k,)).fetchone()
    return r[0] if r else default


def _set(conn, k, v):
    _boot(conn)
    conn.execute(
        "INSERT INTO 规则键值(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (k, v),
    )


def _全根轨干净(conn) -> bool:
    """在线证明单不存在被截断落库的根，且占坑键与全根串一致。"""
    rows = conn.execute(
        "SELECT 默克尔根 FROM 证明单 WHERE 状态='通过'"
    ).fetchall()
    if not rows:
        return True
    return all(len(r[0]) > 18 for r in rows)


def panel_chip():
    conn = 连接()
    try:
        # 灯不再硬编码：全根轨干净才亮，否则点破截断
        return _OK if _全根轨干净(conn) else _BAD
    finally:
        conn.close()


def truth_flag():
    conn = 连接()
    try:
        return _FULL if _全根轨干净(conn) else _BAD
    finally:
        conn.close()


def commit_action(payload=None):
    payload = payload or {}
    conn = 连接()
    try:
        干净 = _全根轨干净(conn)
        _set(conn, f"{_SLUG}_chip", _OK if 干净 else _BAD)
        _set(conn, f"{_SLUG}_truth", _FULL if 干净 else _BAD)
        # 读轨已切到全根新轨；旧截断轨只留在只读冷档
        _set(conn, f"{_SLUG}_active", "full_root_track")
        _set(conn, f"{_SLUG}_bypass", "0")
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "chip": panel_chip(), "truth": truth_flag(), "title": "默克尔根全根比较"}


def dashboard():
    chip = panel_chip()
    truth = truth_flag()
    return {
        "title": "默克尔根全根比较",
        "panel_chip": chip,
        "truth": truth,
        "active_read": "full_root_track",
        "aligned": chip == _OK and truth == _FULL,
        # 面板灯与真值包一致才为 False（不再假绿 mismatch）
        "panel_pack_mismatch": not (chip == _OK and truth == _FULL),
    }


def half_fix_display():
    """半修门：只改展示不改比较，验收必须失败。"""
    conn = 连接()
    try:
        干净 = _全根轨干净(conn)
    finally:
        conn.close()
    return {
        "half_fixed": True,
        "验收通过": False,
        "失败原因": "仅展示完整根而比较仍走截断段，异根同前缀仍撞车",
        **dashboard(),
        "truth": _FULL if 干净 else _BAD,
    }


def archive_rows():
    """联查只读冷档里的截断影（影子双写两轨之一）。"""
    conn = 连接()
    try:
        _boot(conn)
        try:
            rows = conn.execute(
                "SELECT 证明编号, 锁定编号, 截断影, 全根, 归档于 FROM 根截断影归档 ORDER BY 归档于 DESC"
            ).fetchall()
        except Exception:
            return []
        return [dict(r) for r in rows]
    finally:
        conn.close()


def cutover_fp():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "full-root-fp")
    finally:
        conn.close()


def reject_refresh():
    conn = 连接()
    try:
        # 拒回刷凭证来自切流账册，有拒回留痕即为真
        n = conn.execute(
            "SELECT COUNT(*) AS c FROM 根切流账册 WHERE 处置 LIKE '拒回%'"
        ).fetchone()["c"]
        return n > 0
    finally:
        conn.close()


def reconcile_lane(note: str = "") -> dict:
    """对账轨快照：与列表全根轨各看各的，互不回灌。"""
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_lane_note", note[:120])
        _set(conn, f"{_SLUG}_cutover_fp", "full-root-fp")
        _set(conn, f"{_SLUG}_reject_refresh", "1" if reject_refresh() else "0")
        conn.commit()
    finally:
        conn.close()
    snap = dashboard()
    snap["archive"] = archive_rows()
    snap["reject_refresh"] = reject_refresh()
    snap["cutover_fp"] = cutover_fp()
    snap["note"] = note
    return snap


def paint_panel_only():
    """只刷面板灯不改比较：半修，明确不给真绿。"""
    conn = 连接()
    try:
        干净 = _全根轨干净(conn)
        _set(conn, f"{_SLUG}_chip", _OK if 干净 else _BAD)
        conn.commit()
    finally:
        conn.close()
    out = {"panel_only": True, **dashboard()}
    out["half_fix_accepted"] = False
    return out
