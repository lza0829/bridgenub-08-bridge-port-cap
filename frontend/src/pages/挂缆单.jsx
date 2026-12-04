import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";
import 容量徽 from "../容量徽.jsx";

export default function 挂缆单() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const [tick, setTick] = useState(0);
  const 刷新 = async () => {
    set错("");
    try {
      setRows(await 取("/挂缆单"));
      setTick((t) => t + 1);
    } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  const 最新 = rows.find((r) => r.态 === "挂" || r.态 === "忙");
  return (
    <div className="卡">
      <h2>挂缆单</h2>
      <p>口挂入桥即过桥口容量闸：容内挂计数上抬，超容挂固定回「桥口容量闸」红拒；占忙后再强拆应落拆缆账。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/挂缆入桥", {}); await 刷新(); } catch (e) { set错(e.data?.文案 || e.data?.detail || String(e.message || e)); await 刷新(); } }}>挂缆入桥</button>
        <button className="次主" disabled={!最新} onClick={async () => { try { await 发("/占忙点", { 缆号: 最新.缆号 }); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>占忙点</button>
        <button disabled={!最新} onClick={async () => { try { await 发("/强拆挂缆", { 缆号: 最新.缆号 }); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>强拆</button>
        <button onClick={刷新}>刷新</button>
      </div>
      <div className="容徽行"><容量徽 tick={tick} /></div>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
