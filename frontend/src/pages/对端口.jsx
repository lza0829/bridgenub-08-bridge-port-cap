import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";
import 容量徽 from "../容量徽.jsx";

export default function 对端口() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const [tick, setTick] = useState(0);
  const 刷新 = async () => {
    set错("");
    try {
      setRows(await 取("/对端口"));
      setTick((t) => t + 1);
    } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  return (
    <div className="卡">
      <h2>对端口</h2>
      <p>虚接口两端分挂两网域；演示成对写入甲端/乙端。挂口容量计数按桥归集，本屏容量徽与桥盘台/挂缆单/联通屏同票。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/演示成对"); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>演示成对</button>
        <button onClick={刷新}>刷新</button>
      </div>
      <div className="容徽行"><容量徽 tick={tick} /></div>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
