import {load as parseYaml} from '/opt/dsh/node_modules/js-yaml/index.js'
import fs from 'node:fs'
const ids=JSON.parse(process.argv[2])
const lab=process.argv[3]==='lab'
const {refs}=parseYaml(fs.readFileSync('/state/dsh/.credentials.yaml'))
const patch=parseYaml(fs.readFileSync('/state/dsh/profiles/web/cordis.patch.yml'))
const providers=Object.values(patch.find(p=>p.id==='llm-pi-ai').config.providers)
const key=refs.LITELLM_OPENAI_API_KEY
const same=a=>JSON.stringify([...a].sort())===JSON.stringify([...ids].sort())
function check(ok,msg){if(!ok)throw Error(msg)}
async function call(path,body,token=key){
  return fetch('http://litellm:4000'+path,{method:body?'POST':'GET',signal:AbortSignal.timeout(20000),
    headers:{authorization:'Bearer '+token,'content-type':'application/json','x-litellm-session-id':'lab-verification'},
    body:body?JSON.stringify(body):undefined})
}
try {
  check(Object.keys(refs).length===1 && key,'Cell 凭据异常')
  check(providers.every(p=>p.baseURL==='http://litellm:4000/v1'&&p.apiKeyEnv==='LITELLM_OPENAI_API_KEY'),'入口不符')
  check(same(providers.flatMap(p=>p.models.map(m=>m.id))),'模型配置不符')
  const admin=await call('/key/list')
  check(admin.status===403,'管理接口权限异常 '+admin.status)
  const bad=await call('/v1/models',null,'sk-invalid')
  check([401,403].includes(bad.status),'错误凭据未被拒绝')
  const anonymous=await fetch('http://litellm:4000/v1/models',{signal:AbortSignal.timeout(10000)})
  check([401,403].includes(anonymous.status),'匿名请求未被拒绝')
  const r=await call('/v1/models')
  check(r.ok && same((await r.json()).data.map(d=>d.id)),'网关模型不符 '+r.status)
  console.log('通过 · 模型目录',ids.length,'管理请求 403，错误凭据被拒绝')
  if(lab){
    for(const p of providers) for(const {id:model} of p.models){
      const responses=p.api==='openai-responses'
      const messages=[{role:'user',content:'ping'}]
      const res=await call(responses?'/v1/responses':'/v1/chat/completions',responses?
          {model,input:messages,stream:true,store:false}:{model,messages,stream:false})
      check(res.ok && (await res.text()).includes('KIT_OK'),model+' 返回异常 '+res.status)
    }
    console.log('通过 · '+ids.length+' 条本地模拟推理路由')
  }
  console.log('OK')
} catch(err){ console.log(err.message.slice(0,100)) }
