// No model output can trigger an approval event. All rendering is text-only.
const $=id=>document.getElementById(id);
let policy=null,pending=null,busy=false,revoking=false;
async function request(route,body){
  const r=await fetch("/api/operations/"+route,{method:"POST",headers:{"X-Jarvis":"1","Content-Type":"application/json"},body:JSON.stringify(body)});
  const data=await r.json();
  if(!r.ok)throw Error(data.error||"Operation request failed");
  return data;
}
function clearPending(){pending=null;$("opProposal").textContent="No pending proposal.";}
function controls(){
  const usable=!!policy?.enabled&&policy.allowed.length>0&&!busy&&!pending&&!revoking;
  $("opSelect").disabled=!usable;
  $("opPropose").disabled=!usable;
  $("opInterpret").disabled=!usable;
  $("opApprove").disabled=busy||!pending;
  $("opReject").disabled=busy||!pending;
  $("opApply").disabled=busy||revoking||!policy;
  // Revoke remains available during model interpretation. The server revision
  // invalidates any late proposal. In-flight execution cannot be undone.
  $("opRevoke").disabled=!policy;
}
function showPolicy(p){
  if(policy&&p.revision<policy.revision)return;
  policy=p;
  $("opEnabled").checked=p.enabled;
  $("opPermissions").replaceChildren();
  $("opSelect").replaceChildren();
  for(const [key,label] of Object.entries(p.catalogue)){
    const item=document.createElement("label"),box=document.createElement("input");
    box.type="checkbox";box.value=key;box.checked=p.allowed.includes(key);
    item.append(box,document.createTextNode(" "+label));$("opPermissions").append(item);
    if(p.allowed.includes(key)){
      const option=document.createElement("option");option.value=key;option.textContent=label;$("opSelect").append(option);
    }
  }
  $("opStatus").textContent=(p.enabled?"Enabled":"Disabled")+" / policy revision "+p.revision;
  clearPending();controls();
}
function showResult(data){
  if(data.receipt)$("opReceipt").textContent=JSON.stringify(data.receipt,null,2);
  if(data.approval_token&&data.receipt?.disposition==="AWAITING_APPROVAL"){
    pending={token:data.approval_token,revision:policy.revision};
    $("opProposal").textContent=JSON.stringify({capability:data.receipt.capability,target:data.receipt.target,
      operation_id:data.receipt.operation_id,expires_in_seconds:data.expires_in_seconds},null,2);
  }else if(data.no_proposal){
    $("opProposal").textContent="No supported operation proposed. Nothing executed.";
  }
}
async function run(task){
  if(busy)return;
  busy=true;controls();
  try{await task();}catch(e){$("opStatus").textContent=e.message+" — no success inferred";}
  finally{busy=false;controls();}
}
$("opApply").onclick=()=>run(async()=>{
  const enabled=$("opEnabled").checked;
  const allowed=[...$("opPermissions").querySelectorAll("input:checked")].map(x=>x.value);
  const p=await request("policy",{enabled,allowed,revision:policy.revision});
  if(!revoking)showPolicy(p);
});
$("opRevoke").onclick=async()=>{
  if(revoking)return;
  revoking=true;clearPending();controls();
  try{showPolicy(await request("policy",{enabled:false,allowed:[],revision:policy.revision}));}
  catch(e){policy=null;$("opStatus").textContent="Revocation unconfirmed: "+e.message+" — reload to inspect policy.";}
  finally{revoking=false;controls();}
};
function prepare(route,body){
  return run(async()=>{
    const revision=policy.revision;
    const data=await request(route,{...body,revision});
    if(!policy||policy.revision!==revision||revoking)return;
    showResult(data);
  });
}
$("opPropose").onclick=()=>prepare("propose",{capability:$("opSelect").value});
$("opInterpret").onclick=()=>prepare("interpret",{text:$("opRequest").value});
function decide(approve){
  return run(async()=>{
    const p=pending;if(!p)return;
    clearPending();
    const data=await request("decide",{token:p.token,approve});
    showResult(data);
  });
}
$("opApprove").onclick=()=>decide(true);
$("opReject").onclick=()=>decide(false);
$("opLedger").onclick=()=>run(async()=>{
  const data=await request("ledger",{});
  $("opHistory").textContent=JSON.stringify(data.receipts,null,2);
});
controls();
void run(async()=>showPolicy(await request("status",{})));
