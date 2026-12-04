import { useEffect, useState } from "react";
import { 取 } from "./api.js";

/**
 * 桥口容量徽：只渲染后端计数册状态（挂数/上限/态），
 * 不在前端做任何本地加减；tick 变化时重新拉取。
 */
export default function 容量徽({ 桥号 = "", tick = 0, 标题 = "容量闸" }) {
  const [s, setS] = useState(null);
  const [错, set错] = useState("");

  useEffect(() => {
    let 活 = true;
    const q = 桥号 ? `?桥号=${encodeURIComponent(桥号)}` : "";
    取("/容量闸/状态" + q)
      .then((d) => {
        if (!活) return;
        setS(d);
        set错("");
      })
      .catch((e) => {
        if (活) set错(String(e.message || e));
      });
    return () => {
      活 = false;
    };
  }, [桥号, tick]);

  if (错) return <span className="容徽 灰" title={错}>容量闸读取失败</span>;
  if (!s) return <span className="容徽 灰">容量仪表加载中…</span>;

  const 分母 = Math.max(1, Number(s.容量上限) || 1);
  const pct = Math.max(0, Math.min(100, Math.round((Number(s.挂数) / 分母) * 100)));
  const 色 = s.灯色 === "红" ? "红" : s.残数 > 0 ? "黄" : "绿";
  return (
    <span
      className={`容徽 ${色}`}
      title={`量法：${s.量法}｜容证 ${s.容证号.length} 张｜拒账 ${s.拒账数} 笔｜残 ${s.残数} 笔`}
    >
      <span className="容徽名">{标题}</span>
      <span className="容徽数">{s.挂数}/{s.容量上限}</span>
      <span className="容徽条"><i style={{ width: `${pct}%` }} /></span>
      <span className="容徽态">
        {s.态}
        {s.残数 > 0 ? `·残${s.残数}` : ""}
      </span>
    </span>
  );
}
