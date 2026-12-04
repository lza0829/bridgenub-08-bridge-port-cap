from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.db import 连接
from app.modules import 桥纽栈, 桥口容量闸 as 容量闸

api = APIRouter()


def 行(r):
    return dict(r) if r is not None else None


@api.get("/健康")
def 健康():
    return {"ok": True, "服务": "桥纽"}


@api.get("/总览")
def 总览():
    c = 连接()
    try:
        return 桥纽栈.总览(c)
    finally:
        c.close()


@api.get("/空桩")
def 空桩列表():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 空桩 ORDER BY 名").fetchall()]
    c.close()
    return rows


@api.get("/网域袋")
def 列域():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 网域袋 ORDER BY 入册时, 域号").fetchall()]
    c.close()
    return rows


@api.get("/对端口")
def 列对():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 对端口 ORDER BY 成对时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/桥盘台")
def 列桥():
    c = 连接()
    try:
        rows = [行(r) for r in c.execute("SELECT * FROM 桥盘台 ORDER BY 建时 DESC").fetchall()]
        for r in rows:
            r.update(容量闸.桥概览(c, r["桥号"]))
        return rows
    finally:
        c.close()


@api.get("/挂缆单")
def 列缆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 挂缆单 ORDER BY 挂时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/通断试")
def 列试():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 通断试 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/拆缆账")
def 列拆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 拆缆账 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/桥纽核")
def 核():
    c = 连接()
    try:
        核 = 桥纽栈.桥纽核(c)
        容 = 容量闸.容量闸核(c)
        核["容量"] = 容
        核["问题"].extend(容["问题"])
        核["核对位"] = "通过" if not 核["问题"] else "漂移"
        return 核
    finally:
        c.close()


@api.post("/演示清台")
def 清台():
    c = 连接()
    try:
        r = 桥纽栈.演示清台(c)
        容量闸.清台(c)
        return r
    finally:
        c.close()


@api.post("/演示成对")
def 成对():
    c = 连接()
    try:
        return 桥纽栈.演示成对(c)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 建桥体(BaseModel):
    域号: str = "域甲"


@api.post("/演示建桥")
def 建桥(body: 建桥体):
    c = 连接()
    try:
        return 桥纽栈.演示建桥(c, body.域号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 挂缆体(BaseModel):
    桥号: str = ""
    口名: str = ""


@api.post("/挂缆入桥")
def 挂缆(body: 挂缆体):
    c = 连接()
    try:
        return 桥纽栈.挂缆入桥(c, body.桥号, body.口名)
    except 容量闸.容量闸拒绝 as e:
        return JSONResponse(status_code=400, content=e.载荷)
    except 容量闸.容量闸异常 as e:
        raise HTTPException(400, str(e)) from e
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 忙体(BaseModel):
    缆号: str = ""


@api.post("/占忙点")
def 占忙(body: 忙体):
    c = 连接()
    try:
        return 桥纽栈.占忙点(c, body.缆号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 拆体(BaseModel):
    缆号: str


@api.post("/强拆挂缆")
def 强拆(body: 拆体):
    c = 连接()
    try:
        return 桥纽栈.强拆挂缆(c, body.缆号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 试体(BaseModel):
    源口: str = ""
    目标口: str = ""


@api.post("/通断一试")
def 一试(body: 试体):
    c = 连接()
    try:
        return 桥纽栈.通断一试(c, body.源口, body.目标口)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


# ===== 桥口容量闸 =====

@api.get("/容量闸/状态")
def 容量状态(桥号: str = ""):
    c = 连接()
    try:
        return 容量闸.容量状态(c, 桥号)
    finally:
        c.close()


@api.get("/容量闸/拒账")
def 容量拒账(桥号: str = ""):
    c = 连接()
    try:
        return 容量闸.拒账列表(c, 桥号)
    finally:
        c.close()


class 料袋体(BaseModel):
    袋: str = "br_cap_full"


@api.post("/容量闸/载入料袋")
def 载入料袋(body: 料袋体):
    c = 连接()
    try:
        return 容量闸.载入料袋(c, body.袋)
    except 容量闸.容量闸异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 容量挂体(BaseModel):
    桥号: str = ""
    口名: str = ""
    挂手: str = ""
    容证号: str = ""
    来源: str = "容量页"


@api.post("/容量闸/挂")
def 容量挂(body: 容量挂体):
    c = 连接()
    try:
        return 容量闸.容量挂(
            c, 桥号=body.桥号, 口名=body.口名, 挂手=body.挂手,
            容证号=body.容证号, 来源=body.来源,
        )
    except 容量闸.容量闸拒绝 as e:
        return JSONResponse(status_code=400, content=e.载荷)
    except 容量闸.容量闸异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 容量上限体(BaseModel):
    桥号: str
    上限: int = 2


@api.post("/容量闸/设上限")
def 设上限(body: 容量上限体):
    c = 连接()
    try:
        return 容量闸.设上限(c, body.桥号, body.上限)
    except 容量闸.容量闸异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 清残体(BaseModel):
    桥号: str = ""


@api.post("/容量闸/清残")
def 清残(body: 清残体):
    c = 连接()
    try:
        return 容量闸.清残(c, body.桥号)
    finally:
        c.close()


class 造残体(BaseModel):
    桥号: str = ""
    口名: str = ""
    容证号: str = ""
    挂手: str = "半写人"


@api.post("/容量闸/造残")
def 造残(body: 造残体):
    c = 连接()
    try:
        return 容量闸.写残证(
            c, 桥号=body.桥号, 口名=body.口名,
            容证号=body.容证号, 挂手=body.挂手,
        )
    except 容量闸.容量闸异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 邻票体(BaseModel):
    本桥号: str
    邻桥号: str = ""
    容证号: str = ""


@api.post("/容量闸/邻票串挂")
def 邻票串挂(body: 邻票体):
    c = 连接()
    try:
        return 容量闸.邻桥串挂(
            c, 本桥号=body.本桥号, 邻桥号=body.邻桥号, 容证号=body.容证号
        )
    except 容量闸.容量闸拒绝 as e:
        return JSONResponse(status_code=400, content=e.载荷)
    except 容量闸.容量闸异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()
