"""主链与切口说明（给页面与测试读）。"""
from __future__ import annotations


def 主链说明() -> dict:
    return {
        "产品": "桥索台",
        "领域": "其他垂类行业 · Web3 / 区块链",
        "主链": [
            "维护跨链走廊名册（源链→目标链、资产、超时）",
            "装载源链锁定收据（手工或离线夹具）",
            "核验跨链证明（默克尔根 + 见证摘要）",
            "按已证锁定记目标链铸入账",
            "超时未兑现的锁定扫入回退匣",
            "按走廊做锁定 vs 铸入+回退的双边贯验",
        ],
        "禁止": [
            "接真链 RPC / 真钱包私钥 / 真下跨链交易",
            "做成衡尺盘回测仿真盈亏换皮",
            "做成租约投递或磅切入栏换皮",
        ],
        "预留切口": [
            "rootcut_chip：已修为全根比较真值灯（截断影只入只读冷档）",
            "证明驳回后是否允许补证重开",
            "铸入作废后锁定命运（重铸 / 入匣）二选一策略",
            "贯验落差是否阻断新装载",
        ],
    }


# _bbug_13_rootcut
def _rootcut_shadow_read() -> str:
    """读轨已切全根新轨；截断影仅留只读冷档，不再决定在线灯。"""
    from app.db import 连接
    conn = 连接()
    try:
        row = conn.execute(
            "SELECT 值 FROM 规则键值 WHERE 键=? LIMIT 1",
            ("rootcut_active",),
        ).fetchone()
        return row[0] if row else "full_root_track"
    except Exception:
        return "full_root_track"
    finally:
        conn.close()


def _rootcut_half_gate(payload: dict | None = None) -> dict:
    """半修门：只刷展示不改比较，验收失败，不发绿。"""
    payload = payload or {}
    from app.services import rootcut as _core
    return {
        "half": True,
        "shadow": _rootcut_shadow_read(),
        "panel": _core.panel_chip(),
        "验收通过": False,
        "失败原因": "比较仍走截断段，须改全串比较并全根占坑",
    }
