# -*- coding: utf-8 -*-
"""桥口容量闸 · 超容再挂分册。

覆盖：
- 上限二人预置后，第三人超挂回包固定「桥口容量闸」文案/错码，HTTP 400 红；
- 超容拒行落容证号（拒账可对拍），计数停在二人水位不涨；
- 连点超挂每笔皆闭，不算容内双线程；
- 邻桥容量票串抬本桥：失败闭并停挂前水位；
- 超容并发对撞 / 临界双挂：BEGIN IMMEDIATE 原子闸，只闭不溢。

运行（交付命名分册，位于仓库根）：
    pytest test_超容再挂.py -q
    或： cd backend && pytest ../test_超容再挂.py -q
"""
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def _找后端根() -> Path:
    p = Path(__file__).resolve()
    for d in (p.parent, *p.parents):
        if (d / "app" / "main.py").is_file() and (d / "requirements.txt").is_file():
            return d
        # 交付命名分册位于仓库根 /workspace/test_*.py 时，后端在 backend/ 子目录
        后 = d / "backend"
        if (后 / "app" / "main.py").is_file() and (后 / "requirements.txt").is_file():
            return 后
    raise RuntimeError("找不到 backend 目录")


后端根 = _找后端根()
仓库根 = 后端根.parent
if str(后端根) not in sys.path:
    sys.path.insert(0, str(后端根))
os.environ.setdefault("数据目录", str(Path(__file__).resolve().parent / "_cap_testdata"))

from app import seed  # noqa: E402
import app.db as dbmod  # noqa: E402
from app.main import app  # noqa: E402
from app.modules import 桥口容量闸 as 容量闸  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("数据目录", str(tmp_path))
    dbmod.数据目录 = Path(tmp_path)
    dbmod.库路径 = Path(tmp_path) / "桥纽.db"
    seed.初始化库()
    return TestClient(app)


def test_超容袋材料齐备():
    袋路径 = 仓库根 / "br_cap_over" / "袋.json"
    assert 袋路径.is_file(), "料袋 br_cap_over/袋.json 缺失"
    袋 = __import__("json").loads(袋路径.read_text(encoding="utf-8"))
    assert 袋["袋号"] == "br_cap_over"
    assert len(袋["预置"]) == 2
    assert 袋["半截残"]["容证号"]
    assert 袋["邻桥"]["桥号"]
    assert 袋["对撞"]["期望成功"] == 0


def test_第三人超挂_回包固定桥口容量闸_拒行落容证号(client):
    client.post("/演示清台")
    assert client.post("/容量闸/载入料袋", json={"袋": "br_cap_full"}).status_code == 200
    桥号 = "桥-br-cap-full"
    袋 = __import__("json").loads(
        (仓库根 / "br_cap_full" / "袋.json").read_text(encoding="utf-8")
    )
    第三 = 袋["第三人"]

    r = client.post("/容量闸/挂", json={
        "桥号": 桥号, "口名": 第三["口名"], "挂手": 第三["挂手"],
    })
    # 超容挂不许成功绿：400 + 固定文案
    assert r.status_code == 400, r.text
    b = r.json()
    assert b["ok"] is False
    assert b["错码"] == "桥口容量闸"
    assert b["文案"] == "桥口容量闸"
    assert b["detail"] == "桥口容量闸"      # 第三人回包固定文案
    assert b["原因"] == "超容"
    assert b["挂数"] == 2 and b["上限"] == 2   # 停在二人水位
    assert b["在册容证号"] == ["容证-brfull-0001", "容证-brfull-0002"]
    assert b["容证号"].startswith("容证-")      # 拒行落本笔容证号
    assert b["拒号"].startswith("拒-")

    # 拒行确实落账，且拒账行容证号与回包一致
    拒账 = client.get("/容量闸/拒账", params={"桥号": 桥号}).json()
    assert len(拒账) == 1
    row = 拒账[0]
    assert row["错码"] == "桥口容量闸"
    assert row["文案"] == "桥口容量闸"
    assert row["容证号"] == b["容证号"]
    assert row["拒号"] == b["拒号"]
    assert row["挂数"] == 2

    # 计数不涨：仪表仍是二人水位，在册容证仍是两张
    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["挂数"] == 2 and s["容证号"] == [
        "容证-brfull-0001", "容证-brfull-0002"]
    assert s["拒账数"] == 1


def test_超容再挂连点_每笔皆红_计数始终二人(client):
    client.post("/演示清台")
    client.post("/容量闸/载入料袋", json={"袋": "br_cap_full"})
    桥号 = "桥-br-cap-full"
    for i in range(3):  # 连点超挂
        r = client.post("/容量闸/挂", json={
            "桥号": 桥号, "挂手": "第三人", "口名": f"brcap-full-click-{i}",
        })
        assert r.status_code == 400
        assert r.json()["错码"] == "桥口容量闸"
    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["挂数"] == 2                # 连点不算容内双线程
    assert s["拒账数"] == 3
    assert len(s["容证号"]) == 2


def test_主链三对两满_第三笔挂缆被容量闸闭回(client):
    """走真实 /挂缆入桥：两笔容内挂计数上抬，第三笔超容固定文案。"""
    client.post("/演示清台")
    for _ in range(3):
        assert client.post("/演示成对").status_code == 200
    br = client.post("/演示建桥", json={"域号": "域甲"}).json()
    桥号 = br["桥号"]
    对 = client.get("/对端口").json()
    甲端 = [x["甲端"] for x in 对]  # 按成对时 DESC，最新在前
    # 取三个不同甲端口（每行一对）
    assert len(甲端) >= 3
    for i, 口 in enumerate(甲端[:2]):
        r = client.post("/挂缆入桥", json={"桥号": 桥号, "口名": 口})
        assert r.status_code == 200, (i, r.text)
        assert r.json()["挂数"] == i + 1
    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["挂数"] == 2 and s["态"] == "钉满"

    r3 = client.post("/挂缆入桥", json={"桥号": 桥号, "口名": 甲端[2]})
    assert r3.status_code == 400
    b = r3.json()
    assert b["错码"] == "桥口容量闸" and b["detail"] == "桥口容量闸"
    s2 = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s2["挂数"] == 2


def test_邻桥容量票串抬本桥_失败闭并停挂前水位(client):
    client.post("/演示清台")
    # over 袋自带主桥(2) 与邻桥(2, 域乙)
    assert client.post("/容量闸/载入料袋", json={"袋": "br_cap_over"}).status_code == 200
    主桥 = "桥-br-cap-over"
    邻桥 = "桥-br-cap-neighbor"

    # 本桥另建一座未满桥，先容内挂一笔，停在挂前水位 1
    br = client.post("/演示建桥", json={"域号": "域甲"}).json()
    本桥 = br["桥号"]
    r = client.post("/容量闸/挂", json={"桥号": 本桥, "挂手": "本桥甲"})
    assert r.status_code == 200, r.text
    assert r.json()["挂数"] == 1

    本前 = client.get("/容量闸/状态", params={"桥号": 本桥}).json()
    assert 本前["挂数"] == 1

    # 拿邻桥在册容证号到本桥串抬 → 失败闭
    r = client.post("/容量闸/邻票串挂", json={
        "本桥号": 本桥, "邻桥号": 邻桥, "容证号": "容证-brneighbor-0001",
    })
    assert r.status_code == 400, r.text
    b = r.json()
    assert b["错码"] == "桥口容量闸"
    assert "邻桥容量票" in b["文案"]
    assert b["挂数"] == 1  # 回包记录的本桥水位仍是挂前

    # 直接携邻桥票号走挂口同样闭
    r2 = client.post("/容量闸/挂", json={
        "桥号": 本桥, "容证号": "容证-brneighbor-0002",
        "口名": "串票-直接", "挂手": "串抬人",
    })
    assert r2.status_code == 400
    assert r2.json()["错码"] == "桥口容量闸"

    # 本桥水位未动；邻桥自身票数未被串；主桥也仍是 2
    本后 = client.get("/容量闸/状态", params={"桥号": 本桥}).json()
    assert 本后["挂数"] == 1 and 本后["容证号"] != ["容证-brneighbor-0001"]
    邻后 = client.get("/容量闸/状态", params={"桥号": 邻桥}).json()
    assert 邻后["挂数"] == 2
    主后 = client.get("/容量闸/状态", params={"桥号": 主桥}).json()
    assert 主后["挂数"] == 2

    # 全局计数册里没有任何一行把邻票记到本桥名下
    c = dbmod.连接()
    try:
        串 = c.execute(
            "SELECT COUNT(*) FROM 容量册 WHERE 桥号=? AND 容证号 IN (?,?)",
            (本桥, "容证-brneighbor-0001", "容证-brneighbor-0002"),
        ).fetchone()[0]
    finally:
        c.close()
    assert 串 == 0


def test_满额超容并发对撞_全部失败闭_计数不溢(client):
    """六笔并发第三/四人挂满桥：无一成功，挂数恒为 2。"""
    client.post("/演示清台")
    client.post("/容量闸/载入料袋", json={"袋": "br_cap_full"})
    桥号 = "桥-br-cap-full"
    屏障 = threading.Barrier(6)

    def 撞(i):
        屏障.wait()
        c = dbmod.连接()
        try:
            try:
                容量闸.容量挂(c, 桥号=桥号, 口名=f"collision-full-{i}",
                              挂手=f"对撞{i}", 建表=False)
                return ("ok", i, None)
            except 容量闸.容量闸拒绝 as e:
                return ("拒", i, e.载荷["错码"])
        finally:
            c.close()

    with ThreadPoolExecutor(max_workers=6) as ex:
        结果 = list(ex.map(撞, range(6)))
    assert all(k == "拒" and code == "桥口容量闸" for k, _, code in 结果), 结果
    c = dbmod.连接()
    try:
        n = c.execute(
            "SELECT COUNT(*) FROM 容量册 WHERE 桥号=? AND 态='钉'", (桥号,)
        ).fetchone()[0]
        拒 = c.execute(
            "SELECT COUNT(*) FROM 容量拒账 WHERE 桥号=?", (桥号,)
        ).fetchone()[0]
    finally:
        c.close()
    assert n == 2
    assert 拒 == 6


def test_临界双挂_只容一笔_不超二人上限(client):
    """桥 cap=2 且已钉 1：两笔并发对撞，恰好一笔成功，挂数停在 2。"""
    client.post("/演示清台")
    br = client.post("/演示建桥", json={"域号": "域甲"}).json()
    桥号 = br["桥号"]
    assert client.post("/容量闸/设上限", json={"桥号": 桥号, "上限": 2}).status_code == 200
    r = client.post("/容量闸/挂", json={"桥号": 桥号, "挂手": "预置一人"})
    assert r.status_code == 200 and r.json()["挂数"] == 1

    屏障 = threading.Barrier(2)

    def 撞(i):
        屏障.wait()
        c = dbmod.连接()
        try:
            try:
                b = 容量闸.容量挂(c, 桥号=桥号, 口名=f"boundary-{i}",
                                挂手=f"临界{i}", 建表=False)
                return ("ok", b["容证号"])
            except 容量闸.容量闸拒绝 as e:
                return ("拒", e.载荷["错码"])
        finally:
            c.close()

    with ThreadPoolExecutor(max_workers=2) as ex:
        结果 = list(ex.map(撞, range(2)))
    成功 = [x for x in 结果 if x[0] == "ok"]
    拒绝 = [x for x in 结果 if x[0] == "拒"]
    assert len(成功) == 1, 结果
    assert len(拒绝) == 1 and 拒绝[0][1] == "桥口容量闸"
    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["挂数"] == 2 and s["态"] == "钉满"
    assert len(s["容证号"]) == 2
