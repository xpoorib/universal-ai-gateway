import {Gateway} from '../packages/sdk-typescript/index.js';
// Pass server-side secrets from your application's environment; never bundle them into public frontend code.
export async function chat(baseUrl: string,apiKey: string) {
 const gateway=new Gateway(baseUrl,apiKey);
 const models=await gateway.models();
 const model=models.data[0]?.id;
 if(!model)throw new Error('No connected models');
 return gateway.complete(model,[{role:'user',content:'Hello gateway'}]);
}
