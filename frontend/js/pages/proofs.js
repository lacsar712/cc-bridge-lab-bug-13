import { api, badge, esc, mountShell } from "../api.js";

async function refresh() {
  const locks = (await api("/api/locks")).列表.filter((x) => x.状态 === "待证");
  document.getElementById("待证").innerHTML = locks.map((r) => `
    <tr>
      <td><button class="次" data-id="${esc(r.编号)}">选用</button> ${esc(r.编号)}</td>
      <td>${esc(r.走廊编号)}</td>
      <td>${esc(r.金额)} ${esc(r.资产符号)}</td>
      <td class="mono">${esc(r.源交易哈希)}</td>
    </tr>`).join("") || "<tr><td colspan=4>没有待证锁定</td></tr>";
  const proofs = (await api("/api/proofs")).列表;
  document.getElementById("tb").innerHTML = proofs.map((r) => `
    <tr>
      <td>${esc(r.编号)}</td><td><button class="次 详情" data-lock="${esc(r.锁定编号)}">${esc(r.锁定编号)}</button></td>
      <td class="mono" title="完整默克尔根（全串比较，不再截断）">${esc(r.默克尔根)}</td>
      <td>${badge(r.状态, window.__状态色)}</td>
      <td>${esc(r.核验人)}</td><td>${esc(r.核验于)}</td>
    </tr>`).join("") || "<tr><td colspan=6>暂无</td></tr>";
}

async function 打开详情(锁定编号, 对照根 = "") {
  const qs = 对照根 ? ("?对照根=" + encodeURIComponent(对照根)) : "";
  const d = await api("/api/proofs/by-lock/" + encodeURIComponent(锁定编号) + qs);
  const 比 = d.根比对;
  const 撞车 = 比 && 比.截断撞车;
  const 灯 = 比 ? (比.全根一致 ? "ok" : "bad") : "mute";
  document.getElementById("详情").innerHTML = `
    <div class="card">
      <div class="k">证明单 ${esc(d.编号)} · ${esc(d.锁定编号)}</div>
      <div class="v mono" style="word-break:break-all">${esc(d.默克尔根)}</div>
      <div class="k">根长度 ${esc(d.根长度)} ｜ 截断影（前18字符，仅冷档旁证）</div>
      <div class="v mono">${esc(d.截断影)}</div>
      <div class="k">截断落库嫌疑：${d.是否截断落库 ? "是（异常）" : "否（全串落库）"}</div>
      ${比 ? `
        <p><span class="badge ${灯}">全根灯：${esc(比.全根灯)}</span>
        <span class="badge ${比.截断相同 ? "warn" : "mute"}">前缀相同：${比.截断相同 ? "是" : "否"}</span>
        <span class="badge ${撞车 ? "bad" : "ok"}">截断撞车：${撞车 ? "是，异根被前缀放行" : "否"}</span></p>` : ""}
    </div>`;
}

async function main() {
  await mountShell("证明");
  document.getElementById("main").innerHTML = `
    <div class="panel">
      <h2>核验证明</h2>
      <div class="row">
        <label>锁定编号<input id="锁定编号" /></label>
        <label>默克尔根<input id="根" class="mono" style="min-width:260px" placeholder="0x..." /></label>
        <label>见证摘要<input id="见证" style="min-width:260px" placeholder="至少32字符" /></label>
        <label>结论<select id="通过"><option value="1">通过</option><option value="0">驳回</option></select></label>
        <button id="go">提交核验</button>
      </div>
      <p class="提示" id="msg"></p>
    </div>
    <div class="panel"><h2>根比对（全串，识破前缀撞车）</h2>
      <div class="row">
        <label>锁定编号<input id="比锁定" /></label>
        <label>对照默克尔根<input id="比根" class="mono" style="min-width:260px" placeholder="0x..." /></label>
        <button id="比go">全根比对</button>
      </div>
      <p class="提示" id="比msg"></p>
    </div>
    <div class="panel"><h2>证明详情卡片</h2><div id="详情"><p class="提示">点证明单里的锁定编号查看完整根与截断撞车</p></div></div>
    <div class="panel"><h2>待证锁定</h2>
      <table><thead><tr><th>锁定</th><th>走廊</th><th>金额</th><th>源哈希</th></tr></thead><tbody id="待证"></tbody></table>
    </div>
    <div class="panel"><h2>证明单</h2>
      <table><thead><tr><th>编号</th><th>锁定</th><th>默克尔根（完整）</th><th>状态</th><th>核验人</th><th>时间</th></tr></thead><tbody id="tb"></tbody></table>
    </div>`;
  document.getElementById("待证").onclick = (ev) => {
    const btn = ev.target.closest("button[data-id]");
    if (btn) 锁定编号.value = btn.dataset.id;
  };
  document.getElementById("tb").onclick = async (ev) => {
    const btn = ev.target.closest("button.详情");
    if (!btn) return;
    try { await 打开详情(btn.dataset.lock); } catch (e) { document.getElementById("详情").textContent = e.message; }
  };
  document.getElementById("go").onclick = async () => {
    try {
      await api("/api/proofs/verify", { method: "POST", body: {
        锁定编号: 锁定编号.value, 默克尔根: 根.value, 见证摘要: 见证.value, 通过: 通过.value === "1",
      }});
      msg.textContent = "核验已写入（全根落库，截断影入只读冷档）";
      await refresh();
    } catch (e) { msg.textContent = e.message; }
  };
  document.getElementById("比go").onclick = async () => {
    try {
      const 判 = await api("/api/proofs/root-check", { method: "POST", body: {
        锁定编号: 比锁定.value, 默克尔根: 比根.value,
      }});
      比msg.innerHTML = `<span class="badge ${判.全根一致 ? "ok" : "bad"}">全根灯：${esc(判.全根灯)}</span>
        <span class="badge ${判.截断撞车 ? "bad" : "mute"}">截断撞车：${判.截断撞车 ? "是" : "否"}</span>
        <span class="badge ${判.截断相同 ? "warn" : "mute"}">前缀相同：${判.截断相同 ? "是" : "否"}</span>`;
      await 打开详情(比锁定.value, 比根.value);
    } catch (e) { 比msg.textContent = e.message; }
  };
  await refresh();
}
main().catch((e) => { document.getElementById("main").textContent = e.message; });

