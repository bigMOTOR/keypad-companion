import test from 'node:test';
import assert from 'node:assert/strict';
import {createKeypadClient,logitechStoredBrightness,isManualBrightness} from '../logi-client.mjs';
test('reads and writes through the USB helper and verifies the written value',async()=>{
 let level=10;const calls=[];
 const client=createKeypadClient({executable:'/helper',run:async(file,args)=>{calls.push([file,...args]);if(args.length)level=Number(args[0]);return {stdout:`${level}\n`};}});
 assert.equal(await client.read(),10);assert.equal(await client.set(35),35);
 assert.deepEqual(calls,[['/helper'],['/helper','35']]);
 for(const value of [0,101,1.5,'20'])await assert.rejects(client.set(value),/integer from 1 to 100/);
 assert.equal(calls.length,2);
});
test('helper failures and unexpected values are errors',async()=>{
 const client=run=>createKeypadClient({executable:'/helper',run});
 await assert.rejects(client(async()=>{throw Object.assign(new Error('exit 1'),{stderr:'MX Keypad is not connected\n'});}).read(),/^Error: MX Keypad is not connected$/);
 for(const stdout of ['','101\n','oops\n'])await assert.rejects(client(async()=>({stdout})).read(),/Unexpected/);
 await assert.rejects(client(async()=>({stdout:'10\n'})).set(20),/10 instead of 20/);
});
test('only a value that neither Companion nor Logitech kept counts as manual',()=>{
 const stored=logitechStoredBrightness(()=>'\ufeff; note\r\nExtended/DisplayBrightness70=10\r\nLoupedeck/Region=UA\r\n');
 assert.equal(stored,10);assert.equal(logitechStoredBrightness(()=>{throw new Error('missing');}),null);
 assert.equal(isManualBrightness({current:20,applied:[20],stored}),false);
 assert.equal(isManualBrightness({current:10,applied:[20],stored}),false);
 assert.equal(isManualBrightness({current:35,applied:[20],stored}),true);
 assert.equal(isManualBrightness({current:35,applied:null,stored}),false);
 assert.equal(isManualBrightness({current:10,applied:[20],stored:null}),true);
 for(const [current,manual] of [[20,false],[30,false],[35,true]])assert.equal(isManualBrightness({current,applied:[20,30],stored}),manual);
});
