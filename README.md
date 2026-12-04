# 桥纽 Bridgenub

虚接口成对 → 桥接挂口 → 网域附着 → 忙点拆缆与连通核证。

- 前端 http://127.0.0.1:7700
- 接口 http://127.0.0.1:12700

## 桥口容量闸（08-bridge-port-cap）

空桩「桥口容量闸」已实装。量法只贯彻一种——**计数册**：`容量册` 中 `态='钉'` 的容证行数即挂数，
每桥上限是 `容量桥档.上限` 常量（默认 2，二人预置、第三人触发超容）。不存在第二份水位计数，
仪表读数永远是计数册 COUNT；超容挂在 `BEGIN IMMEDIATE` 事务内计数判定并失败闭，拒行落 `容量拒账`
（含拒号与本次容证号），第三人超挂回包 `detail` / `错码` / `文案` 固定为 **「桥口容量闸」**。

- 容内钉满：`br_cap_full/`（桥 `桥-br-cap-full`，预置两张钉中证 `容证-brfull-0001/0002`）
- 超容材料：`br_cap_over/`（主桥超容对撞 + 半截残证 + 邻桥容量票桥 `桥-br-cap-neighbor` + 临界对撞）
- 交付测试（命名分册在仓库根，分文件）：
  - `test_容内钉满.py` —— 容内挂计数上抬、钉满绿灯、容证号与挂数对拍、主链挂缆集成
  - `test_超容再挂.py` —— 第三人固定文案红拒、连点不双涨、拒行落容证号、
    超容并发对撞失败闭、临界双挂恰好一成一拒、邻桥票不得串抬本桥
  - `backend/tests/test_半截超容清残.py` —— 残证半写重启后不假涨、停在二人水位、清残单独可点、核账回正
- 对撞脚本：`scripts/超容双挂对撞.py`（标准库即可运行，14 项断言）

### 运行

```bash
# 全量测试（在仓库根 /workspace 执行；根下两个命名分册 + backend/tests 全部收集，无重名冲突）
/tmp/brvenv/bin/pytest -q
# 只跑交付命名的两个分册（按题面文件名直接调用）
/tmp/brvenv/bin/pytest test_容内钉满.py test_超容再挂.py -q
# 半截清残分册（随后端测试 home 放在 backend/tests/）
cd backend && /tmp/brvenv/bin/pytest tests/test_半截超容清残.py -q

# 并发对撞（系统 python3 亦可，仅用标准库 + 项目代码）
python3 scripts/超容双挂对撞.py

# 起服务（后端 12700 / 前端 7700，Vite 已代理 /api）
cd backend && env '数据目录=/tmp/brcap-live' '料袋根=/workspace' /tmp/brvenv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 12700
cd frontend && npm run dev -- --host 127.0.0.1 --port 7700

# 前端构建
cd frontend && npm run build
```

页面入口：侧栏「桥口容量闸」(`/容量闸`) 为容量故事专属页；`桥盘台`、`挂缆单`、`对端口`、`联通屏`
均挂同一服务端驱动的 `容量徽`（只渲染 `/容量闸/状态` 的计数，本地不做任何加减），`桥纽核`
新增「桥口容量核」段，回容量上限、钉中挂数合计、半截残证与拒有无。容量故事线只讲单桥挂口上限计数，
不混入功能互斥账。
