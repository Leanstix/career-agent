export const dynamic = 'force-dynamic';
type Job = {id:string;title:string;company:string;source:string;match:null|{score:number;status:string;reasons:string[]}};
type Draft = {id:string;status:string;snapshot:{job_title:string;company:string}};
type Provider = {name:string;discovery_enabled:boolean;submission_enabled:boolean;reason:string};
async function api<T>(path:string):Promise<T> {
  const base=process.env.CAREER_AGENT_API_URL||'http://127.0.0.1:8000';
  const res=await fetch(`${base}${path}`,{headers:{Authorization:`Bearer ${process.env.CAREER_AGENT_TOKEN||''}`},cache:'no-store'});
  if(!res.ok) throw new Error(`API status ${res.status}`);
  return res.json();
}
export default async function Home(){
  if ((process.env.CAREER_AUTH_MODE || 'local') !== 'local') return <main><h1>Career Agent</h1><p>Browser sign-in is not available yet. Use the authorised MCP interface.</p></main>;
  let jobs:Job[]=[], drafts:Draft[]=[], providers:Provider[]=[], error=false;
  try {[jobs,drafts,providers]=await Promise.all([api<Job[]>('/v1/jobs'),api<Draft[]>('/v1/applications'),api<Provider[]>('/v1/providers')]);}catch{error=true;}
  return <main><header><div className="eyebrow">CAREER AGENT / DEVELOPMENT</div><h1>Application workspace</h1><p>Review your imported opportunities and application drafts.</p></header>
  {error&&<p className="notice">API unavailable. Check local configuration and startup.</p>}
  <section className="metrics"><article><small>Imported jobs</small><strong>{jobs.length}</strong></article><article><small>Eligible matches</small><strong>{jobs.filter(j=>j.match?.status==='eligible').length}</strong></article><article><small>Draft applications</small><strong>{drafts.length}</strong></article></section>
  <section><h2>Ranked opportunities</h2>{jobs.length===0?<p className="empty">No imported jobs. Use the API or local MCP tools to add a vacancy.</p>:jobs.map(j=><article className="item" key={j.id}><div><b>{j.title}</b><p>{j.company} · {j.source}</p>{j.match?.reasons.length?<small>{j.match.reasons.join(' · ')}</small>:null}</div><span>{j.match?`${j.match.score}% · ${j.match.status}`:'Profile required'}</span></article>)}</section>
  <section><h2>Applications</h2>{drafts.length===0?<p className="empty">No drafts yet.</p>:drafts.map(d=><article className="item" key={d.id}><div><b>{d.snapshot.job_title}</b><p>{d.snapshot.company}</p></div><span>{d.status}</span></article>)}</section>
  <section><h2>Provider status</h2>{providers.map(p=><article className="item" key={p.name}><div><b>{p.name}</b><p>{p.reason}</p></div><span>{p.submission_enabled?'Enabled':'Disabled'}</span></article>)}</section>
  <footer>Single-user local preview. Do not expose publicly.</footer></main>;
}
