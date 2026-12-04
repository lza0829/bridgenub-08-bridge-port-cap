# -*- coding: utf-8 -*-
"""桥口容量闸 · 容内钉满分册。

故事线：单桥挂口上限计数 —— 上限二人预置，容内逐笔挂必须看见计数上抬，
二人钉满后仪表停在 2/2 并呈钉满绿；容证号与挂数同屏可对拍；
桥盘台 / 挂缆单 / 桥纽核同票；量法只贯彻计数册一种。

运行（交付命名分册，位于仓库根）：
    pytest test_容内钉满.py -q
    或： cd backend && pytest ../test_容内钉满.py -q
"""
import os
import sys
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


def test_料袋_br_cap_full_材料齐备():
    袋路径 = 仓库根 / "br_cap_full" / "袋.json"
    assert 袋路径.is_file(), "料袋 br_cap_full/袋.json 缺失"
    袋 = __import__("json").loads(袋路径.read_text(encoding="utf-8"))
    assert 袋["袋号"] == "br_cap_full"
    assert int(袋["上限"]) == 2
    assert len(袋["预置"]) == 2
    证号 = [p["容证号"] for p in 袋["预置"]]
    assert len(set(证号)) == 2
    assert {p["挂手"] for p in 袋["预置"]} == {"第一人", "第二人"}
    assert 袋["第三人"]["挂手"] == "第三人"


def test_载入满袋_二人预置_钉满顶格绿(client):
    assert client.post("/演示清台").status_code == 200
    r = client.post("/容量闸/载入料袋", json={"袋": "br_cap_full"})
    assert r.status_code == 200, r.text
    载 = r.json()
    桥号 = 载["桥号"]
    assert 载["预置数"] == 2

    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["量法"] == "计数册"          # 唯一量法
    assert s["容量上限"] == 2            # 二人水位常量
    assert s["挂数"] == 2                # 计数册钉中行数
    assert s["水位"] == 2                # 仪表读数 = 计数，无并行计数器
    assert s["态"] == "钉满"
    assert s["灯色"] == "绿"             # 容内钉满绿
    assert s["满"] is True
    assert s["容证号"] == ["容证-brfull-0001", "容证-brfull-0002"]
    assert len(s["在册"]) == 2


def test_容内逐笔挂_计数逐笔上抬_容证挂数对拍(client):
    client.post("/演示清台")
    br = client.post("/演示建桥", json={"域号": "域甲"}).json()
    桥号 = br["桥号"]

    s0 = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s0["挂数"] == 0 and s0["态"] == "容内"

    r1 = client.post("/容量闸/挂", json={"桥号": 桥号, "挂手": "第一人"})
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["ok"] is True and b1["容证号"].startswith("容证-")
    assert b1["挂数"] == 1
    s1 = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s1["挂数"] == 1 and len(s1["容证号"]) == 1
    assert s1["态"] == "容内"

    r2 = client.post("/容量闸/挂", json={"桥号": 桥号, "挂手": "第二人"})
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["ok"] is True and b2["挂数"] == 2 and b2["态"] == "钉满"

    s2 = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    # 容证号与挂数同屏可对拍：证数 == 挂数 == 2
    assert len(s2["容证号"]) == s2["挂数"] == 2
    assert {x["挂手"] for x in s2["在册"]} == {"第一人", "第二人"}
    assert all(x["态"] == "钉" for x in s2["在册"])


def test_挂缆单主链挂缆同走计数册(client):
    client.post("/演示清台")
    assert client.post("/演示成对").status_code == 200
    br = client.post("/演示建桥", json={"域号": "域甲"}).json()
    桥号 = br["桥号"]

    r = client.post("/挂缆入桥", json={})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["桥号"] == 桥号
    assert b["容证号"] and b["挂数"] == 1 and b["容量上限"] == 2

    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["挂数"] == 1 and len(s["容证号"]) == 1

    缆行 = client.get("/挂缆单").json()
    assert any(x["缆号"] == b["缆号"] and x["桥号"] == 桥号 for x in 缆行)
    c = dbmod.连接()
    try:
        册缆号 = c.execute(
            "SELECT 缆号 FROM 容量册 WHERE 容证号=?", (b["容证号"],)
        ).fetchone()[0]
    finally:
        c.close()
    assert 册缆号 == b["缆号"]  # 容证与挂缆单同事务回填


def test_桥纽核回容量_钉中挂数_通过(client):
    client.post("/演示清台")
    client.post("/容量闸/载入料袋", json={"袋": "br_cap_full"})
    核 = client.get("/桥纽核").json()
    assert 核["核对位"] == "通过", 核["问题"]
    assert "容量" in 核
    容 = 核["容量"]
    assert 容["量法"] == "计数册"
    assert 容["拒有无"] == "无"
    档 = [x for x in 容["桥档"] if x["桥号"] == "桥-br-cap-full"][0]
    assert 档["容量上限"] == 2
    assert 档["钉中挂数"] == 2
    assert 档["容证号"] == ["容证-brfull-0001", "容证-brfull-0002"]
    assert 容["问题"] == []


def test_桥盘台同屏带容量字段(client):
    client.post("/演示清台")
    client.post("/容量闸/载入料袋", json={"袋": "br_cap_full"})
    rows = client.get("/桥盘台").json()
    row = [r for r in rows if r["桥号"] == "桥-br-cap-full"][0]
    assert row["容量上限"] == 2
    assert row["挂数"] == 2
    assert row["容量态"] == "钉满"
    assert row["灯色"] == "绿"


def test_量法只贯彻计数册_无并行水位计数器(client):
    client.post("/演示清台")
    br = client.post("/演示建桥", json={"域号": "域甲"}).json()
    桥号 = br["桥号"]
    client.post("/容量闸/挂", json={"桥号": 桥号, "挂手": "甲"})
    client.post("/容量闸/挂", json={"桥号": 桥号, "挂手": "乙"})

    c = dbmod.连接()
    try:
        档列 = {r[1] for r in c.execute("PRAGMA table_info(容量桥档)")}
        册列 = {r[1] for r in c.execute("PRAGMA table_info(容量册)")}
        # 上限是常量水位列；档表不得出现第二个递增计数列
        assert "上限" in 档列
        assert not (档列 & {"水位计数", "已挂数", "挂数水位", "容量水位", "计数"})
        # 挂数唯一来源：计数册钉行
        册数 = c.execute(
            "SELECT COUNT(*) FROM 容量册 WHERE 桥号=? AND 态='钉'", (桥号,)
        ).fetchone()[0]
    finally:
        c.close()
    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert 册数 == s["挂数"] == 2
    assert "挂数" not in 档列  # 档表不存计数，杜绝册/水位并行各涨
    assert "容证号" in 册列
