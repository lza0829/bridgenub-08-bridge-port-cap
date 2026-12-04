const 基 = "/api";

export async function 取(path) {
  const r = await fetch(基 + path);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function 发(path, body = {}) {
  const r = await fetch(基 + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const t = await r.text();
  let data;
  try {
    data = t ? JSON.parse(t) : {};
  } catch {
    data = { raw: t };
  }
  if (!r.ok) {
    const e = new Error(data.detail || t || r.statusText);
    e.status = r.status;
    e.data = data; // 容量闸拒回携带 错码/文案/容证号/在册容证，供红框对拍
    throw e;
  }
  return data;
}
