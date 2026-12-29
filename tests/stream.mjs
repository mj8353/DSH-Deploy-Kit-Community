// Exercise DSH's installed pi-ai provider and Go extension against the real lab gateway.
import {Context} from '@deepseek-ai/cordis'
import Runtime,{BlockAssembler,createUserMessage} from '@deepseek-ai/dsh-llm'
import * as PiAi from './lib/index.js'
import {load} from '/opt/dsh/node_modules/js-yaml/index.js'
import {readFileSync} from 'node:fs'
import {randomUUID} from 'node:crypto'
const state='/state/dsh/',profile=state+'profiles/web/'
const providers=load(readFileSync(profile+'cordis.patch.yml','utf8')).find(row=>row.id==='llm-pi-ai').config.providers
process.env.LITELLM_OPENAI_API_KEY=load(readFileSync(state+'.credentials.yaml','utf8')).refs.LITELLM_OPENAI_API_KEY
const ctx=new Context()
let count=0,current='init'
try{
  await ctx.plugin(Runtime)
  if(providers['litellm-go']) await ctx.plugin(await import(profile+'go-session.mjs'))
  await ctx.plugin(PiAi,{providers})
  for(const [provider,p] of Object.entries(providers)) for(const {id:model} of p.models){
    current=model
    const ask=createUserMessage({source:{kind:'user'},content:[{type:'text',text:'ping'}]})
    const out=new BlockAssembler()
    for await(const piece of ctx.llm.stream({provider,model,sessionId:randomUUID(),
      messages:[ask],tools:[],signal:AbortSignal.timeout(20000)})) out.push(piece)
    if(out.finish?.kind!=='stop'||!out.message({provider,model}).content.some(b=>b.text==='KIT_OK')) throw Error('bad stream')
    count++
  }
  console.log('DSH pi-ai streams',count,'OK')
}catch(err){console.log('stream failure',current,err.name,String(err.message).slice(0,100))}
finally{await ctx.fiber.dispose()}
