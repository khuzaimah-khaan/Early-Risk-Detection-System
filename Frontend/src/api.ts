import type {Assessment,DocumentRecord,Project,RiskFinding} from './types';
const BASE=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000/api/v1').replace(/\/$/,'');
async function request<T>(path:string,init:RequestInit={}):Promise<T>{
 const headers=new Headers(init.headers); if(!(init.body instanceof FormData)) headers.set('Content-Type','application/json');
 const response=await fetch(`${BASE}${path}`,{...init,headers});
 if(!response.ok){let detail='';try{const body=await response.json();detail=body.detail||body.message||JSON.stringify(body)}catch{detail=await response.text()}throw new Error(`${response.status} ${response.statusText}${detail?`: ${detail}`:''}`)}
 if(response.status===204)return undefined as T; return response.json();
}
const unwrap=<T,>(x:any):T=>(Array.isArray(x)?x:(x?.items??x?.results??x?.data??x)) as T;
export const api={base:BASE,
 projects:async()=>unwrap<Project[]>(await request<any>('/projects')),
 createProject:(data:Partial<Project>)=>request<Project>('/projects',{method:'POST',body:JSON.stringify(data)}),
 documents:async(projectId:string)=>unwrap<DocumentRecord[]>(await request<any>(`/projects/${encodeURIComponent(projectId)}/documents`)),
 saveMetrics:(projectId:string,payload:Record<string,unknown>)=>request<any>(`/projects/${encodeURIComponent(projectId)}/metrics`,{method:'POST',body:JSON.stringify(payload)}),
 upload:async(projectId:string,files:File[],category:string)=>{const form=new FormData();files.forEach(f=>form.append('files',f));form.append('category',category);return request<any>(`/projects/${encodeURIComponent(projectId)}/documents`,{method:'POST',body:form})},
 latestAssessment:(projectId:string)=>request<Assessment>(`/projects/${encodeURIComponent(projectId)}/assessments/latest`),
 runAssessment:(projectId:string)=>request<any>(`/projects/${encodeURIComponent(projectId)}/assessments`,{method:'POST',body:JSON.stringify({})}),
 risks:async(assessmentId:string)=>unwrap<RiskFinding[]>(await request<any>(`/assessments/${encodeURIComponent(assessmentId)}/risks`)),
 review:(riskId:string,status:string,note:string)=>request<any>(`/risks/${encodeURIComponent(riskId)}/review`,{method:'POST',body:JSON.stringify({review_status:status,reviewer_note:note})}),
 report:(projectId:string)=>request<any>(`/projects/${encodeURIComponent(projectId)}/report`),
};
