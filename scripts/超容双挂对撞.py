#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scripts/超容双挂对撞.py —— 桥口容量闸并发对撞演练。

直接驱动计数册闸（每线程独立 sqlite 连接，同一库文件），验证：
  1. 满额双挂对撞：二人预置钉满后，两笔第三人超挂同时到达 → 双双失败闭，挂数停 2；
  2. 满额六连对撞：6 笔并发超挂 → 无一成功，计数不溢；
  3. 临界双挂对撞：cap=2 且已钉 1，两笔并发 → 恰好一笔容内成功、一笔闭，挂数到 2 为止；
  4. 邻桥容量票串抬：携邻桥容证号打到本桥 → 失败闭，本桥停挂前水位。

用法：
    python3 scripts/超容双挂对撞.py
    （依赖仅标准库 + backend/app；如需 pytest 环境可用 backend 的 venv python）
退出码 0 = 全部对撞闭闸正确；非 0 = 有穿闸/假涨。
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

脚本目录 = Path(__file__).resolve().parent
仓库根 = 脚本目录.parent
后端根 = 仓库根 / "backend"
if str(后端根) not in sys.path:
    sys.path.insert(0, str(后端根))

# 独立临时库，避免污染开发库；必须在 import app.db 之前设置。
临时数据目录 = tempfile.mkdtemp(prefix="brcap-对撞-")
os.environ["数据目录"] = 临时数据目录
os.environ.setdefault("料袋根", str(仓库根))

import app.db as dbmod  # noqa: E402
from app.modules import 桥口容量闸 as cap  # noqa: E402

失败: list[str] = []
通过数 = 0


def 记(ok: bool, 名: str, 详情: str = "") -> None:
    global 通过数
    标记 = "PASS" if ok else "FAIL"
    print(f"[{标记}] {名}" + (f" —— {详情}" if 详情 else ""))
    if ok:
        通过数 += 1
    else:
        失败.append(名)


def 新连接():
    return dbmod.连接()


def 并发挂(桥号: str, 笔数: int, 前缀: str):
    """返回 [(结果, 码/证号)]；每线程一条独立连接。"""
    屏障 = threading.Barrier(笔数)

    def worker(i: int):
        屏障.wait()
        c = 新连接()
        try:
            try:
                b = cap.容量挂(
                    c, 桥号=桥号, 口名=f"{前缀}-{i}",
                    挂手=f"对撞人{i}", 建表=False,
                )
                return ("成功", b["容证号"])
            except cap.容量闸拒绝 as e:
                return ("闭", e.载荷.get("错码", ""))
        except Exception as e:  # 线程内异常也算对撞失败
            return ("异常", f"{type(e).__name__}: {e}")
        finally:
            c.close()

    with ThreadPoolExecutor(max_workers=笔数) as ex:
        return list(ex.map(worker, range(笔数)))


def 册内挂数(桥号: str) -> int:
    c = 新连接()
    try:
        return c.execute(
            "SELECT COUNT(*) FROM 容量册 WHERE 桥号=? AND 态='钉'", (桥号,)
        ).fetchone()[0]
    finally:
        c.close()


def 拒账数(桥号: str) -> int:
    c = 新连接()
    try:
        return c.execute(
            "SELECT COUNT(*) FROM 容量拒账 WHERE 桥号=?", (桥号,)
        ).fetchone()[0]
    finally:
        c.close()


def 场景一_满额双挂对撞() -> None:
    print("\n=== 场景 1：满额双挂对撞（br_cap_full，二人预置 2/2）===")
    c = 新连接()
    try:
        cap.初始化(c)
        载 = cap.载入料袋(c, "br_cap_full")
        桥号 = 载["桥号"]
        前挂数 = 载["状态"]["挂数"]
    finally:
        c.close()
    记(前挂数 == 2, "预置二人钉满", f"挂数={前挂数}")

    结果 = 并发挂(桥号, 2, "double-full")
    成功 = [r for r in 结果 if r[0] == "成功"]
    闭 = [r for r in 结果 if r[0] == "闭" and r[1] == cap.错码]
    异常 = [r for r in 结果 if r[0] in ("异常",)]
    记(len(成功) == 0, "双挂皆被闸闭（无成功绿）", f"结果={结果}")
    记(len(闭) == 2 and not 异常, "两笔回包均为桥口容量闸", f"闭闸={len(闭)} 异常={len(异常)}")
    后挂数 = 册内挂数(桥号)
    记(后挂数 == 2, "计数停在二人水位不涨", f"前=2 后={后挂数}")
    记(拒账数(桥号) == 2, "两笔拒行均落容证号/拒账", f"拒账={拒账数(桥号)}")


def 场景二_满额六连对撞() -> None:
    print("\n=== 场景 2：满额六连对撞（br_cap_over，6 笔并发）===")
    c = 新连接()
    try:
        cap.初始化(c)
        载 = cap.载入料袋(c, "br_cap_over")
        桥号 = 载["桥号"]
    finally:
        c.close()
    结果 = 并发挂(桥号, 6, "burst-over")
    成功 = [r for r in 结果 if r[0] == "成功"]
    闭码 = all(r[0] == "闭" and r[1] == cap.错码 for r in 结果)
    记(len(成功) == 0 and 闭码, "六连超挂全部失败闭", f"结果={结果}")
    后挂数 = 册内挂数(桥号)
    记(后挂数 == 2, "六连对撞后挂数仍为 2", f"挂数={后挂数}")


def 场景三_临界双挂() -> None:
    print("\n=== 场景 3：临界双挂（cap=2，已钉 1，两笔并发）===")
    桥号 = "桥-br-cap-boundary"
    c = 新连接()
    try:
        cap.初始化(c)
        cap._确保域桥(c, 域号="域甲", 域名="业务域甲", 桥号=桥号, 桥名="临界对撞桥")
        cap.设上限(c, 桥号, 2)
        cap.容量挂(c, 桥号=桥号, 挂手="预置一人", 口名="boundary-seed", 建表=False)
    finally:
        c.close()
    记(册内挂数(桥号) == 1, "临界起点挂数=1", f"挂数={册内挂数(桥号)}")

    结果 = 并发挂(桥号, 2, "boundary")
    成功 = [r for r in 结果 if r[0] == "成功"]
    闭 = [r for r in 结果 if r[0] == "闭" and r[1] == cap.错码]
    记(len(成功) == 1, "恰好一笔容内挂成功（计数上抬可见）", f"成功={成功}")
    记(len(闭) == 1, "另一笔超容闭闸", f"闭={闭}")
    后挂数 = 册内挂数(桥号)
    记(后挂数 == 2, "临界对撞后挂数钉在 2，不超上限", f"挂数={后挂数}")


def 场景四_邻桥串票() -> None:
    print("\n=== 场景 4：邻桥容量票串抬本桥（失败闭 + 停挂前水位）===")
    本桥 = "桥-br-cap-local"
    c = 新连接()
    try:
        cap.初始化(c)
        cap.载入料袋(c, "br_cap_over")  # 已建 桥-br-cap-neighbor 及两张邻票
        cap._确保域桥(c, 域号="域甲", 域名="业务域甲", 桥号=本桥, 桥名="本桥串票靶")
        cap.设上限(c, 本桥, 2)
        cap.容量挂(c, 桥号=本桥, 挂手="本桥甲", 口名="local-one", 建表=False)
        前 = cap.容量状态(c, 本桥)["挂数"]
        try:
            cap.邻桥串挂(c, 本桥号=本桥, 邻桥号="桥-br-cap-neighbor",
                        容证号="容证-brneighbor-0001")
            记(False, "邻桥串票被闭", "未抛拒绝，串抬成功（错误！）")
        except cap.容量闸拒绝 as e:
            载荷 = e.载荷
            记(载荷["错码"] == cap.错码 and "邻桥容量票" in 载荷["文案"],
               "邻桥票串抬失败闭", f"回包={载荷['文案']}")
        后 = cap.容量状态(c, 本桥)["挂数"]
        记(前 == 1 and 后 == 1, "本桥停在挂前水位 1", f"前={前} 后={后}")
        邻 = cap.容量状态(c, "桥-br-cap-neighbor")["挂数"]
        记(邻 == 2, "邻桥自身票数未被串动", f"邻桥挂数={邻}")
    finally:
        c.close()


def main() -> int:
    print("桥口容量闸 · 超容双挂对撞")
    print(f"临时库：{临时数据目录}")
    print(f"料袋根：{os.environ['料袋根']}")
    场景一_满额双挂对撞()
    场景二_满额六连对撞()
    场景三_临界双挂()
    场景四_邻桥串票()
    print("\n" + "=" * 56)
    if 失败:
        print(f"对撞结果：失败 {len(失败)} 项 —— {失败}")
        print("结论：桥口容量闸未完全闭闸，存在穿闸/假涨！")
        return 1
    print(f"对撞结果：全部通过（{通过数} 项断言）。超容并发失败闭，计数停在水位。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
