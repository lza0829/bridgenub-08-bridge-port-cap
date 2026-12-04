import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";
import 容量徽 from "../容量徽.jsx";

export default function 桥盘台() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const [tick, setTick] = useState(0);
  const 刷新 = async () => {
    set错("");
    try {
      setRows(await 取("/桥盘台"));
      setTick((t) => t + 1);
    } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  return (
    <div className="卡">
      <h2>桥盘台</h2>
      <p>在指定网域建桥；封印后不可再挂缆。每行同屏带计数册容量（挂数/上限/容量态）。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/演示建桥", { 域号: "域甲" }); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>演示建桥</button>
        <button onClick={刷新}>刷新</button>
      </div>
      <div className="容徽行"><容量徽 tick={tick} /></div>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
