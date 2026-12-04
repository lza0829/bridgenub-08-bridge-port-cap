# -*- coding: utf-8 -*-
"""桥口容量闸 · 半截超容清残分册。

覆盖：
- 容证半写（态='残'）拉起后，挂数不得假涨，仪表停在二人水位可点验；
- 半截残证不点亮钉满之外的假忙绿；
- 清残单独可点（独立端点/按钮语义），只清残、不动钉中挂数；
- 清残后桥纽核由「漂移（有残待清）」回到「通过」；
- 清残后超容再挂仍闭（残槽从未计入容量）。

运行：
    cd backend && pytest tests/test_半截超容清残.py -q
    或从仓库根： pytest backend/tests/test_半截超容清残.py -q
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


def _载超容袋(client):
    assert client.post("/演示清台").status_code == 200
    r = client.post("/容量闸/载入料袋", json={"袋": "br_cap_over"})
    assert r.status_code == 200, r.text
    袋 = __import__("json").loads(
        (仓库根 / "br_cap_over" / "袋.json").read_text(encoding="utf-8")
    )
    return 袋


def test_半写容证拉起_挂数不假涨_仪表停二人水位(client):
    袋 = _载超容袋(client)
    桥号 = 袋["桥号"]
    残料 = 袋["半截残"]

    # 模拟容证半写落盘（进程拉起前的半截行）
    r = client.post("/容量闸/造残", json={
        "桥号": 桥号, "口名": 残料["口名"], "容证号": 残料["容证号"],
        "挂手": 残料["挂手"],
    })
    assert r.status_code == 200, r.text

    # 「拉起」：重新初始化库（等同服务重启启动钩子），再读仪表
    seed.初始化库()
    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["挂数"] == 2                  # 残证不计入挂数，不假涨
    assert s["水位"] == 2                  # 仪表停在二人水位
    assert s["容量上限"] == 2
    assert s["态"] == "钉满"               # 二张钉证仍钉满
    assert s["灯色"] == "绿"               # 半截超容不得假忙绿
    assert s["残数"] == 1                  # 残料仍在，可点验
    残行 = [x for x in s["在册"] if x["态"] == "残"]
    # 注意：状态在册只列钉证；残数单独计数。直接查册确认残行
    c = dbmod.连接()
    try:
        残 = c.execute(
            "SELECT 容证号,态 FROM 容量册 WHERE 容证号=?", (残料["容证号"],)
        ).fetchone()
        钉数 = c.execute(
            "SELECT COUNT(*) FROM 容量册 WHERE 桥号=? AND 态='钉'", (桥号,)
        ).fetchone()[0]
    finally:
        c.close()
    assert 残 is not None and 残["态"] == "残"
    assert 钉数 == 2


def test_清残单独可点_只清残不动钉满(client):
    袋 = _载超容袋(client)
    桥号 = 袋["桥号"]
    client.post("/容量闸/造残", json={
        "桥号": 桥号, "口名": 袋["半截残"]["口名"],
        "容证号": 袋["半截残"]["容证号"],
    })
    # 清残是独立动作（独立端点），不依附挂/刷
    r = client.post("/容量闸/清残", json={"桥号": 桥号})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["ok"] is True and b["清残数"] == 1 and b["清号"].startswith("清残-")

    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["残数"] == 0
    assert s["挂数"] == 2                  # 钉中挂数原样
    assert s["容证号"] == ["容证-brover-0001", "容证-brover-0002"]

    # 再点一次清残：零残可清，仍成功（单独可点、幂等）
    r2 = client.post("/容量闸/清残", json={"桥号": 桥号})
    assert r2.status_code == 200 and r2.json()["清残数"] == 0

    # 清残账落一行
    c = dbmod.连接()
    try:
        账 = c.execute("SELECT COUNT(*) FROM 容量清残账 WHERE 桥号=?", (桥号,)).fetchone()[0]
    finally:
        c.close()
    assert 账 == 2


def test_清残后桥纽核回到通过(client):
    袋 = _载超容袋(client)
    桥号 = 袋["桥号"]
    client.post("/容量闸/造残", json={"桥号": 桥号, "容证号": "容证-brover-残-x"})

    核残 = client.get("/桥纽核").json()
    assert 核残["核对位"] == "漂移"
    assert any("半截残证" in x and 桥号 in x for x in 核残["问题"])
    assert 核残["容量"]["残数"] == 1

    client.post("/容量闸/清残", json={"桥号": 桥号})
    核净 = client.get("/桥纽核").json()
    assert 核净["核对位"] == "通过", 核净["问题"]
    assert 核净["容量"]["残数"] == 0
    # over 袋含主桥 2 钉 + 邻桥 2 钉；主桥自身钉中挂数仍为 2
    主档 = [x for x in 核净["容量"]["桥档"] if x["桥号"] == 桥号][0]
    assert 主档["钉中挂数"] == 2
    assert 核净["容量"]["钉中挂数"] == 4


def test_清残不释放容量_超容再挂仍红(client):
    袋 = _载超容袋(client)
    桥号 = 袋["桥号"]
    client.post("/容量闸/造残", json={"桥号": 桥号, "容证号": "容证-brover-残-y"})
    client.post("/容量闸/清残", json={"桥号": 桥号})

    r = client.post("/容量闸/挂", json={
        "桥号": 桥号, "挂手": "第三人", "口名": 袋["第三人"]["口名"],
    })
    assert r.status_code == 400
    assert r.json()["错码"] == "桥口容量闸"
    s = client.get("/容量闸/状态", params={"桥号": 桥号}).json()
    assert s["挂数"] == 2 and s["残数"] == 0


def test_多桥残料_按桥清残不波及邻桥(client):
    _载超容袋(client)  # 主桥 + 邻桥各二钉
    client.post("/容量闸/造残", json={"桥号": "桥-br-cap-over", "容证号": "残-主-1"})
    client.post("/容量闸/造残", json={"桥号": "桥-br-cap-neighbor", "容证号": "残-邻-1"})
    r = client.post("/容量闸/清残", json={"桥号": "桥-br-cap-over"})
    assert r.json()["清残数"] == 1
    主 = client.get("/容量闸/状态", params={"桥号": "桥-br-cap-over"}).json()
    邻 = client.get("/容量闸/状态", params={"桥号": "桥-br-cap-neighbor"}).json()
    assert 主["残数"] == 0 and 主["挂数"] == 2
    assert 邻["残数"] == 1 and 邻["挂数"] == 2
