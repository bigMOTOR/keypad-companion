import {spawn} from 'node:child_process';
// Keep one reader process: each new WindowServer client leaks a Mach port there until macOS kills the session.
export function createDisplayReader({script,timeoutMs=3000,retryMs=60000,now=()=>performance.now(),spawnProcess=spawn}={}){
  let child=null,pending=null,buffer='',retryAt=0;
  const settle=()=>{const request=pending;pending=null;clearTimeout(request?.timer);return request;};
  // A reader that keeps failing must not turn back into a process per reading.
  const drop=error=>{const old=child;if(old)retryAt=now()+retryMs;child=null;buffer='';old?.kill();settle()?.reject(error);};
  function start(){
    if(now()<retryAt)throw new Error('Display reader is waiting to restart');
    const current=child=spawnProcess('/usr/bin/python3',[script],{stdio:['pipe','pipe','inherit']});
    const fail=error=>{if(child===current)drop(error);};
    current.on('error',fail);current.on('exit',()=>fail(new Error('Display reader stopped')));current.stdin.on('error',fail);
    current.stdout.setEncoding('utf8');
    current.stdout.on('data',chunk=>{
      if(child!==current)return;
      buffer+=chunk;const end=buffer.indexOf('\n');if(end<0)return;
      const line=buffer.slice(0,end);buffer=buffer.slice(end+1);
      let value;try{value=JSON.parse(line);}catch(error){fail(error);return;}
      settle()?.resolve(value);
    });
  }
  return {
    read(){
      if(pending)return Promise.reject(new Error('Display reader is busy'));
      return new Promise((resolve,reject)=>{
        pending={resolve,reject,timer:setTimeout(()=>drop(new Error('Display reader timeout')),timeoutMs)};
        try{if(!child)start();child.stdin.write('\n');}catch(error){drop(error);}
      });
    },
    stop(){drop(new Error('Display reader stopped'));}
  };
}
