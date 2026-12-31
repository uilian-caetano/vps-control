'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const code=fs.readFileSync(require('node:path').join(__dirname,'../../src/resources/site_status_poll.js'),'utf8');
function fixture({pending=true,body='updates',focus=false,visible=true}={}) {
    const timers=[],events={},fetches=[],replaced=[];
    const fresh={dataset:{livePanel:body},querySelector:()=>null,contains:()=>false};
    const existing={dataset:{livePanel:body},querySelector:q=>q.startsWith('[data-live-pending')&&pending?{}:null,contains:()=>focus,replaceWith:value=>replaced.push(value)};
    const footer={textContent:'Build 168'};
    const document={visibilityState:visible?'visible':'hidden',activeElement:{},querySelector:q=>q==='main > footer'?footer:existing,importNode:x=>x,addEventListener:(type,callback)=>events[type]=callback};
    const context={document,location:{pathname:'/sites',search:'?tab='+body},setTimeout:(fn,ms)=>{timers.push({fn,ms});return timers.length;},clearTimeout:()=>{},AbortController,DOMParser:class{parseFromString(){return {querySelector:q=>q==='main > footer'?{textContent:'Build 169'}:fresh};}},fetch:async(url,options)=>{fetches.push({url,options});return {ok:true,type:'basic',headers:{get:()=>body},text:async()=>'<article></article>'};}};
    vm.runInNewContext(code,context);
    return {context,timers,events,fetches,replaced,footer,existing,fresh};
}
(async()=>{
    let f=fixture();assert.equal(f.timers[0].ms,5000);await f.timers[0].fn();assert.equal(f.fetches.length,1);assert.equal(f.fetches[0].options.method,'GET');assert.equal(f.fetches[0].options.credentials,'same-origin');assert.equal(f.fetches[0].url,'/sites?tab=updates');assert.equal(f.replaced[0],f.fresh);assert.equal(f.footer.textContent,'Build 169');
    f=fixture({pending:false});assert.equal(f.timers[0].ms,30000);f.events.input({target:{closest:()=>true}});await f.timers[0].fn();assert.equal(f.fetches.length,0);assert.equal(f.replaced.length,0);
    f=fixture({visible:false});await f.timers[0].fn();assert.equal(f.fetches.length,0);
    f=fixture();f.events.submit({target:{closest:()=>true}});await f.timers[0].fn();assert.equal(f.fetches.length,0);
    f=fixture({focus:true});await f.timers[0].fn();assert.equal(f.fetches.length,0);
    f=fixture({body:'sites'});await f.timers[0].fn();assert.equal(f.fetches[0].url,'/sites?tab=sites');
    f=fixture({body:'backups'});await f.timers[0].fn();assert.equal(f.fetches[0].url,'/sites?tab=backups');
    console.log('status GET polling and form preservation: OK');
})().catch(error=>{console.error(error);process.exitCode=1;});
