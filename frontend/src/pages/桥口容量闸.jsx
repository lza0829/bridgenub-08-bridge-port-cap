import { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

function 拒盒({ d }) {
  if (!d) return null;
  return (
    <div className="拒盒" role="alert">
      <div className="拒盒题">
        <span className="错码签">{d.错码 || "桥口容量闸"}</span>
        <b>{d.文案 || d.detail || "桥口容量闸"}</b>
        {d.原因 && <span className="原因签">原因：{d.原因}</span>}
      </div>
      <div className="拒盒行">
        <span>第三人回包容证号：<code>{d.容证号 || "—"}</code></span>
        {d.拒号 && <span>拒行号：<code>{d.拒号}</code></span>}
      </div>
      <div className="拒盒行">
        <span>本桥水位：<b>{d.挂数}</b> / 上限 <b>{d.上限}</b>（停在挂前水位）</span>
      </div>
      {Array.isArray(d.在册容证号) && d.在册容证号.length > 0 && (
        <div className="拒盒行">
          <span>在册容证（满额凭证）：</span>
          {d.在册容证号.map((x) => <code className="证签" key={x}>{x}</code>)}
        </div>
      )}
    </div>
  );
}

export default function 桥口容量闸() {
  const [桥表, set桥表] = useState([]);
  const [桥号, set桥号] = useState("");
  const [s, setS] = useState(null);
  const [成, set成] = useState("");
  const [拒, set拒] = useState(null);
  const [普通错, set普通错] = useState("");
  const [tick, setTick] = useState(0);
  const [忙, set忙] = useState("");

  const 刷新桥表 = async () => {
    try {
      const rows = await 取("/桥盘台");
      set桥表(rows);
      set桥号((旧) => 旧 || (rows[0]?.桥号 || ""));
    } catch {
      /* 桥表读不到时状态区会提示 */
    }
  };

  const 刷新状态 = async (bid = 桥号) => {
    try {
      const q = bid ? `?桥号=${encodeURIComponent(bid)}` : "";
      setS(await 取("/容量闸/状态" + q));
      set普通错("");
    } catch (e) {
      set普通错(String(e.message || e));
    }
  };

  useEffect(() => {
    刷新桥表();
  }, []);
  useEffect(() => {
    刷新状态(桥号);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [桥号, tick]);

  const 动作 = async (名, fn) => {
    set忙(名);
    set普通错("");
    set成("");
    set拒(null);
    try {
      const r = await fn();
      if (r && r.文案 && r.ok !== false) set成(r.文案 || "操作完成");
      await 刷新桥表();
      setTick((t) => t + 1);
      return r;
    } catch (e) {
      if (e.data && (e.data.错码 || e.data.detail)) {
        set拒(e.data); // 超容/串票结构化红框（固定桥口容量闸文案）
      } else {
        set普通错(String(e.message || e));
      }
      setTick((t) => t + 1);
    } finally {
      set忙("");
    }
  };

  const 载入袋 = async (袋) => {
    const r = await 动作("载入" + 袋, () => 发("/容量闸/载入料袋", { 袋 }));
    if (r?.桥号) set桥号(r.桥号);
  };

  const 容内挂 = () =>
    动作("容内挂", () =>
      发("/容量闸/挂", { 桥号, 挂手: "容内操作人", 来源: "容量页" }),
    ).then((r) => {
      if (r?.ok) set成(`容内挂入册：容证号 ${r.容证号}，计数上抬至 ${r.挂数}/${r.容量上限}`);
    });

  const 超容再挂 = () =>
    动作("超容再挂", () =>
      发("/容量闸/挂", { 桥号, 挂手: "第三人", 口名: `cap-over-${Date.now()}`, 来源: "容量页" }),
    );

  const 清残 = () =>
    动作("清残", async () => {
      const r = await 发("/容量闸/清残", { 桥号 });
      set成(`半截清残完成：清除残证 ${r.清残数} 笔，钉中挂数不动`);
      return r;
    });

  const 造残 = () =>
    动作("造残", () =>
      发("/容量闸/造残", { 桥号, 挂手: "半写人" }),
    ).then((r) => {
      if (r?.ok) set成(`已注入半写残证 ${r.容证号}（不计挂数，可单独清残）`);
    });

  const 邻桥串抬 = () =>
    动作("邻桥串抬", () =>
      发("/容量闸/邻票串挂", { 本桥号: 桥号 }),
    );

  const pct = s ? Math.max(0, Math.min(100, Math.round((s.挂数 / Math.max(1, s.容量上限)) * 100))) : 0;
  const 色 = s?.灯色 === "红" ? "红" : s?.残数 > 0 ? "黄" : "绿";
  const 对拍一致 = s ? s.容证号.length === s.挂数 : false;

  return (
    <div className="卡 容量页">
      <h2>桥口容量闸</h2>
      <p>
        单桥挂口上限计数：量法只贯彻<b>计数册</b>一种——容量册钉中容证行数即挂数，
        上限是二人预置常量（默认 2）。容内挂计数逐笔上抬、钉满显绿；第三人超挂必红拒，
        回包固定错码文案「桥口容量闸」；半截残证不假涨，清残单独可点；邻桥容量票不得串抬本桥。
      </p>

      <div className="钮行">
        <button className="主" disabled={忙 !== ""} onClick={() => 载入袋("br_cap_full")}>
          载入满袋 br_cap_full（二人钉满）
        </button>
        <button className="次主" disabled={忙 !== ""} onClick={() => 载入袋("br_cap_over")}>
          载入超容袋 br_cap_over（含残/邻桥票）
        </button>
        <button onClick={() => { setTick((t) => t + 1); 刷新桥表(); }}>刷新</button>
      </div>

      <div className="闸选行">
        <label>
          本桥：
          <select value={桥号} onChange={(e) => set桥号(e.target.value)}>
            {!桥表.length && <option value="">（暂无桥，先载入料袋或演示建桥）</option>}
            {桥表.map((b) => (
              <option key={b.桥号} value={b.桥号}>
                {b.名} / {b.桥号}（{b.挂数 ?? 0}/{b.容量上限 ?? 2}）
              </option>
            ))}
          </select>
        </label>
        <span className="量法签">量法：计数册（无并行水位计数器）</span>
      </div>

      {普通错 && <p className="错">{普通错}</p>}
      {成 && <div className="成盒" role="status">{成}</div>}
      <拒盒 d={拒} />

      {s && (
        <>
          <div className={`闸仪 ${色}`}>
            <div className="闸仪数">
              <span className="闸仪大">{s.挂数}</span>
              <span className="闸仪斜">/ {s.容量上限}</span>
            </div>
            <div className="闸仪右">
              <div className="闸条大"><i style={{ width: `${pct}%` }} /></div>
              <div className="闸仪态">
                <span className={`灯签 ${色}`}>● {s.态}</span>
                <span>仪表水位（=计数册挂数）：{s.水位}</span>
                <span>残证：{s.残数}｜拒行：{s.拒账数}</span>
              </div>
            </div>
          </div>

          <div className="钮行">
            <button className="主" disabled={忙 !== "" || s.满} onClick={容内挂}>
              容内挂一笔（计数上抬）
            </button>
            <button className="红主" disabled={忙 !== ""} onClick={超容再挂}>
              超容再挂 · 第三人（应红拒）
            </button>
            <button className="次主" disabled={忙 !== ""} onClick={清残}>
              半截超容清残（单独可点）
            </button>
            <button disabled={忙 !== ""} onClick={造残}>注入半截残证（演练）</button>
            <button disabled={忙 !== ""} onClick={邻桥串抬}>邻桥容量票串抬演练</button>
          </div>
          {s.满 && <p className="过">本桥已二人钉满（绿）：再挂即超容，点「超容再挂」看固定红拒。</p>}

          <h3 className="闸小标题">容证号 × 挂数 同屏对拍</h3>
          <div className="对拍行">
            <span className={`对拍果 ${对拍一致 ? "过" : "漂"}`}>
              {对拍一致 ? "✔ 对拍一致" : "✘ 对拍不一致"}：容证 {s.容证号.length} 张 ＝ 挂数 {s.挂数}
            </span>
          </div>
          <div className="证签行">
            {s.容证号.length === 0 && <span className="空">暂无钉中容证</span>}
            {s.容证号.map((x) => <code className="证签" key={x}>{x}</code>)}
          </div>
          <Table rows={s.在册} cols={["容证号", "口名", "挂手", "态", "缆号", "来源", "入册时"]} />

          <h3 className="闸小标题">超容拒行账（拒行落容证号）</h3>
          <Table
            rows={s.拒行}
            cols={["拒号", "容证号", "挂手", "口名", "错码", "文案", "挂数", "上限", "记时"]}
          />
        </>
      )}
    </div>
  );
}
