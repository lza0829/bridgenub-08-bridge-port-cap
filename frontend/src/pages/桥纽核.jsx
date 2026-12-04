import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 桥纽核() {
  const [核, set核] = useState(null);
  const [错, set错] = useState("");
  const 刷新 = async () => {
    set错("");
    try { set核(await 取("/桥纽核")); } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  const 容 = 核?.容量;
  return (
    <div className="卡">
      <h2>桥纽核</h2>
      <p>域 / 对端 / 桥 / 挂缆同票核对；容量段核回容量上限、钉中挂数、拒行有无与半截残。</p>
      <div className="钮行"><button className="主" onClick={刷新}>再核</button></div>
      {错 && <p className="错">{错}</p>}
      {核 && (
        <>
          <p className={核.核对位 === "通过" ? "过" : "漂"}>核对位：{核.核对位}</p>
          {核.问题?.length > 0 && (
            <ul>{核.问题.map((x, i) => <li key={i}>{x}</li>)}</ul>
          )}
          <div className="格" style={{ marginTop: 12 }}>
            {Object.entries(核.总览 || {}).map(([k, v]) => (
              <div className="项" key={k}><span>{k}</span><b>{v}</b></div>
            ))}
          </div>
          {容 && (
            <>
              <h3 className="闸小标题">桥口容量核（量法：{容.量法}）</h3>
              <div className="格">
                <div className="项"><span>容量上限（各桥常量）</span><b>{(容.桥档 || []).map((x) => x.容量上限).join(" / ") || "—"}</b></div>
                <div className="项"><span>钉中挂数合计</span><b>{容.钉中挂数}</b></div>
                <div className="项"><span>半截残证</span><b>{容.残数}</b></div>
                <div className="项"><span>拒行 / 拒有无</span><b>{容.拒账数} · {容.拒有无}</b></div>
              </div>
              <Table
                rows={容.桥档 || []}
                cols={["桥号", "桥名", "容量上限", "钉中挂数", "残数", "拒账数", "态", "灯色"]}
              />
              <p className="空" style={{ marginTop: 8 }}>
                容证号与挂数同屏可对拍：各桥「钉中挂数」即该桥计数册钉中容证行数。
              </p>
            </>
          )}
        </>
      )}
    </div>
  );
}
