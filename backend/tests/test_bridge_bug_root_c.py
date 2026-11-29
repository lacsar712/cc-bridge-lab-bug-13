"""bridge-bug-13-根截断比较 · 红测丙：争用占坑层。

争用失败测：双核验互盖截断比较，这支也红。
核验的「查已有 → 插入」必须在同一立即事务里占坑并复查，
并发双请求只准一条通过，另一条以幂等冲突拒回，不得互盖出两张通过证明。
"""
import json
import threading
from pathlib import Path

import pytest

from app.db import 连接
from app.services import 证明 as 证明服

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "fixtures"
见证 = "witness-rootcut-abcdefghijklmnopqrstuvwxyz0123456789"


def _碰撞夹具() -> dict:
    return json.loads((FIX / "锁定样例_根碰撞.json").read_text(encoding="utf-8"))


async def _登录(client):
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


async def _装载一条(client, 序号: int) -> str:
    item = _碰撞夹具()["锁定列表"][序号]
    r = await client.post("/api/locks/manual", json={
        "走廊编号": "CR-ETH-BSC",
        "源交易哈希": item["源交易哈希"],
        "金额": item["金额"],
        "资产符号": item["资产符号"],
        "锁定高度": item["锁定高度"],
    })
    assert r.status == 200, await r.text()
    return (await r.json())["编号"]


@pytest.mark.asyncio
async def test_并发双核验不得互盖(app_client):
    """两条线程同时核验同一锁定：恰好一条通过，另一条幂等拒回。"""
    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根甲 = data["根列表"][0]["默克尔根"]
        锁 = await _装载一条(client, 0)

        结果: list[dict] = []
        开始 = threading.Event()

        def _核验员():
            开始.wait()
            try:
                out = 证明服.核验(
                    {"锁定编号": 锁, "默克尔根": 根甲, "见证摘要": 见证, "通过": True},
                    "并发值班",
                )
                结果.append({"ok": True, "编号": out["编号"]})
            except ValueError as exc:
                结果.append({"ok": False, "错": str(exc)})
            except Exception as exc:  # pragma: no cover - 实现层错误也要红
                结果.append({"ok": False, "错": f"{type(exc).__name__}:{exc}"})

        t1 = threading.Thread(target=_核验员)
        t2 = threading.Thread(target=_核验员)
        t1.start(); t2.start()
        开始.set()
        t1.join(timeout=30); t2.join(timeout=30)

        assert len(结果) == 2
        通过数 = sum(1 for x in 结果 if x["ok"])
        assert 通过数 == 1, f"双核验互盖，通过数={通过数}，结果={结果}"

        conn = 连接()
        try:
            n = conn.execute(
                "SELECT COUNT(*) AS c FROM 证明单 WHERE 锁定编号=? AND 状态='通过'", (锁,)
            ).fetchone()["c"]
            assert n == 1, f"库里通过证明 {n} 张，占坑失效"
            行 = conn.execute(
                "SELECT 默克尔根 FROM 证明单 WHERE 锁定编号=?", (锁,)
            ).fetchone()
            assert 行["默克尔根"] == 根甲, "占坑键/落库根被截断"
        finally:
            conn.close()
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_接口层同前缀异根双请求不得双绿(app_client):
    """HTTP 双请求并发同前缀异全根：截断占坑把异根当同票，缺陷下双绿互盖。

    修后全根占坑：只准一条 200，另一条 400 幂等/撞车拒回。
    """
    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根甲, 根乙 = data["根列表"][0]["默克尔根"], data["根列表"][1]["默克尔根"]
        assert 根甲[:18] == 根乙[:18] and 根甲 != 根乙
        锁 = await _装载一条(client, 1)
        body1 = {"锁定编号": 锁, "默克尔根": 根甲, "见证摘要": 见证, "通过": True}
        body2 = {"锁定编号": 锁, "默克尔根": 根乙, "见证摘要": 见证, "通过": True}

        r1, r2 = await async_gather(
            client.post("/api/proofs/verify", json=body1),
            client.post("/api/proofs/verify", json=body2),
        )
        码 = sorted([r1.status, r2.status])
        assert 码 == [200, 400], f"双请求状态 {码}，截断占坑把异根当同票双绿"
        # 存活那张必须是完整根，不是截断段
        rows = (await (await client.get("/api/proofs?锁定编号=" + 锁)).json())["列表"]
        通过 = [x for x in rows if x["状态"] == "通过"]
        assert len(通过) == 1
        assert 通过[0]["默克尔根"] in (根甲, 根乙)
        assert len(通过[0]["默克尔根"]) > 18
    finally:
        await client.close()


async def async_gather(*coros):
    import asyncio
    return await asyncio.gather(*coros)


@pytest.mark.asyncio
async def test_同票全根占坑键与落库串一致(app_client):
    """修后同票条：全根串与占坑键一致；二次核验走幂等拒回而非互盖。"""
    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根丁 = data["根列表"][3]["默克尔根"]
        锁 = await _装载一条(client, 3)
        r1 = await client.post("/api/proofs/verify", json={
            "锁定编号": 锁, "默克尔根": 根丁, "见证摘要": 见证, "通过": True,
        })
        assert r1.status == 200
        r2 = await client.post("/api/proofs/verify", json={
            "锁定编号": 锁, "默克尔根": 根丁, "见证摘要": 见证, "通过": True,
        })
        assert r2.status == 400
        联 = await (await client.get("/api/proofs/root-tracks")).json()
        行 = [x for x in 联["轨道"] if x["锁定编号"] == 锁][0]
        assert 行["占坑键"] == 行["全根"] == 根丁
    finally:
        await client.close()
