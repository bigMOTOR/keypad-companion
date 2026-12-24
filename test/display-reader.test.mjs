import test from 'node:test';
import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import {PassThrough} from 'node:stream';
import {createDisplayReader} from '../display-reader.mjs';
function fakeSpawn(answer){
 const children=[];
 const spawnProcess=()=>{
  const child=Object.assign(new EventEmitter(),{stdin:new PassThrough(),stdout:new PassThrough(),killed:0,kill(){child.killed++;}});
  const index=children.push(child)-1;child.stdin.on('data',()=>answer(child,index));return child;
 };
 return {children,spawnProcess};
}
const reply=(child,value)=>child.stdout.write(JSON.stringify(value)+'\n');
test('many readings share one process',async()=>{
 let level=0;const {children,spawnProcess}=fakeSpawn(child=>reply(child,{available:true,brightness:++level}));
 const reader=createDisplayReader({spawnProcess});
 for(let i=1;i<=100;i++)assert.equal((await reader.read()).brightness,i);
 assert.equal(children.length,1);reader.stop();assert.equal(children[0].killed,1);
});
test('a reply split between chunks is one reading',async()=>{
 const {spawnProcess}=fakeSpawn(child=>{child.stdout.write('{"available":');setImmediate(()=>child.stdout.write('false}\n'));});
 const reader=createDisplayReader({spawnProcess});assert.deepEqual(await reader.read(),{available:false});reader.stop();
});
test('a hung reader is killed and its late reply cannot answer the next reading',async()=>{
 const {children,spawnProcess}=fakeSpawn((child,index)=>{if(index===1){reply(children[0],{brightness:0.1});reply(child,{brightness:0.9});}});
 let time=0;const reader=createDisplayReader({spawnProcess,timeoutMs:20,now:()=>time});
 await assert.rejects(reader.read(),/timeout/);assert.equal(children[0].killed,1);time=60000;
 assert.equal((await reader.read()).brightness,0.9);assert.equal(children.length,2);reader.stop();
});
test('a stopped or broken reader fails the reading and restarts at most once a minute',async()=>{
 const {children,spawnProcess}=fakeSpawn((child,index)=>{if(index===0)child.emit('exit',1);else if(index===1)child.stdout.write('oops\n');else reply(child,{available:true});});
 let time=0;const reader=createDisplayReader({spawnProcess,now:()=>time});
 await assert.rejects(reader.read(),/stopped/);
 for(time=5000;time<60000;time+=5000)await assert.rejects(reader.read(),/waiting to restart/);
 assert.equal(children.length,1);await assert.rejects(reader.read(),SyntaxError);time+=60000;
 assert.deepEqual(await reader.read(),{available:true});assert.equal(children.length,3);reader.stop();
});
