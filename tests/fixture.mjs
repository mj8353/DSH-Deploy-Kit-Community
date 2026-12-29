import http from 'node:http'
import {events} from './responses.mjs'
http.createServer(async(req,res)=>{
  if(req.method!=='POST') return res.writeHead(404).end()
  let data=''
  for await (const chunk of req) data+=chunk
  let body
  try {body=JSON.parse(data)} catch {return res.writeHead(400).end()}
  const {model,stream}=body
  if(req.url==='/v1/responses' && stream) return res.writeHead(200,{'content-type':'text/event-stream'}).end(events(model))
  const obj={model,id:'chatcmpl-'+crypto.randomUUID(),object:'chat.completion',created:Math.floor(Date.now()/1000),
    usage:{prompt_tokens:12,completion_tokens:2,total_tokens:14},choices:[{index:0,finish_reason:'stop',message:{role:'assistant',content:'KIT_OK'}}]}
  if(stream){
    res.writeHead(200,{'content-type':'text/event-stream'})
    for(const [delta,finish_reason] of [[{role:'assistant',content:'KIT_OK'},null],[{},'stop']])
      res.write('data: '+JSON.stringify({...obj,object:'chat.completion.chunk',choices:[{index:0,finish_reason,delta}]})+'\n\n')
    return res.end('data: [DONE]\n\n')
  }
  res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify(obj))
}).listen(8800,'0.0.0.0')
