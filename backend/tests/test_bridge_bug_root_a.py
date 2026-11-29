"""bridge-bug-13-根截断比较 · 红测甲：全根比较层。

复现路径：夹具「锁定样例_根碰撞.json」四根同前缀（前18字符一致）异全根。
缺陷：证明.核验 把默克尔根静默截成 [:18] 落库，异根被当成同根，页仍绿。
半修（只把展示改成完整根、比较仍截断）必须验收失败。
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "fixtures"
见证 = "witness-rootcut-abcdefghijklmnopqrstuvwxyz0123456789"


def _碰撞夹具() -> dict:
    return json.loads((FIX / "锁定样例_根碰撞.json").read_text(encoding="utf-8"))


async def _登录(client):
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


async def _装载一条(client, 序号: int) -> str:
    data = _碰撞夹具()
    item = data["锁定列表"][序号]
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
async def test_夹具四根同前缀异全根(app_client):
    """前置：夹具本身必须构成前缀碰撞，否则复现不成立。"""
    data = _碰撞夹具()
    根们 = [x["默克尔根"] for x in data["根列表"]]
    assert len(根们) == 4
    # 全根两两互异
    assert len(set(根们)) == 4
    # 前 18 字符（0x + 16）完全一致 —— 截断比较必撞车
    前缀 = {r[:18] for r in 根们}
    assert len(前缀) == 1
    # 每根都过哈希形态校验
    for r in 根们:
        assert r.startswith("0x") and len(r) >= 22


@pytest.mark.asyncio
async def test_异根同前缀不得截断撞车(app_client):
    """失败测甲：不同全根因截断被当成相同通过，这支先红。"""
    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根甲, 根乙 = data["根列表"][0]["默克尔根"], data["根列表"][1]["默克尔根"]
        assert 根甲 != 根乙 and 根甲[:18] == 根乙[:18]

        锁甲 = await _装载一条(client, 0)
        r = await client.post("/api/proofs/verify", json={
            "锁定编号": 锁甲, "默克尔根": 根甲, "见证摘要": 见证, "通过": True,
        })
        assert r.status == 200, await r.text()
        证明甲 = await r.json()

        # 落库必须是完整根，不得静默截断
        assert 证明甲["默克尔根"] == 根甲, "默克尔根被静默截断落库"
        assert len(证明甲["默克尔根"]) == len(根甲)

        # 同票再拿同前缀异全根来比：比较必须走全串，撞车要可被识破
        撞车 = await client.post("/api/proofs/root-check", json={
            "锁定编号": 锁甲, "默克尔根": 根乙,
        })
        assert 撞车.status == 200, await 撞车.text()
        判 = await 撞车.json()
        assert 判["全根一致"] is False, "异全根被截断比较当成相同"
        assert 判["截断撞车"] is True, "详情必须看得出前缀截断碰撞"
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_证明列表回读的是完整根而非截断影(app_client):
    """静默缺陷对账与列表修后各看各的：列表读全根集合。"""
    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根丙 = data["根列表"][2]["默克尔根"]
        锁丙 = await _装载一条(client, 2)
        r = await client.post("/api/proofs/verify", json={
            "锁定编号": 锁丙, "默克尔根": 根丙, "见证摘要": 见证, "通过": True,
        })
        assert r.status == 200, await r.text()

        rows = (await (await client.get("/api/proofs")).json())["列表"]
        本行 = [x for x in rows if x["锁定编号"] == 锁丙][0]
        assert 本行["默克尔根"] == 根丙
        assert 本行["默克尔根"][:18] != 本行["默克尔根"], "列表仍在展示截断段"
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_半修只改展示不改比较仍失败(app_client):
    """半修：仅展示完整根、比较仍截断 → 验收必须失败。"""
    client = await app_client()
    try:
        await _登录(client)
        data = _碰撞夹具()
        根甲, 根丁 = data["根列表"][0]["默克尔根"], data["根列表"][3]["默克尔根"]
        锁 = await _装载一条(client, 0)
        # 先以根甲通过核验
        r = await client.post("/api/proofs/verify", json={
            "锁定编号": 锁, "默克尔根": 根甲, "见证摘要": 见证, "通过": True,
        })
        assert r.status == 200, await r.text()
        # 拿同前缀异全根的根丁去比：截断比较会误判相同，全根比较必须识破
        撞车 = await client.post("/api/proofs/root-check", json={
            "锁定编号": 锁, "默克尔根": 根丁,
        })
        判 = await 撞车.json()
        assert 判["全根一致"] is False
        assert 判["截断相同"] is True and 判["截断撞车"] is True
    finally:
        await client.close()
