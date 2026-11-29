"""bridge-bug-13-根截断比较 · 红测乙：占坑粉饰层 + 截断影归档。

失败测乙：校验把截断影误标全根绿，这支再红。
要求：
- 全根灯只能在全串相等时绿；截断相同但全根不同必须红灯并标截断撞车。
- 核验时全根串与占坑键一致（占坑键不得再用截断段）。
- 截断影双写进只读归档，联查同时给全根集合与截断影集合，两轨互斥各看各的。
- 归档只读：对归档表写/改必须被拒。
"""
import json
from pathlib import Path

import pytest

from app.services import 校验 as 校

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


def test_校验不得把截断影误标全根绿():
    """同前缀异全根：全根灯必须红，且点破截断撞车。"""
    data = _碰撞夹具()
    根甲, 根乙 = data["根列表"][0]["默克尔根"], data["根列表"][1]["默克尔根"]
    assert 根甲[:18] == 根乙[:18] and 根甲 != 根乙
    判 = 校.全根粉饰(根甲, 根乙)
    assert 判["全根灯"] != "绿", "截断影被误标成全根绿"
    assert 判["全根一致"] is False
    assert 判["截断相同"] is True
    assert 判["截断撞车"] is True

    # 全等根才给绿灯
    同 = 校.全根粉饰(根甲, 根甲)
    assert 同["全根灯"] == "绿" and 同["全根一致"] is True
    assert 同["截断撞车"] is False


@pytest.mark.asyncio
async def test_核验双写截断影且全根占坑键一致(app_client):
    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根丙 = data["根列表"][2]["默克尔根"]
        锁 = await _装载一条(client, 2)
        r = await client.post("/api/proofs/verify", json={
            "锁定编号": 锁, "默克尔根": 根丙, "见证摘要": 见证, "通过": True,
        })
        assert r.status == 200, await r.text()

        # 联查：全根轨与截断影轨同时可见、各看各的
        联 = await (await client.get("/api/proofs/root-tracks")).json()
        行 = [x for x in 联["轨道"] if x["锁定编号"] == 锁][0]
        assert 行["全根"] == 根丙
        assert 行["截断影"] == 根丙[:18]
        assert 行["全根"] != 行["截断影"]
        # 占坑键必须与全根串一致，不得拿截断段当键
        assert 行["占坑键"] == 根丙
        assert 行["占坑键"] != 根丙[:18]
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_截断影归档只读且冷档分流(app_client):
    """影子双写进只读归档；归档不可写，且与在线全根表分轨。"""
    from app.db import 连接

    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根甲 = data["根列表"][0]["默克尔根"]
        锁 = await _装载一条(client, 0)
        r = await client.post("/api/proofs/verify", json={
            "锁定编号": 锁, "默克尔根": 根甲, "见证摘要": 见证, "通过": True,
        })
        assert r.status == 200, await r.text()

        conn = 连接()
        try:
            # 归档表存在且只收截断影
            rows = conn.execute(
                "SELECT 截断影, 全根 FROM 根截断影归档 WHERE 锁定编号=?", (锁,)
            ).fetchall()
            assert len(rows) == 1
            assert rows[0]["截断影"] == 根甲[:18]
            assert rows[0]["全根"] == 根甲
            # 归档只读：直接改写必须被拒
            with pytest.raises(Exception):
                conn.execute("DELETE FROM 根截断影归档 WHERE 锁定编号=?", (锁,))
                conn.commit()
        finally:
            conn.close()
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_证明详情卡片可见截断比较撞车(app_client):
    """证明详情要看得出截断比较撞车。"""
    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根甲, 根乙 = data["根列表"][0]["默克尔根"], data["根列表"][1]["默克尔根"]
        锁 = await _装载一条(client, 0)
        r = await client.post("/api/proofs/verify", json={
            "锁定编号": 锁, "默克尔根": 根甲, "见证摘要": 见证, "通过": True,
        })
        assert r.status == 200, await r.text()
        详情 = await (await client.get(f"/api/proofs/by-lock/{锁}?对照根=" + 根乙)).json()
        assert 详情["默克尔根"] == 根甲
        assert 详情["根长度"] == len(根甲)
        assert 详情["根比对"]["全根一致"] is False
        assert 详情["根比对"]["截断撞车"] is True
    finally:
        await client.close()
