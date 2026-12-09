import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Gateway,GatewayError} from '../packages/sdk-typescript/dist/index.js';

test('TypeScript client sends authenticated model and completion requests',async()=>{
 const original=globalThis.fetch;
 globalThis.fetch=async(url,options)=>{
  assert.equal(options.headers.Authorization,'Bearer test-secret');
  if(url.endsWith('/models'))return Response.json({object:'list',data:[{id:'provider/model'}]});
  const data=JSON.parse(options.body);assert.equal(data.stream,false);assert.equal(data.model,'provider/model');
  return Response.json({choices:[{message:{role:'assistant',content:'hi'}}]});
 };
 try{const g=new Gateway('https://gateway.example/v1','test-secret');assert.equal((await g.models()).data[0].id,'provider/model');assert.equal((await g.complete('provider/model',[{role:'user',content:'hello'}])).choices[0].message.content,'hi');}finally{globalThis.fetch=original;}
});
test('TypeScript client consumes SSE and raises normalized errors',async()=>{
 const original=globalThis.fetch;
 try{
  const g=new Gateway('https://gateway.example/v1','test-secret');
  globalThis.fetch=async()=>new Response('data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n');
  const chunks=[];for await(const chunk of g.stream('provider/model',[]))chunks.push(chunk);
  assert.equal(chunks[0].choices[0].delta.content,'hi');
  globalThis.fetch=async()=>Response.json({error:{message:'Denied',code:'invalid_api_key'}},{status:401});
  await assert.rejects(g.models(),err=>err instanceof GatewayError&&err.code==='invalid_api_key');
  globalThis.fetch=async()=>new Response('data: {"choices":[]}\n\n');
  await assert.rejects(async()=>{for await(const chunk of g.stream('provider/model',[])){}},err=>err.code==='stream_interrupted');
 }finally{globalThis.fetch=original;}
});
