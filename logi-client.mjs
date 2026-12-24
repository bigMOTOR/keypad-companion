import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {homedir} from 'node:os';
const settingsFile=join(homedir(),'Library/Application Support/Logi/LogiPluginService/LoupedeckSettings.ini');
export function createKeypadClient({executable,run=promisify(execFile)}){
  const call=async args=>{
    let stdout;
    try{({stdout}=await run(executable,args,{encoding:'utf8',timeout:5000}));}
    catch(error){throw new Error(error.stderr?.trim()||'MX Keypad brightness is unavailable');}
    const value=/^\d+\n$/.test(stdout)?Number(stdout):NaN;
    if(!(value<=100))throw new Error('Unexpected MX Keypad brightness response');
    return value;
  };
  return {
    read:()=>call([]),
    async set(value){
      if(!Number.isInteger(value)||value<1||value>100)throw new Error('Brightness must be an integer from 1 to 100');
      const actual=await call([String(value)]);
      if(actual!==value)throw new Error(`Brightness verification failed: ${actual} instead of ${value}`);
      return actual;
    }
  };
}
// Logitech keeps its own value and sends it again when the keypad or its service reconnects.
export function logitechStoredBrightness(read=()=>readFileSync(settingsFile,'utf8')){
  try{const match=read().match(/^Extended\/DisplayBrightness70=(\d+)\r?$/m);return match?Number(match[1]):null;}catch{return null;}
}
export const isManualBrightness=({current,applied,stored})=>applied!==null&&!applied.includes(current)&&current!==stored;
