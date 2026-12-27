"use strict";
const key = location.hash.slice(1) || sessionStorage.getItem("agenthub-key") || "";
if(key)sessionStorage.setItem("agenthub-key",key);
history.replaceState(null, "", "/");
const $ = id => document.getElementById(id);
let snapshot = null, selection = [], previous = "";
const n = v => v == null ? "—" : Number(v).toLocaleString();
const money = v => v == null ? "—" : "$" + Number(v).toFixed(4);
const el = (tag,text,cls) => {const e=document.createElement(tag); if(text!==undefined)e.textContent=text; if(cls)e.className=cls; return e;};
function error(message){$("error").textContent=message;$("error").style.display=message?"block":"none";}
async function api(path,data){
  if(!key)throw new Error("Open the full local URL printed by AgentHub.");
  const opts={headers:{"X-AgentHub-Key":key}};
  if(data!==undefined)Object.assign(opts,{method:"POST",headers:{...opts.headers,"Content-Type":"application/json"},body:JSON.stringify(data)});
  const res=await fetch(path,opts), body=await res.json();
  if(!res.ok)throw new Error(body.error||"Request failed");return body;
}
function btn(label,fn,cls){const b=el("button",label,cls);b.type="button";b.onclick=fn;return b;}
function exportClaude(agent){
  // Export a project-local native definition for manual review and installation.
  const slug=agent.name.toLowerCase().replace(/[^a-z0-9-]+/g,"-").replace(/^-+|-+$/g,"")||"custom-agent";
  const front=["---","name: "+slug,"description: "+JSON.stringify("AgentHub "+agent.role+" specialist"),
    "tools: "+(agent.access==="read"?"Read, Grep, Glob":"Read, Grep, Glob, Edit, Write"),
    "permissionMode: "+(agent.access==="read"?"plan":"acceptEdits"),
    ...(agent.model?["model: "+JSON.stringify(agent.model)]:[]),"---"];
  const blob=new Blob([front.join("\n")+"\n\n"+agent.instructions+"\n"],{type:"text/markdown"});
  const link=el("a");link.href=URL.createObjectURL(blob);link.download=slug+".md";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
function agents(){
  if(!snapshot)return;
  const byid=new Map(snapshot.agents.map(a=>[a.id,a]));
  selection=selection.filter(id=>byid.has(id));
  $("agentlist").replaceChildren(...snapshot.agents.map(a=>{
    const row=el("div",undefined,"agentrow"), label=el("span",a.name);
    label.append(el("small",a.provider+" · "+a.role+" · "+a.access+(snapshot.available[a.provider]?"":" · CLI missing")));
    const actions=el("span",undefined,"actions");
    const add=btn(selection.includes(a.id)?"Added":"+ Add",()=>{if(selection.length<8){selection.push(a.id);agents();}});
    add.disabled=selection.includes(a.id)||snapshot.active;
    actions.append(add);
    if(a.provider==="claude")actions.append(btn("Export",()=>exportClaude(a)));
    const del=btn("×",async()=>{try{await api("/api/delete",{id:a.id});await refresh();}catch(e){error(e.message);}});del.disabled=snapshot.active;del.setAttribute("aria-label","Delete "+a.name);actions.append(del);
    row.append(label,actions);return row;
  }));
  $("selection").replaceChildren(...selection.map((id,i)=>{
    const row=el("li",undefined,"selectedrow"), label=el("span",byid.get(id).name);
    const actions=el("span",undefined,"actions");
    const up=btn("↑",()=>{[selection[i-1],selection[i]]=[selection[i],selection[i-1]];agents();});
    up.disabled=i===0||snapshot.active;
    const down=btn("↓",()=>{[selection[i+1],selection[i]]=[selection[i],selection[i+1]];agents();});
    down.disabled=i===selection.length-1||snapshot.active;
    const remove=btn("Remove",()=>{selection.splice(i,1);agents();});remove.disabled=snapshot.active;
    actions.append(up,down,remove);row.append(label,actions);return row;
  }));
  $("run").disabled=snapshot.active||!selection.length;$("stop").disabled=!snapshot.active;
}
function summarize(rows){
  const real=rows.filter(x=>x.provider!=="demo"), count=real.reduce((s,x)=>s+x.runs,0);
  const known=real.filter(x=>x.input!=null||x.output!=null);
  const tokens=known.reduce((s,x)=>s+(x.input||0)+(x.output||0),0);
  return count+" runs / "+(known.length?n(tokens):"—")+" tokens";
}
async function refresh(){
  try{
    snapshot=await api("/api/state");
    $("project").textContent="PROJECT / "+snapshot.project;
    $("build").textContent="Build: "+(snapshot.build||"none (--build-command)");
    $("status").textContent=snapshot.active?"● RUNNING":"● IDLE";
    $("providers").textContent=Object.entries(snapshot.available).map(([p,ok])=>p+": "+(ok?"ready":"not installed")).join("  |  ");
    $("five").textContent=summarize(snapshot.totals["5h"]);
    $("week").textContent=summarize(snapshot.totals["7d"]);
    const vals=snapshot.totals["7d"].map(x=>x.cost_usd).filter(x=>x!=null);
    $("cost").textContent=money(vals.length?vals.reduce((a,b)=>a+b,0):null);
    $("usage").replaceChildren(...Object.entries(snapshot.totals).flatMap(([window,rows])=>rows.map(x=>{
      const r=el("tr");[window,x.provider,n(x.runs),n(x.input),n(x.output),n(x.cache_read),n(x.cache_write),money(x.cost_usd)].forEach(v=>r.append(el("td",v)));return r;
    })));
    if(snapshot.claude_history){
      $("history-note").textContent="Claude transcript metadata only · "+snapshot.claude_history.files+" recent files"+(snapshot.claude_history.partial?" · partial scan":"")+" · not added to Hub totals";
      $("history").replaceChildren(...Object.entries(snapshot.claude_history.windows).flatMap(([window,rows])=>rows.map(x=>{
        const r=el("tr");[window,x.agent,x.model,n(x.messages),n(x.input),n(x.output),n(x.cache_read),n(x.cache_write)].forEach(v=>r.append(el("td",v)));return r;
      })));
    }
    const serialized=JSON.stringify(snapshot.runs);
    if(serialized!==previous){
      previous=serialized;
      const opened=new Set([...$("log").querySelectorAll("details[open]")].map(d=>d.dataset.id));
      $("log").replaceChildren(...snapshot.runs.map(r=>{
        const d=el("details"), s=el("summary",new Date(r.started*1000).toLocaleString()+" · "+r.agent+" · "+r.provider+" · "+r.status,r.status);
        d.dataset.id=r.id;d.open=opened.has(r.id);d.append(s,el("pre",r.answer||"Waiting…"));
        return d;
      }));
    }
    agents();
  }catch(e){error(e.message);}
}
$("builder").onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));for(const k of ["turns","timeout","budget"])data[k]=Number(data[k]);try{await api("/api/agent",data);e.target.reset();error("");await refresh();}catch(ex){error(ex.message);}};
$("runner").onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{await api("/api/run",{task:f.get("task"),agents:selection,daily_limit:Number(f.get("daily_limit")),allow_edits:f.has("allow_edits")});error("");await refresh();}catch(ex){error(ex.message);}};
$("stop").onclick=async()=>{try{await api("/api/stop",{});await refresh();}catch(e){error(e.message);}};
refresh();setInterval(refresh,2000);
