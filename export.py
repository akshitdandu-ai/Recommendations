"""Writes the hosted copy of the page: site/index.html and site/data.json."""
import datetime as dt, json, os, sys

import mf
from collect import IST
from store import open_db


def data(db):
    links = {}
    for l in db.execute("SELECT * FROM links ORDER BY date"):
        if l["link"].startswith("https://"):
            links.setdefault(l["call_id"], []).append([l["site"], l["headline"], l["link"]])
    calls = [[c["stock"], c["broker"], c["rating"], c["word"], c["target"], c["date"], links.get(c["id"], [])]
             for c in db.execute("SELECT * FROM calls ORDER BY date, id")]
    funds, note, held = {}, "No mutual fund files loaded.", mf.holdings(db)
    if held:
        note = (f"Mutual fund data: {held['month']} compared with {held['before']}; "
                f"{len(held['now'])} of {len(mf.HOUSES)} fund houses loaded"
                f" (not included: {', '.join(h for h in mf.HOUSES if h not in held['now'])}). Does not affect ranking.")
        for stock in {c[0] for c in calls}:
            f = mf.for_stock(held, stock)
            schemes = []
            for (house, scheme), s in sorted(f["schemes"].items(), key=lambda x: -x[1]["new_pct"]):
                moved = (s["new"] - s["old"]) / s["old"] * 100 if s["old"] and s["new"] else None
                change = ("new holding" if not s["old"] else "sold all" if not s["new"] else
                          "no change" if abs(moved) < 0.05 else
                          f"{'added' if moved > 0 else 'cut'} {abs(moved):.1f}%")
                schemes.append([house, scheme, round(s["new_pct"], 2), change])
            funds[stock] = [f["held"], f["added"], f["cut"], schemes]
    worked = db.execute("SELECT max(finished) FROM runs WHERE headlines>0").fetchone()[0]
    last = db.execute("SELECT error FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    return {"made": worked or "", "error": (last["error"] if last else "") or "", "calls": calls,
            "funds": funds, "fundNote": note}


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Most-recommended Indian stocks</title><meta name="robots" content="noindex">
<meta name="claude:search" content="A table of Indian stocks ranked by how many brokers have a published Buy call. Filter by period, search by name and open a stock to see each call with its article link.">
<style>
:root{--bg:#fff;--fg:#1d2126;--line:#dde1e6;--head:#f3f5f7;--link:#0b57d0;--warn:#fff6dc}
@media(prefers-color-scheme:dark){:root{--bg:#16181b;--fg:#e8eaed;--line:#34383e;--head:#22252a;--link:#8ab4f8;--warn:#3a321a}}
body{background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif;max-width:1150px;margin:20px auto;padding:0 14px}
a{color:var(--link)} table{border-collapse:collapse;width:100%} th,td{border-bottom:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
th{background:var(--head);font-size:13px} .wide{overflow-x:auto} .warn{background:var(--warn);padding:8px 12px;border-radius:6px}
select,input,button{font:inherit;padding:5px 8px} .note{opacity:.7;font-size:13px}
</style></head><body>
<p class="warn"><strong>Counts of published broker calls, not investment advice.</strong></p>
<h1>Most-recommended Indian stocks</h1>
<p><select id="days"><option value="7">Last 7 days</option><option value="30">Last 30 days</option>
<option value="90" selected>Last 90 days</option><option value="180">Last 180 days</option></select>
<input id="q" placeholder="Search stock name"> <button id="refresh">Refresh now</button></p>
<p id="status" role="status"></p>
<p class="note" id="made">Loading…</p><div id="out"></div>
<script>
const $=id=>document.getElementById(id);
const el=(tag,kids=[],props={})=>{const e=Object.assign(document.createElement(tag),props);e.append(...[].concat(kids));return e};
const table=(heads,rows)=>el('div',el('table',[el('tr',heads.map(h=>el('th',h))),...rows.map(r=>el('tr',r.map(c=>el('td',c))))]),{className:'wide'});
const link=(text,url)=>el('a',text,{href:url,target:'_blank',rel:'noopener noreferrer'});
const today=new Date(Date.now()+5.5*3600e3).toISOString().slice(0,10);
const age=d=>Math.round((Date.parse(today)-Date.parse(d))/864e5);
const ago=d=>{const n=age(d);return n<=0?'today':n===1?'1 day ago':n+' days ago'};
const rupees=v=>v?'₹'+v.toLocaleString('en-IN',{maximumFractionDigits:2}):'–';
let D,open=null;
function view(){
  const days=+$('days').value, q=$('q').value.trim().toLowerCase(), out=$('out');
  const inside=D.calls.filter(c=>age(c[5])<=days);
  const latest=new Map(inside.map(c=>[c[0]+'|'+c[1],c]));   // calls are oldest first
  if(open){
    const counted=new Set(latest.values()), f=D.funds[open];
    out.replaceChildren(el('p',el('button','← Back to ranking',{onclick:()=>{open=null;view()}})),el('h2',open),
      table(['Broker','Rating','Target','Article date','Age','Counted','Articles'],
        inside.filter(c=>c[0]===open).reverse().map(c=>[c[1],c[2]+' “'+c[3]+'”',rupees(c[4]),c[5],ago(c[5]),
          counted.has(c)?'yes':'no, newer call',c[6].map(l=>el('div',[link(l[0]||'article',l[2]),': '+l[1]]))])),
      el('h3','Mutual funds'),el('p',D.fundNote,{className:'note'}),
      f&&f[3].length?table(['Fund house','Scheme','% of portfolio','Change in shares'],f[3].map(s=>[s[0],s[1],s[2]+'%',s[3]])):el('p','No loaded equity scheme holds this stock.'));
    return;
  }
  const rows=new Map();
  for(const c of latest.values()){
    const r=rows.get(c[0])||{s:c[0],Buy:0,Hold:0,Sell:0,hi:'',lo:'',t:[]}; rows.set(c[0],r); r[c[2]]++;
    if(c[2]==='Buy'){r.hi=r.hi>c[5]?r.hi:c[5];r.lo=r.lo&&r.lo<c[5]?r.lo:c[5];if(c[4])r.t.push(c[4])}
  }
  let list=[...rows.values()].filter(r=>r.Buy||q).sort((a,b)=>b.Buy-a.Buy||b.hi.localeCompare(a.hi));
  list.forEach((r,i)=>r.rank=r.Buy?i+1:'–');
  if(q)list=list.filter(r=>r.s.toLowerCase().includes(q));
  out.replaceChildren(list.length?table(['Rank','Stock','Brokers saying Buy','Hold / Sell','Latest Buy call','Oldest counted call','Average Buy target','Mutual funds'],
    list.map(r=>{const f=D.funds[r.s];return [''+r.rank,el('a',r.s,{href:'#stock',onclick:e=>{e.preventDefault();open=r.s;view();scrollTo(0,0)}}),''+r.Buy,r.Hold+' / '+r.Sell,
      r.hi?ago(r.hi):'–',r.lo?ago(r.lo):'–',rupees(r.t.length?r.t.reduce((a,b)=>a+b)/r.t.length:0),
      f&&(f[0]||f[2])?`${f[0]} hold it, ${f[1]} added, ${f[2]} cut`:'–']})):el('p','No calls found.'),
    el('p',D.fundNote,{className:'note'}));
}
$('refresh').onclick=async()=>{
  const say=(...x)=>$('status').replaceChildren(...x), button=$('refresh'); button.disabled=true; say('Starting…');
  try{const a=await (await fetch('/api/refresh',{method:'POST'})).json();
    if(a.started){say(a.message+' It takes about 10 to 20 minutes; this page reloads when it is done.');
      const before=D.made, timer=setInterval(async()=>{const d=await (await fetch('data.json?t='+Date.now())).json();
        if(d.made!==before){clearInterval(timer);location.reload()}},60000);return}
    say(a.message||'One-click refresh is not set up yet. ', ...(a.manual?[link('Open GitHub and press "Run workflow"',a.manual)]:[]));
  }catch(e){say('Could not reach the refresh service.')}
  button.disabled=false};
fetch('data.json').then(r=>r.json()).then(d=>{D=d;
  $('made').textContent=`Last successful update: ${d.made?d.made.replace('T',' ').slice(0,16)+' IST':'never'}. Updates each morning.${d.error?' The last update reported: '+d.error+'.':''} Source: headlines found through Google News; ages are from the article date.`;
  $('days').onchange=view;$('q').oninput=()=>{open=null;view()};view()
}).catch(()=>$('made').textContent='Could not load the data.');
</script></body></html>"""


def main(folder):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
        f.write(PAGE)
    with open(os.path.join(folder, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data(open_db()), f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "site")
