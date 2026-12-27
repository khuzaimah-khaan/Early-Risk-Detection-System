import {useEffect,useState} from 'react';
import {AlertTriangle,ArrowDownToLine,CheckCircle2,FileText,Sparkles,Upload} from 'lucide-react';
import {api} from './api';
import type {Assessment,DocumentRecord,ImportPreview,Indicator,MetricsData,Report,RiskFinding} from './types';

export const severityClass=(level?:string)=>`severity ${(level||'Unknown').toLowerCase().replace(' ','-')}`;
const today=()=>{const d=new Date();return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,10)};
const label=(name:string)=>name.replace(/_/g,' ');

export function SourceBadge({source}:{source?:string}){
 return source?<span className={`sourcebadge ${source.split('-')[0].toLowerCase()}`}>{source}</span>:null;
}

function Notes({title,items}:{title:string;items?:string[]}){
 if(!items?.length)return null;
 return <details className="notes"><summary>{title} ({items.length})</summary><ul className="bulletlist">{items.map((x,i)=><li key={i}>{x}</li>)}</ul></details>;
}

/* ---------------------------------------------------------------- documents */
export function DocumentList({docs,onChange}:{docs:DocumentRecord[];onChange:()=>void}){
 const [open,setOpen]=useState<string>(''),[items,setItems]=useState<Indicator[]>([]),[busy,setBusy]=useState(''),[error,setError]=useState('');
 async function show(id:string){setError('');if(open===id){setOpen('');return}try{setItems((await api.indicators(id)).indicators);setOpen(id)}catch(e:any){setError(e.message)}}
 async function analyse(id:string){setBusy(id);setError('');try{setItems((await api.extract(id)).indicators);setOpen(id)}catch(e:any){setError(e.message)}finally{setBusy('');onChange()}}
 async function remove(d:DocumentRecord){if(!window.confirm(`Delete ${d.file_name}? Earlier assessments keep their copy of the evidence.`))return;setError('');try{await api.deleteDocument(d.id);onChange()}catch(e:any){setError(e.message)}}
 const size=(d:DocumentRecord)=>d.pages?`${d.pages} page(s)`:d.sheets?`${d.sheets} sheet(s)`:'DOCX';
 const extraction=(d:DocumentRecord)=>d.extraction_status==='COMPLETED'?`${d.indicators_validated} validated, ${d.indicators_rejected} rejected statement(s)`:d.extraction_status==='FAILED'?`Analysis failed: ${d.extraction_error}`:'Not analysed yet';
 return <>{error&&<div className="warnnote"><AlertTriangle/>{error}</div>}<div className="projectlist">{docs.map(d=><div key={d.id}>
  <div className="projectrow"><div className="projecticon"><FileText/></div>
   <div className="grow"><b>{d.file_name}</b><small>{d.category||'Unclassified'} · {size(d)} · {d.status==='PARSED'?extraction(d):d.error}</small></div>
   <span className="tag">{d.status==='PARSED'?'Text read':d.status==='NO_TEXT'?'No text':d.status}</span>
   <div className="rowactions">{d.status==='PARSED'&&<button className="btn small" disabled={busy===d.id} onClick={()=>analyse(d.id)}>{busy===d.id?'Analysing…':'Analyse'}</button>}
    {d.extraction_status==='COMPLETED'&&<button className="btn small" onClick={()=>show(d.id)}>{open===d.id?'Hide':'Statements'}</button>}
    <button className="btn small" onClick={()=>remove(d)}>Delete</button></div></div>
  {open===d.id&&<div className="evidence-list indicators">{items.length?items.map(i=><div className="evidence" key={i.indicator_id}>
   <div className="evidencehead"><b>{label(i.type)} · {i.assertion}</b><span>{i.source_location||'location not verified'}</span></div>
   <blockquote>{i.evidence_excerpt}</blockquote>
   <small className={i.evidence_status==='VALIDATED'?'ok':'bad'}>{i.evidence_status==='VALIDATED'?'Excerpt found in the document':`Rejected: ${i.rejection_reason}`}{i.value!=null?` · value ${i.value}`:''}</small>
  </div>):<p className="muted">No risk-relevant statements were found.</p>}</div>}
 </div>)}</div></>;
}

/* ---------------------------------------------------------------- metrics */
export function MetricsPanel({projectId,reload}:{projectId:string;reload:number}){
 const [data,setData]=useState<MetricsData|null>(null);
 const [values,setValues]=useState<Record<string,string>>({});
 const [error,setError]=useState('');
 const [message,setMessage]=useState('');
 const [busy,setBusy]=useState(false);

 const [file,setFile]=useState<File|null>(null);
 const [asOf,setAsOf]=useState(today());
 const [order,setOrder]=useState('dmy');
 const [preview,setPreview]=useState<ImportPreview|null>(null);
 const [mapping,setMapping]=useState<Record<string,string>>({});

 // Jira integration states
 const [jiraUrl,setJiraUrl]=useState('');
 const [jiraResult,setJiraResult]=useState<any>(null);

 useEffect(()=>{
  api.metrics(projectId).then(setData).catch(e=>setError(e.message));
 },[projectId,reload]);

 const run=async(job:()=>Promise<void>)=>{
  setBusy(true);
  setError('');
  setMessage('');
  try{
   await job();
  }catch(e:any){
   setError(e.message);
  }finally{
   setBusy(false);
  }
 };

 // Save manual metrics
 const save=(e:React.FormEvent)=>{
  e.preventDefault();
  run(async()=>{
   const payload:Record<string,number>={};
   Object.entries(values).forEach(([k,v])=>{
    if(v.trim()!=='')payload[k]=Number(v);
   });
   await api.saveMetrics(projectId,payload);
   setValues({});
   setData(await api.metrics(projectId));
   setMessage('Metrics saved.');
  });
 };

 // CSV / Excel preview
 const check=(map?:Record<string,string>)=>file&&run(async()=>{
  const p=await api.previewImport(projectId,file,asOf,order,map);
  setPreview(p);
  setMapping(p.mapping);
 });

 // CSV / Excel confirm import
 const commit=()=>file&&run(async()=>{
  await api.commitImport(projectId,file,asOf,order,mapping);
  setPreview(null);
  setFile(null);
  setData(await api.metrics(projectId));
  setMessage('Imported.');
 });

 const changeMapping=(field:string,column:string)=>{
  const next={...mapping,[field]:column};
  setMapping(next);
  check(next);
 };

 // Jira connection and import
 const connectJira=()=>run(async()=>{
  const result=await api.jiraImport(projectId,jiraUrl.trim());

  setJiraResult(result);

  // Load the saved Jira metrics from backend
  setData(await api.metrics(projectId));

  setMessage('Jira metrics imported successfully.');
 });

 // Delete saved snapshot
 const remove=(id:string)=>run(async()=>{
  setData(await api.deleteSnapshot(projectId,id));
 });

 const current=Object.entries(data?.metrics||{});

 return <section className="panel">

  <div className="panelhead">
   <div>
    <h2>Project metrics</h2>
    <p>Import project data or enter figures. Leave unknown values blank: blank is not zero.</p>
   </div>
  </div>

  {error&&<div className="warnnote"><AlertTriangle/>{error}</div>}
  {message&&<span className="successnote"><CheckCircle2/> {message}</span>}

  {/* JIRA INTEGRATION */}
  <h3 className="subhead">Connect Jira Project</h3>

  <p className="muted">
   Enter your Jira project or issue URL to import project metrics directly.
  </p>

  <div className="formgrid">
   <label className="widefield">
    Jira Project URL
    <input
     type="url"
     value={jiraUrl}
     onChange={e=>setJiraUrl(e.target.value)}
     placeholder="https://yourcompany.atlassian.net/browse/PROJECT-123"
    />
   </label>
  </div>

  <div className="formfoot">
   <button
    type="button"
    className="btn primary"
    disabled={!jiraUrl.trim()||busy}
    onClick={connectJira}
   >
    {busy?'Connecting...':'Connect Jira & Import Metrics'}
   </button>
  </div>

  {jiraResult&&
   <div className="preview">
    <h3>Jira Import Result</h3>

    <p className="successnote">
     <CheckCircle2/> Jira data imported successfully.
    </p>

    <div className="detailgrid">
     <div>
      <small>Jira Project Key</small>
      <b>{jiraResult.jira_project_key||'—'}</b>
     </div>

     <div>
      <small>Records Read</small>
      <b>{jiraResult.records_read??'—'}</b>
     </div>

     <div>
      <small>Records Imported</small>
      <b>{jiraResult.records_used??'—'}</b>
     </div>

     <div>
      <small>Snapshot ID</small>
      <b>{jiraResult.snapshot_id??'—'}</b>
     </div>
    </div>

    <Notes title="Jira Import Warnings" items={jiraResult.warnings}/>
   </div>
  }

  {/* EXISTING FILE IMPORT */}
  <h3 className="subhead">Import CSV, XLSX, JSON or Microsoft Project XML (Jira CSV works)</h3>

  <div className="formgrid">
   <label className="widefield">
    File
    <input
     key={preview?'p':'n'+current.length}
     type="file"
     accept=".csv,.xlsx,.json,.xml"
     onChange={e=>{
      setFile(e.target.files?.[0]||null);
      setPreview(null);
     }}
    />
   </label>

   <label>
    Status date (decides what is overdue)
    <input
     type="date"
     value={asOf}
     onChange={e=>{
      setAsOf(e.target.value);
      setPreview(null);
     }}
    />
   </label>

   <label>
    Date order for 01/02/2026
    <select
     value={order}
     onChange={e=>{
      setOrder(e.target.value);
      setPreview(null);
     }}
    >
     <option value="dmy">Day / month</option>
     <option value="mdy">Month / day</option>
    </select>
   </label>
  </div>

  <div className="formfoot">
   <button
    type="button"
    className="btn"
    disabled={!file||busy}
    onClick={()=>check()}
   >
    <Upload/> Preview import
   </button>
  </div>

  {preview&&<div className="preview">
   <p>
    <b>{preview.format}</b> · {preview.records_read} row(s) read,
    {' '}{preview.records_used} used,
    {' '}{preview.duplicates} duplicate(s),
    {' '}{preview.error_count} problem(s).
    Nothing is saved until you confirm.
   </p>

   <details className="notes">
    <summary>Column mapping</summary>
    <div className="formgrid">
     {preview.fields.map(f=><label key={f}>
      {label(f)}
      <select
       value={mapping[f]||''}
       onChange={e=>changeMapping(f,e.target.value)}
      >
       <option value="">(not in file)</option>
       {preview.columns.map(c=><option key={c}>{c}</option>)}
      </select>
     </label>)}
    </div>
   </details>

   <div className="tablewrap">
    <table>
     <thead><tr><th>METRIC</th><th>VALUE</th></tr></thead>
     <tbody>
      {Object.entries(preview.metrics).map(([k,v])=><tr key={k}>
       <td>{label(k)}</td>
       <td><b>{v}</b></td>
      </tr>)}
     </tbody>
    </table>
   </div>

   <Notes title="Not available from this file" items={preview.unavailable.map(u=>`${label(u.metric)}: ${u.reason}`)}/>
   <Notes title="Warnings" items={preview.warnings}/>
   <Notes title="Row problems" items={preview.errors.map(e=>`Row ${e.row}: ${e.message}`)}/>

   <div className="formfoot">
    <button
     type="button"
     className="btn primary"
     disabled={busy}
     onClick={commit}
    >
     Confirm import
    </button>
   </div>
  </div>}

  {/* CURRENT METRICS */}
  <h3 className="subhead">Current values used by the next assessment</h3>

  {current.length?
   <div className="tablewrap">
    <table>
     <thead>
      <tr>
       <th>METRIC</th>
       <th>VALUE</th>
       <th>SOURCE</th>
       <th>AS OF</th>
      </tr>
     </thead>
     <tbody>
      {current.map(([k,m])=><tr key={k}>
       <td>{m.label}</td>
       <td><b>{m.value}</b></td>
       <td>{m.source}</td>
       <td>{m.measured_at?.slice(0,10)}</td>
      </tr>)}
     </tbody>
    </table>
   </div>
   :<p className="muted">No metrics yet.</p>
  }

  {/* MANUAL METRICS */}
  <details className="notes">
   <summary>Enter metrics by hand</summary>

   <form onSubmit={save}>
    <div className="formgrid">
     {data?.fields.map(f=><label key={f.name}>
      {f.label}
      <input
       type="number"
       min="0"
       step={f.kind==='count'?'1':'any'}
       max={f.kind==='percent'?100:undefined}
       value={values[f.name]||''}
       placeholder={f.value!=null?`current: ${f.value}`:'unknown'}
       onChange={e=>setValues({...values,[f.name]:e.target.value})}
      />
     </label>)}
    </div>

    <div className="formfoot">
     <button
      className="btn primary"
      disabled={busy||!Object.values(values).some(v=>v.trim())}
     >
      Save metrics
     </button>
    </div>
   </form>
  </details>

  {/* SAVED SNAPSHOTS */}
  {!!data?.snapshots.length&&
   <details className="notes">
    <summary>Saved snapshots ({data.snapshots.length})</summary>

    {data.snapshots.map(s=><div className="projectrow" key={s.id}>
     <div className="grow">
      <b>{s.source_name}</b>
      <small>
       {s.source_type} · {s.measured_at?.slice(0,10)} · {Object.keys(s.values).length} metric(s)
      </small>
     </div>
     <button className="btn small" onClick={()=>remove(s.id)}>Remove</button>
    </div>)}
   </details>
  }

 </section>;
}

/* ---------------------------------------------------------------- assessment */
export const isRunning=(a?:Assessment|null)=>a?.status==='PENDING'||a?.status==='PROCESSING';

export function AssessmentNotes({assessment:a}:{assessment:Assessment}){
 const h=a.historical_comparison;
 return <>
  {isRunning(a)&&<div className="notice">The assessment is running. This page refreshes by itself.</div>}
  {a.status==='FAILED'&&<div className="warnnote"><AlertTriangle/>{a.error}</div>}
  {a.summary&&a.status!=='FAILED'&&<p>{a.summary}</p>}
  {a.bands_approved===false&&<p className="muted smallnote">Scoring bands are provisional project policy and have not been approved yet.</p>}
  <Notes title="What was not analysed" items={a.processing_notes}/>
  <Notes title="Data gaps" items={a.data_gaps}/>
  <Notes title="Statements excluded from scoring" items={a.excluded_indicators?.map(x=>`${x.type||x.indicator_id||'statement'}: ${x.reason||'excluded'}`)}/>
  <Notes title="Limitations" items={a.limitations}/>
  {h?<details className="notes"><summary>Similar records in the historical dataset (descriptive only)</summary><p className="muted">{h.notice}</p><p>Compared on: {h.compared_features.join(', ')}</p><ul className="bulletlist">{h.neighbours.map(n=><li key={n.project_id}>Record {n.project_id}: {Math.round(n.similarity*100)}% similar</li>)}</ul></details>:a.historical_comparison_note&&<p className="muted smallnote">{a.historical_comparison_note}</p>}
  {a.versions&&<p className="muted smallnote">Engine {a.versions.engine} · knowledge base {a.versions.knowledge_base} · scoring {a.versions.scoring_rules} · operational rules {a.versions.operational_rules}{a.versions.model?` · model ${a.versions.model}`:''}</p>}
 </>;
}

/* ---------------------------------------------------------------- risk detail */
export function RiskBody({risk,onSaved,onError}:{risk:RiskFinding;onSaved:(r:RiskFinding)=>void;onError:(m:string)=>void}){
 const [note,setNote]=useState(''),[likelihood,setLikelihood]=useState(''),[impact,setImpact]=useState(''),[saving,setSaving]=useState(false);
 async function review(status:string){
  if(!!likelihood!==!!impact){onError('Choose both likelihood and impact, or neither.');return}
  setSaving(true);onError('');
  try{onSaved(await api.review(risk.id,status,note,likelihood?Number(likelihood):undefined,impact?Number(impact):undefined));setNote('');setLikelihood('');setImpact('')}catch(e:any){onError(e.message)}finally{setSaving(false)}
 }
 const unverified=risk.sei_mapping_status!=='verified';
 return <>
 <div className="twocol"><section className="panel"><div className="panelhead"><div><h2>Classification</h2><p><SourceBadge source={risk.source_label}/></p></div></div>
   <div className="detailgrid"><div><small>Risk category</small><b>{risk.category||'Not supplied'}</b></div><div><small>SEI class</small><b>{risk.sei_class||'No mapping'}</b></div><div><small>SEI element</small><b>{risk.sei_element||'—'}</b></div><div><small>SEI attribute</small><b>{risk.sei_attribute||'—'}</b></div></div>
   {unverified&&<div className="warnnote"><AlertTriangle/>SEI mapping not verified. {risk.sei_mapping_note}</div>}
   <h3 className="subhead">Why it matched</h3><ul className="bulletlist">{risk.matched_factors?.map(f=><li key={f.factor_id}>{f.label} <span className="muted">({f.condition})</span></li>)}</ul>
   {!!risk.metrics_used?.length&&<><h3 className="subhead">Metrics used</h3><ul className="bulletlist">{risk.metrics_used.map(m=><li key={m.name}>{m.label}: <b>{m.value}</b> <span className="muted">({m.source})</span></li>)}</ul></>}
  </section>
  <section className="panel"><div className="panelhead"><div><h2>Score</h2><p>Likelihood × impact, from the rule engine or a reviewer</p></div></div>
   <div className="measuregrid"><div><small>Likelihood</small><strong>{risk.likelihood??'—'}<em>/ 5</em></strong></div><div><small>Impact</small><strong>{risk.impact??'—'}<em>/ 5</em></strong></div><div><small>Risk score</small><strong>{risk.score??'—'}</strong></div><div><small>Extraction confidence</small><strong>{risk.confidence!=null?`${Math.round(risk.confidence*100)}%`:'—'}</strong></div></div>
   <div className="severityline"><span className={severityClass(risk.level)}>{risk.level||'Not assessed'}</span><span className="muted">Review: {risk.status}{risk.level_status==='provisional'?' · provisional bands':''}</span></div>
   <p className="muted">{risk.rationale}</p>
   <p className="muted smallnote">Extraction confidence is how sure the model was about reading a statement. It is not the probability that the risk happens.</p>
   <Notes title="Why a reviewer is needed" items={risk.review_reasons}/><Notes title="Notes" items={risk.corroboration_notes}/>
   {!!risk.potential_consequences?.length&&<><h3 className="subhead">Potential consequences</h3><ul className="bulletlist">{risk.potential_consequences.map(x=><li key={x}>{x}</li>)}</ul></>}
  </section></div>
 <section className="panel"><div className="panelhead"><div><h2>Evidence and provenance</h2><p>Open the original source to check the context</p></div></div><div className="evidence-list">{risk.evidence?.map(e=><div className="evidence" key={e.id}>
   <div className="evidencehead"><b>{e.source_type==='metric'?'Project metrics':e.document_name}</b><span>{e.source_type==='metric'?e.document_name:e.source_location||e.section}</span></div>
   <blockquote>{e.excerpt}</blockquote><small>{e.source_type==='metric'?`Calculation: ${e.calculation}`:`${e.evidence_status==='VALIDATED'?'Excerpt found in the document':e.evidence_status} · statement is ${e.assertion}${e.confidence!=null?` · extraction confidence ${Math.round(e.confidence*100)}%`:''}`}</small></div>)}</div></section>
 <section className="panel"><div className="panelhead"><div><h2>Mitigation</h2><p>Only actions recorded in the knowledge base are shown</p></div></div>{risk.recommendations?.length?<MitigationList items={risk.recommendations}/>:<div className="warnnote"><AlertTriangle/>No reviewed mitigation exists for this risk yet. A reviewer needs to add one to the knowledge base.</div>}</section>
 <section className="panel"><div className="panelhead"><div><h2>Human review</h2><p>Every decision is kept in the history</p></div></div>
  <div className="formgrid"><label>Likelihood (optional, 1–5)<select value={likelihood} onChange={e=>setLikelihood(e.target.value)}><option value="">Keep current</option>{[1,2,3,4,5].map(n=><option key={n}>{n}</option>)}</select></label><label>Impact (optional, 1–5)<select value={impact} onChange={e=>setImpact(e.target.value)}><option value="">Keep current</option>{[1,2,3,4,5].map(n=><option key={n}>{n}</option>)}</select></label>
  <label className="widefield">Reviewer note<textarea rows={3} maxLength={4000} value={note} onChange={e=>setNote(e.target.value)} placeholder="Explain the decision or what information is missing…"/></label></div>
  <div className="reviewactions"><button disabled={saving} className="btn" onClick={()=>review('More information requested')}>Request information</button><button disabled={saving} className="btn danger" onClick={()=>review('Rejected')}>Reject finding</button><button disabled={saving} className="btn primary" onClick={()=>review('Confirmed')}>Confirm risk</button></div>
  {!!risk.review_history?.length&&<><h3 className="subhead">History</h3><ul className="bulletlist">{risk.review_history.map(h=><li key={h.id}>{new Date(h.timestamp).toLocaleString()}: <b>{label(h.new_status.toLowerCase())}</b>{h.new_scores?` · score ${h.previous_scores?.score??'none'} → ${h.new_scores.score}`:''}{h.note?` — ${h.note}`:''}</li>)}</ul></>}
 </section></>;
}

export function MitigationList({items}:{items:NonNullable<RiskFinding['recommendations']>}){
 return <div className="evidence-list">{items.map(r=><div className="evidence" key={r.id}><div className="evidencehead"><b>{r.title}</b><span>{r.id}</span></div><p>{r.description}</p><small>{r.why_recommended} Monitor: {r.monitoring_metric||'not stated'}. Source: {r.sources?.map(s=>s.title).join('; ')||'not stated'}</small></div>)}</div>;
}

/* ---------------------------------------------------------------- report */
export function ReportView({report:r}:{report:Report}){
 const download=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=`risk-report-${r.project.id}-${r.assessment.id}.json`;a.click();URL.revokeObjectURL(url)};
 const counts=(o:Record<string,number>)=>Object.entries(o).map(([k,v])=>`${v} ${k}`).join(', ')||'none';
 return <div className="report">
  <div className="actionsrow noprint"><button className="btn" onClick={()=>window.print()}><Sparkles/> Print or save as PDF</button><button className="btn" onClick={download}><ArrowDownToLine/> Download JSON</button></div>
  <h2>{r.project.name}: risk assessment report</h2>
  <p className="muted">Assessment {r.assessment.id} · {r.assessment.status} · generated {new Date(r.generated_at).toLocaleString()}</p>
  <p><b>Methodology:</b> {r.project.methodology||'not stated'} · <b>Phase:</b> {r.project.phase||'not stated'}</p>
  <p><b>Severity:</b> {counts(r.by_level)} · <b>Review:</b> {counts(r.by_review_status)}</p>
  <p className="notice">{r.disclaimer}</p>
  <div className="tablewrap"><table><thead><tr><th>RISK</th><th>SOURCE</th><th>L</th><th>I</th><th>SCORE</th><th>LEVEL</th><th>REVIEW</th></tr></thead><tbody>{r.assessment.findings?.map(f=><tr key={f.id}><td>{f.title}</td><td>{f.source_label}</td><td>{f.likelihood??'—'}</td><td>{f.impact??'—'}</td><td>{f.score??'—'}</td><td>{f.level}</td><td>{f.status}</td></tr>)}</tbody></table></div>
  {r.assessment.findings?.map(f=><section key={f.id} className="reportrisk"><h3>{f.title}</h3><p>{f.rationale}</p>
   <p className="muted">SEI: {f.sei_path||'no mapping'}{f.sei_mapping_status!=='verified'?' (not verified)':''}</p>
   <ul className="bulletlist">{f.evidence?.map(e=><li key={e.id}>{e.source_type==='metric'?'Metrics':`${e.document_name}, ${e.source_location||e.section}`}: “{e.excerpt}”</li>)}</ul>
   <p><b>Mitigation:</b> {f.recommendations?.length?f.recommendations.map(x=>x.description).join(' '):'none reviewed yet'}</p>
   {!!f.review_history?.length&&<p className="muted">Decisions: {f.review_history.map(h=>`${label(h.new_status.toLowerCase())}${h.note?` (${h.note})`:''}`).join(' → ')}</p>}
  </section>)}
  <AssessmentNotes assessment={r.assessment}/>
 </div>;
}