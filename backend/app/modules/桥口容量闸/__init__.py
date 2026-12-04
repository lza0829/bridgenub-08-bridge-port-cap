"""桥口容量闸（feature 08）。

唯一量法：计数册 ``容量册`` —— 某桥 ``态='钉'`` 的容证行数即该桥当前挂数；
容量上限只取自 ``容量桥档.上限`` 这个常量水位（默认二人 = 2）。
册与水位绝不并行各涨：本模块不维护任何第二个递增计数器。

故事线（单桥挂口上限计数）：
- 上限二人预置：两把容证钉满二槽，仪表停在 2/2（钉满绿）。
- 第三人再挂：超容失败闭，拒行落容证号，回包固定文案/错码 ``桥口容量闸``。
- 超容并发对撞：``BEGIN IMMEDIATE`` 串行化 count→insert，多笔对撞只闭不溢。
- 半截容证（``态='残'``）不计挂数、不点亮仪表，可单独清残。
- 邻桥容量票携号串抬本桥：容证号已在册且属别桥，失败闭，本桥停在挂前水位。
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

错码 = "桥口容量闸"
量法 = "计数册"
默认上限 = 2

_模块文件 = Path(__file__).resolve()
仓库根 = _模块文件.parents[4]  # /workspace
后端根 = _模块文件.parents[3]  # /workspace/backend


class 容量闸异常(Exception):
    """容量闸业务异常（输入/状态类，路由转 400）。"""


class 容量闸拒绝(容量闸异常):
    """超容/串票/重口拒行；载荷即第三人回包（固定带 错码=桥口容量闸）。"""

    def __init__(self, 载荷: dict):
        self.载荷 = 载荷
        super().__init__(str(载荷.get("文案") or 错码))


def 现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 新号(前缀: str) -> str:
    return f"{前缀}-{uuid.uuid4().hex[:10]}"


def 料袋根候选() -> list[Path]:
    候选: list[Path] = []
    env根 = os.environ.get("料袋根")
    if env根:
        候选.append(Path(env根))
    候选.extend([仓库根, 后端根])
    出: list[Path] = []
    for p in 候选:
        if p and p not in 出:
            出.append(p)
    return 出


def 解析料袋路径(袋名: str, 料袋根: str | Path | None = None) -> Path | None:
    别名 = {"full": "br_cap_full", "满": "br_cap_full", "钉满": "br_cap_full",
            "over": "br_cap_over", "超": "br_cap_over", "超容": "br_cap_over"}
    目录名 = 别名.get(袋名, 袋名)
    根们 = [Path(料袋根)] if 料袋根 else 料袋根候选()
    for 根 in 根们:
        p = 根 / 目录名 / "袋.json"
        if p.is_file():
            return p
    # 直接给的是路径
    直 = Path(袋名)
    if 直.is_file():
        return 直
    return None


def 确保主链表(c) -> None:
    """容量闸读写桥盘台/网域袋；独立脚本或直调模块时把主链表一并建好。"""
    from app.modules import 桥纽栈

    桥纽栈.初始化(c)


def 初始化(c) -> None:
    确保主链表(c)
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 容量桥档 (
  桥号 TEXT PRIMARY KEY,
  名 TEXT NOT NULL DEFAULT '',
  上限 INTEGER NOT NULL DEFAULT 2,
  预置时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 容量册 (
  容证号 TEXT PRIMARY KEY,
  桥号 TEXT NOT NULL,
  口名 TEXT NOT NULL,
  挂手 TEXT NOT NULL DEFAULT '',
  缆号 TEXT NOT NULL DEFAULT '',
  态 TEXT NOT NULL DEFAULT '钉',
  来源 TEXT NOT NULL DEFAULT '容量页',
  袋 TEXT NOT NULL DEFAULT '',
  入册时 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_容量册_桥态 ON 容量册(桥号, 态);
CREATE TABLE IF NOT EXISTS 容量拒账 (
  拒号 TEXT PRIMARY KEY,
  容证号 TEXT NOT NULL DEFAULT '',
  桥号 TEXT NOT NULL,
  口名 TEXT NOT NULL DEFAULT '',
  挂手 TEXT NOT NULL DEFAULT '',
  错码 TEXT NOT NULL,
  文案 TEXT NOT NULL,
  原因 TEXT NOT NULL DEFAULT '',
  挂数 INTEGER NOT NULL DEFAULT 0,
  上限 INTEGER NOT NULL DEFAULT 0,
  在册容证 TEXT NOT NULL DEFAULT '[]',
  记时 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_容量拒账_桥 ON 容量拒账(桥号, 记时);
CREATE TABLE IF NOT EXISTS 容量清残账 (
  清号 TEXT PRIMARY KEY,
  桥号 TEXT NOT NULL DEFAULT '',
  清残数 INTEGER NOT NULL DEFAULT 0,
  记时 TEXT NOT NULL
);
"""
    )


def 清台(c) -> dict:
    """演示清台联动：清空容量闸全部账册（表不存在时先建）。"""
    初始化(c)
    for t in ("容量清残账", "容量拒账", "容量册", "容量桥档"):
        c.execute(f"DELETE FROM {t}")
    c.commit()
    return {"ok": True, "清台": "容量闸"}


def 解析桥(c, 桥号: str = ""):
    if 桥号:
        return c.execute("SELECT * FROM 桥盘台 WHERE 桥号=?", (桥号,)).fetchone()
    return c.execute("SELECT * FROM 桥盘台 ORDER BY 建时 DESC LIMIT 1").fetchone()


def 取上限(c, 桥号: str) -> int:
    row = c.execute("SELECT 上限 FROM 容量桥档 WHERE 桥号=?", (桥号,)).fetchone()
    if row is None:
        return 默认上限
    try:
        return max(1, int(row["上限"]))
    except (TypeError, ValueError):
        return 默认上限


def 钉中行(c, 桥号: str) -> list:
    return c.execute(
        "SELECT * FROM 容量册 WHERE 桥号=? AND 态='钉' ORDER BY 入册时, 容证号",
        (桥号,),
    ).fetchall()


def 容量状态(c, 桥号: str = "") -> dict:
    """容量仪表只读模型：挂数永远由计数册 COUNT 得出，前端不得本地加减。"""
    初始化(c)
    桥 = 解析桥(c, 桥号)
    if 桥 is None:
        return {
            "量法": 量法, "桥号": 桥号 or "", "桥名": "", "容量上限": 默认上限,
            "挂数": 0, "水位": 0, "态": "无桥", "灯色": "灰", "满": False,
            "容证号": [], "在册": [], "残数": 0, "拒账数": 0, "拒行": [],
        }
    桥号 = 桥["桥号"]
    上限 = 取上限(c, 桥号)
    在册行 = 钉中行(c, 桥号)
    挂数 = len(在册行)
    残数 = c.execute(
        "SELECT COUNT(*) FROM 容量册 WHERE 桥号=? AND 态='残'", (桥号,)
    ).fetchone()[0]
    拒账数 = c.execute(
        "SELECT COUNT(*) FROM 容量拒账 WHERE 桥号=?", (桥号,)
    ).fetchone()[0]
    拒行 = [dict(r) for r in c.execute(
        "SELECT * FROM 容量拒账 WHERE 桥号=? ORDER BY 记时 DESC, 拒号 DESC LIMIT 20",
        (桥号,),
    ).fetchall()]
    在册 = [dict(r) for r in 在册行]
    容证号 = [r["容证号"] for r in 在册行]
    if 挂数 > 上限:
        态, 灯色 = "超容漂移", "红"
    elif 挂数 >= 上限:
        态, 灯色 = "钉满", "绿"
    elif 残数 > 0:
        态, 灯色 = "容内有残", "绿"
    else:
        态, 灯色 = "容内", "绿"
    return {
        "量法": 量法,
        "桥号": 桥号,
        "桥名": 桥["名"],
        "所属域": 桥["所属域"],
        "桥态": 桥["态"],
        "容量上限": 上限,
        "挂数": 挂数,
        "水位": 挂数,  # 仪表水位读数 = 计数册挂数（不是并行计数器）
        "态": 态,
        "灯色": 灯色,
        "满": 挂数 >= 上限,
        "容证号": 容证号,
        "在册": 在册,
        "残数": 残数,
        "拒账数": 拒账数,
        "拒行": 拒行,
    }


def 桥概览(c, 桥号: str) -> dict:
    """供 /桥盘台 每行同屏带容量。"""
    s = 容量状态(c, 桥号)
    return {
        "容量上限": s["容量上限"],
        "挂数": s["挂数"],
        "容量态": s["态"],
        "灯色": s["灯色"],
        "残数": s["残数"],
        "拒账数": s["拒账数"],
    }


def _写拒账(c, *, 桥, 上限, 口名, 挂手, 票号, 原因, 文案) -> dict:
    桥号 = 桥["桥号"]
    挂数 = c.execute(
        "SELECT COUNT(*) FROM 容量册 WHERE 桥号=? AND 态='钉'", (桥号,)
    ).fetchone()[0]
    在册 = [r["容证号"] for r in 钉中行(c, 桥号)]
    拒号 = 新号("拒")
    c.execute(
        """INSERT INTO 容量拒账
           (拒号,容证号,桥号,口名,挂手,错码,文案,原因,挂数,上限,在册容证,记时)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (拒号, 票号, 桥号, 口名, 挂手, 错码, 文案, 原因, 挂数, 上限,
         json.dumps(在册, ensure_ascii=False), 现在()),
    )
    return {
        "detail": 文案,
        "ok": False,
        "错码": 错码,
        "文案": 文案,
        "原因": 原因,
        "拒号": 拒号,
        "容证号": 票号,  # 超容拒行落容证号（本笔尝试票）
        "桥号": 桥号,
        "桥名": 桥["名"],
        "口名": 口名,
        "挂手": 挂手,
        "挂数": 挂数,
        "上限": 上限,
        "在册容证号": 在册,
        "量法": 量法,
    }


def _容量过闸(c, *, 桥, 口名: str, 挂手: str, 容证号: str, 来源: str) -> dict:
    """在已开启的 BEGIN IMMEDIATE 事务内执行计数册闸。

    返回 {"允许": True, ...} 或 {"允许": False, "载荷": {...}}；
    拒账行已写入当前事务，由调用方 commit（失败闭且拒行不落空）。
    """
    桥号 = 桥["桥号"]
    上限 = 取上限(c, 桥号)
    票号 = 容证号 or 新号("容证")
    挂手 = 挂手 or "未署名"

    # 1) 邻桥容量票串抬：携来的容证号已在册且属于别的桥 → 失败闭。
    if 容证号:
        旧 = c.execute(
            "SELECT 桥号, 态 FROM 容量册 WHERE 容证号=?", (容证号,)
        ).fetchone()
        if 旧 is not None and 旧["桥号"] != 桥号:
            载荷 = _写拒账(
                c, 桥=桥, 上限=上限, 口名=口名 or f"串票-{容证号}",
                挂手=挂手, 票号=票号,
                原因="邻桥容量票串抬本桥",
                文案=f"{错码}：邻桥容量票不得串抬本桥",
            )
            return {"允许": False, "载荷": 载荷}

    # 2) 本桥同口已持钉证：连点不重复计为两笔容内挂。
    if 口名:
        重 = c.execute(
            "SELECT 1 FROM 容量册 WHERE 桥号=? AND 口名=? AND 态='钉'",
            (桥号, 口名),
        ).fetchone()
        if 重 is not None:
            载荷 = _写拒账(
                c, 桥=桥, 上限=上限, 口名=口名, 挂手=挂手, 票号=票号,
                原因="同口已持容证，连点不重复计数",
                文案=f"{错码}：同口已挂",
            )
            return {"允许": False, "载荷": 载荷}
    else:
        口名 = f"brcap-{桥号[-6:]}-{uuid.uuid4().hex[:6]}"

    # 3) 计数册判满（事务持写锁，count→insert 原子）。
    挂数 = c.execute(
        "SELECT COUNT(*) FROM 容量册 WHERE 桥号=? AND 态='钉'", (桥号,)
    ).fetchone()[0]
    if 挂数 >= 上限:
        载荷 = _写拒账(
            c, 桥=桥, 上限=上限, 口名=口名, 挂手=挂手, 票号=票号,
            原因="超容", 文案=错码,  # 第三人回包固定文案： exactly 桥口容量闸
        )
        return {"允许": False, "载荷": 载荷}

    # 4) 容内准入：写计数册，计数上抬。
    c.execute(
        """INSERT INTO 容量册
           (容证号,桥号,口名,挂手,缆号,态,来源,袋,入册时)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (票号, 桥号, 口名, 挂手, "", "钉", 来源, "", 现在()),
    )
    return {"允许": True, "容证号": 票号, "口名": 口名,
            "挂数": 挂数 + 1, "上限": 上限}


def 容量挂(c, *, 桥号: str = "", 口名: str = "", 挂手: str = "",
          容证号: str = "", 来源: str = "容量页", 建表: bool = True) -> dict:
    """容量页挂一笔：容内绿且计数上抬；超容抛 容量闸拒绝（HTTP 400 固定文案）。"""
    if 建表:
        初始化(c)
    c.execute("BEGIN IMMEDIATE")
    try:
        桥 = 解析桥(c, 桥号)
        if 桥 is None:
            c.rollback()
            raise 容量闸异常("无可用桥盘，请先建桥或载入料袋")
        if 桥["态"] != "开":
            c.rollback()
            raise 容量闸异常("封印桥不可挂缆")
        果 = _容量过闸(
            c, 桥=桥, 口名=口名, 挂手=挂手, 容证号=容证号, 来源=来源
        )
        c.commit()
        if not 果["允许"]:
            raise 容量闸拒绝(果["载荷"])
        return {
            "ok": True, "错码": "", "文案": "容内挂入册",
            "容证号": 果["容证号"], "口名": 果["口名"],
            "桥号": 桥["桥号"], "挂数": 果["挂数"], "容量上限": 果["上限"],
            "态": "钉满" if 果["挂数"] >= 果["上限"] else "容内",
            "状态": 容量状态(c, 桥["桥号"]),
        }
    except 容量闸拒绝:
        raise
    except 容量闸异常:
        raise
    except Exception:
        c.rollback()
        raise


def 登记挂缆(c, *, 桥, 口名: str, 域号: str, 挂手: str = "挂缆单") -> dict:
    """主链 /挂缆入桥 过闸：容量册容证与挂缆单同一事务写入，杜绝半截。"""
    初始化(c)
    c.execute("BEGIN IMMEDIATE")
    try:
        果 = _容量过闸(
            c, 桥=桥, 口名=口名, 挂手=挂手, 容证号="", 来源="挂缆单"
        )
        if not 果["允许"]:
            c.commit()  # 拒账落册
            raise 容量闸拒绝(果["载荷"])
        缆号 = 新号("缆")
        c.execute(
            "INSERT INTO 挂缆单(缆号,口名,桥号,域号,态,挂时) VALUES(?,?,?,?,?,?)",
            (缆号, 口名, 桥["桥号"], 域号, "挂", 现在()),
        )
        c.execute(
            "UPDATE 容量册 SET 缆号=? WHERE 容证号=?",
            (缆号, 果["容证号"]),
        )
        c.commit()
        return {"缆号": 缆号, "容证号": 果["容证号"],
                "挂数": 果["挂数"], "上限": 果["上限"]}
    except 容量闸拒绝:
        raise
    except Exception:
        c.rollback()
        raise


def 邻桥串挂(c, *, 本桥号: str, 邻桥号: str = "", 容证号: str = "") -> dict:
    """拿邻桥容量票到本桥串抬：必须失败闭，本桥停在挂前水位。"""
    初始化(c)
    本桥 = 解析桥(c, 本桥号)
    if 本桥 is None:
        raise 容量闸异常("本桥不存在")
    票 = 容证号
    if not 票:
        邻桥 = 解析桥(c, 邻桥号) if 邻桥号 else c.execute(
            "SELECT * FROM 桥盘台 WHERE 桥号!=? ORDER BY 建时 DESC LIMIT 1",
            (本桥号,),
        ).fetchone()
        if 邻桥 is None:
            raise 容量闸异常("无邻桥容量票可串")
        证 = c.execute(
            "SELECT 容证号 FROM 容量册 WHERE 桥号=? AND 态='钉' ORDER BY 入册时 LIMIT 1",
            (邻桥["桥号"],),
        ).fetchone()
        if 证 is None:
            raise 容量闸异常("邻桥无在册容量票")
        票 = 证["容证号"]
    return 容量挂(
        c, 桥号=本桥号, 容证号=票, 口名=f"串票-{票}",
        挂手="邻桥串票", 来源="邻桥串抬", 建表=False,
    )


def 设上限(c, 桥号: str, 上限: int) -> dict:
    初始化(c)
    桥 = 解析桥(c, 桥号)
    if 桥 is None:
        raise 容量闸异常("桥不存在，无法设容量上限")
    try:
        上限值 = int(上限)
    except (TypeError, ValueError):
        raise 容量闸异常("容量上限须为整数")
    if not 1 <= 上限值 <= 64:
        raise 容量闸异常("容量上限须在 1..64 之间")
    c.execute(
        """INSERT INTO 容量桥档(桥号,名,上限,预置时) VALUES(?,?,?,?)
           ON CONFLICT(桥号) DO UPDATE SET 上限=excluded.上限, 名=excluded.名""",
        (桥号, 桥["名"], 上限值, 现在()),
    )
    c.commit()
    return {"ok": True, "桥号": 桥号, "容量上限": 上限值, "状态": 容量状态(c, 桥号)}


def 写残证(c, *, 桥号: str = "", 口名: str = "", 容证号: str = "",
          挂手: str = "半写人") -> dict:
    """注入一笔半写容证（态='残'）：模拟容证半写拉起的残料，不计挂数。"""
    初始化(c)
    桥 = 解析桥(c, 桥号)
    if 桥 is None:
        raise 容量闸异常("无可用桥盘")
    票号 = 容证号 or 新号("容证残")
    c.execute(
        """INSERT OR IGNORE INTO 容量册
           (容证号,桥号,口名,挂手,缆号,态,来源,袋,入册时)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (票号, 桥["桥号"], 口名 or f"half-{uuid.uuid4().hex[:6]}",
         挂手, "", "残", "半写演练", "", 现在()),
    )
    c.commit()
    return {"ok": True, "容证号": 票号, "桥号": 桥["桥号"], "状态": 容量状态(c, 桥["桥号"])}


def 清残(c, 桥号: str = "") -> dict:
    """半截超容清残：单独可点；只清 态='残'，钉中挂数与水位不动。"""
    初始化(c)
    if 桥号:
        cur = c.execute("DELETE FROM 容量册 WHERE 态='残' AND 桥号=?", (桥号,))
        范围 = 桥号
    else:
        cur = c.execute("DELETE FROM 容量册 WHERE 态='残'")
        范围 = "全部"
    清残数 = cur.rowcount
    清号 = 新号("清残")
    c.execute(
        "INSERT INTO 容量清残账(清号,桥号,清残数,记时) VALUES(?,?,?,?)",
        (清号, 范围, 清残数, 现在()),
    )
    c.commit()
    return {
        "ok": True, "清号": 清号, "清残数": 清残数,
        "状态": 容量状态(c, 桥号) if 桥号 else None,
    }


def _确保域桥(c, *, 域号: str, 域名: str, 桥号: str, 桥名: str) -> None:
    ts = 现在()
    c.execute(
        "INSERT OR IGNORE INTO 网域袋(域号,名,态,入册时) VALUES(?,?,?,?)",
        (域号, 域名 or 域号, "活", ts),
    )
    c.execute(
        "INSERT OR IGNORE INTO 桥盘台(桥号,名,所属域,态,建时) VALUES(?,?,?,?,?)",
        (桥号, 桥名 or 桥号, 域号, "开", ts),
    )


def 载入料袋(c, 袋名: str, 料袋根: str | Path | None = None) -> dict:
    """载入 br_cap_full / br_cap_over 料袋：二人预置钉满（幂等）。"""
    初始化(c)
    路径 = 解析料袋路径(袋名, 料袋根)
    if 路径 is None:
        raise 容量闸异常(f"找不到料袋 {袋名}（应含 袋.json）")
    袋 = json.loads(路径.read_text(encoding="utf-8"))
    桥号 = 袋["桥号"]
    上限 = int(袋.get("上限", 默认上限))
    _确保域桥(c, 域号=袋.get("所属域", "域甲"),
            域名=袋.get("所属域名", 袋.get("所属域", "域甲")),
            桥号=桥号, 桥名=袋.get("桥名", 桥号))
    c.execute(
        """INSERT INTO 容量桥档(桥号,名,上限,预置时) VALUES(?,?,?,?)
           ON CONFLICT(桥号) DO UPDATE SET 上限=excluded.上限, 名=excluded.名""",
        (桥号, 袋.get("桥名", 桥号), 上限, 现在()),
    )
    预置数 = 0
    for p in 袋.get("预置", []):
        c.execute(
            """INSERT OR IGNORE INTO 容量册
               (容证号,桥号,口名,挂手,缆号,态,来源,袋,入册时)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (p["容证号"], 桥号, p["口名"], p.get("挂手", ""), "",
             "钉", "料袋预置", 袋.get("袋号", 袋名), p.get("入册时", 现在())),
        )
        预置数 += 1
    邻状态 = None
    邻 = 袋.get("邻桥")
    if 邻:
        邻桥号 = 邻["桥号"]
        _确保域桥(c, 域号=邻.get("所属域", "域乙"),
                域名=邻.get("所属域名", 邻.get("所属域", "域乙")),
                桥号=邻桥号, 桥名=邻.get("桥名", 邻桥号))
        c.execute(
            """INSERT INTO 容量桥档(桥号,名,上限,预置时) VALUES(?,?,?,?)
               ON CONFLICT(桥号) DO UPDATE SET 上限=excluded.上限, 名=excluded.名""",
            (邻桥号, 邻.get("桥名", 邻桥号), int(邻.get("上限", 默认上限)), 现在()),
        )
        for p in 邻.get("预置", []):
            c.execute(
                """INSERT OR IGNORE INTO 容量册
                   (容证号,桥号,口名,挂手,缆号,态,来源,袋,入册时)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (p["容证号"], 邻桥号, p["口名"], p.get("挂手", ""), "",
                 "钉", "料袋邻桥", 袋.get("袋号", 袋名), p.get("入册时", 现在())),
            )
        邻状态 = 容量状态(c, 邻桥号)
    c.commit()
    return {
        "ok": True,
        "袋名": 袋.get("袋号", 袋名),
        "题": 袋.get("题", ""),
        "路径": str(路径),
        "桥号": 桥号,
        "预置数": 预置数,
        "状态": 容量状态(c, 桥号),
        "邻桥状态": 邻状态,
    }


def 拒账列表(c, 桥号: str = "", limit: int = 100) -> list[dict]:
    初始化(c)
    if 桥号:
        rows = c.execute(
            "SELECT * FROM 容量拒账 WHERE 桥号=? ORDER BY 记时 DESC, 拒号 DESC LIMIT ?",
            (桥号, limit),
        ).fetchall()
    else:
        rows = c.execute(
            "SELECT * FROM 容量拒账 ORDER BY 记时 DESC, 拒号 DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def 容量闸核(c) -> dict:
    """桥纽核的容量段：核回容量、钉中挂数、拒有无、残待清。"""
    初始化(c)
    问题: list[str] = []
    桥档 = []
    桥号集合 = {r["桥号"] for r in c.execute("SELECT 桥号 FROM 桥盘台").fetchall()}
    桥号集合 |= {r["桥号"] for r in c.execute("SELECT DISTINCT 桥号 FROM 容量册").fetchall()}
    桥号集合 |= {r["桥号"] for r in c.execute("SELECT 桥号 FROM 容量桥档").fetchall()}
    钉合计 = 0
    残合计 = 0
    拒合计 = c.execute("SELECT COUNT(*) FROM 容量拒账").fetchone()[0]
    for bid in sorted(桥号集合):
        s = 容量状态(c, bid)
        钉合计 += s["挂数"]
        残合计 += s["残数"]
        桥档.append({
            "桥号": bid, "桥名": s["桥名"], "容量上限": s["容量上限"],
            "钉中挂数": s["挂数"], "残数": s["残数"], "拒账数": s["拒账数"],
            "态": s["态"], "灯色": s["灯色"], "容证号": s["容证号"],
        })
        if s["挂数"] > s["容量上限"]:
            问题.append(
                f"桥{bid}钉中挂数{s['挂数']}超容量上限{s['容量上限']}（计数册漂移）"
            )
        if s["残数"] > 0:
            问题.append(f"桥{bid}有半截残证{s['残数']}笔，须清残")
    return {
        "量法": 量法,
        "桥档": 桥档,
        "钉中挂数": 钉合计,
        "残数": 残合计,
        "拒账数": 拒合计,
        "拒有无": "有" if 拒合计 > 0 else "无",
        "问题": 问题,
    }
