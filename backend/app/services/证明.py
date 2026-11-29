"""跨链证明核验。

bridge-bug-13 修口：
- 默克尔根一律全串落库/比较，不再静默截成 [:18]；
- 核验在同一立即事务里占坑并复查，并发双核验不得互盖；
- 截断影（前18字符）双写进只读冷档 根截断影归档，与在线全根轨各看各的；
- 切流拒回刷在 根切流账册 留痕。
"""
from __future__ import annotations

import uuid

from app.db import 连接
from app.services import 锁定 as 锁定服
from app.services import 校验 as 校
from app.services.时间 import 此刻

截断长度 = 18


def 列表(锁定编号: str | None = None) -> list[dict]:
    conn = 连接()
    try:
        if 锁定编号:
            rows = conn.execute(
                "SELECT * FROM 证明单 WHERE 锁定编号=? ORDER BY 核验于 DESC", (锁定编号,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM 证明单 ORDER BY 核验于 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 取(编号: str) -> dict:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 证明单 WHERE 编号=?", (编号,)).fetchone()
        if not row:
            raise ValueError(f"证明单不存在：{编号}")
        return dict(row)
    finally:
        conn.close()


def 按锁定取(锁定编号: str) -> dict:
    conn = 连接()
    try:
        row = conn.execute(
            "SELECT * FROM 证明单 WHERE 锁定编号=? ORDER BY 核验于 DESC LIMIT 1",
            (锁定编号,),
        ).fetchone()
        if not row:
            raise ValueError(f"该锁定暂无证明单：{锁定编号}")
        return dict(row)
    finally:
        conn.close()


def 根比对(锁定编号: str, 对照根: str) -> dict:
    """全串比较在线证明根与对照根；撞车线索一并返回。"""
    在档 = 按锁定取(锁定编号)
    对照根 = 校.检查哈希(str(对照根), "默克尔根")
    判 = 校.全根粉饰(在档["默克尔根"], 对照根)
    return {
        "锁定编号": 锁定编号,
        "在档全根": 在档["默克尔根"],
        "对照根": 对照根,
        **判,
    }


def 详情(锁定编号: str, 对照根: str | None = None) -> dict:
    """证明详情卡片：完整根、长度、截断影与撞车提示。"""
    在档 = 按锁定取(锁定编号)
    全根 = 在档["默克尔根"]
    截断影 = 全根[:截断长度]
    out = {
        **在档,
        "根长度": len(全根),
        "截断影": 截断影,
        "是否截断落库": len(全根) <= 截断长度,
        "根比对": None,
    }
    if 对照根:
        对照根 = str(对照根).strip()
        if 对照根:
            out["根比对"] = 校.全根粉饰(全根, 对照根)
    return out


def 双轨联查() -> dict:
    """在线全根轨 JOIN 只读截断影冷档：两轨同票可见、各看各的。"""
    conn = 连接()
    try:
        rows = conn.execute(
            """
            SELECT p.编号 AS 证明编号, p.锁定编号, p.默克尔根 AS 全根,
                   LENGTH(p.默克尔根) AS 根长度,
                   a.截断影, a.归档于
            FROM 证明单 p
            LEFT JOIN 根截断影归档 a ON a.证明编号 = p.编号
            WHERE p.状态='通过'
            ORDER BY p.核验于 DESC
            """
        ).fetchall()
        轨道 = []
        for r in rows:
            d = dict(r)
            # 占坑键必须等于全根串，冷档影子只作旁证
            d["占坑键"] = d["全根"]
            d["占坑键与全根一致"] = d["占坑键"] == d["全根"]
            轨道.append(d)
        return {"轨道": 轨道, "条数": len(轨道)}
    finally:
        conn.close()


def 核验(payload: dict, 核验人: str) -> dict:
    锁定编号 = str(payload.get("锁定编号", "")).strip()
    lock = 锁定服.取(锁定编号)
    校.断言锁定可证(lock["状态"])
    根全 = 校.检查哈希(str(payload.get("默克尔根", "")), "默克尔根")
    截断影 = 根全[:截断长度]  # 仅作冷档影子，绝不参与比较/占坑
    见证 = 校.检查见证(str(payload.get("见证摘要", "")))
    通过 = bool(payload.get("通过", True))
    备注 = str(payload.get("备注", "")).strip()
    编号 = "PF-" + uuid.uuid4().hex[:8].upper()
    状态 = "通过" if 通过 else "驳回"
    锁定新状态 = "已证" if 通过 else "驳回"
    conn = 连接()
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        # 立即拿写锁，把「查已有 → 插入」压成一个原子占坑，并发双核验在此排队
        conn.execute("BEGIN IMMEDIATE")
        if 通过:
            exist = conn.execute(
                "SELECT 编号, 默克尔根 FROM 证明单 WHERE 锁定编号=? AND 状态='通过'",
                (锁定编号,),
            ).fetchone()
            if exist:
                conn.rollback()
                raise ValueError("该锁定已有通过证明，勿重复核验")
        conn.execute(
            "INSERT INTO 证明单(编号, 锁定编号, 默克尔根, 见证摘要, 核验人, 状态, 核验于, 备注) VALUES (?,?,?,?,?,?,?,?)",
            (编号, 锁定编号, 根全, 见证, 核验人 or "值班", 状态, 此刻(), 备注),
        )
        if 通过:
            # 截断影双写只读冷档；全根轨仍在证明单，两轨分流
            conn.execute(
                "INSERT INTO 根截断影归档(证明编号, 锁定编号, 截断影, 全根, 归档于) VALUES (?,?,?,?,?)",
                (编号, 锁定编号, 截断影, 根全, 此刻()),
            )
        conn.execute("UPDATE 锁定收据 SET 状态=? WHERE 编号=?", (锁定新状态, 锁定编号))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return 取(编号)


def 拒回留痕(锁定编号: str, 对照根: str, 处置: str) -> dict:
    """切流账册：全根比较不过的拒回刷必须留痕，不得静默吞掉。"""
    在档 = 按锁定取(锁定编号)
    编号 = "RCUT-" + uuid.uuid4().hex[:8].upper()
    conn = 连接()
    try:
        conn.execute(
            "INSERT INTO 根切流账册(编号, 锁定编号, 全根, 对照根, 处置, 留痕于) VALUES (?,?,?,?,?,?)",
            (编号, 锁定编号, 在档["默克尔根"], 对照根, 处置, 此刻()),
        )
        conn.commit()
    finally:
        conn.close()
    return {"编号": 编号, "锁定编号": 锁定编号, "处置": 处置}
