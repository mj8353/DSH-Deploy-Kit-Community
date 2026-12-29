export function events(model){
  const item={id:'msg_lab',type:'message',role:'assistant',status:'completed',content:[{type:'output_text',text:'KIT_OK',annotations:[]}]}
  const response={id:'resp_'+crypto.randomUUID(),object:'response',created_at:Math.floor(Date.now()/1000),status:'completed',
    model,output:[item],usage:{input_tokens:12,output_tokens:2,total_tokens:14,input_tokens_details:{cached_tokens:4},output_tokens_details:{reasoning_tokens:0}}}
  return [
    {type:'response.created',response:{...response,status:'in_progress',output:[]}},
    {type:'response.output_item.added',output_index:0,item:{...item,content:[],status:'in_progress'}},
    {type:'response.content_part.added',output_index:0,content_index:0,item_id:item.id,part:{...item.content[0],text:''}},
    {type:'response.output_text.delta',output_index:0,content_index:0,item_id:item.id,delta:'KIT_OK'},
    {type:'response.output_item.done',output_index:0,item},
    {type:'response.completed',response}
  ].map((e,sequence_number)=>'event: '+e.type+'\ndata: '+JSON.stringify({...e,sequence_number})+'\n\n').join('')
}
