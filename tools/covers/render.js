// node render.js ep07  → renders every style for every clip into ep07/out/<clip>-<style>.jpg
const {chromium}=require('playwright');const fs=require('fs');const path=require('path');
const ep=process.argv[2];const dir=path.join(__dirname,ep);const cfg=JSON.parse(fs.readFileSync(path.join(dir,'covers.json')));
const STYLES=(process.argv[3]||"quote,host,points,word,board,time,wave").split(",");
(async()=>{const b=await chromium.launch();fs.mkdirSync(path.join(dir,'out'),{recursive:true});
 for(const [k,clip] of Object.entries(cfg.clips)){const wf=path.join(dir,k+'.wave.json');
  const DATA={...cfg,clip,wave:fs.existsSync(wf)?JSON.parse(fs.readFileSync(wf)):[]};
  for(const s of STYLES){const p=await b.newPage({viewport:{width:1080,height:1920}});
   await p.addInitScript(d=>{window.DATA=d},DATA);
   await p.goto('file://'+path.join(__dirname,'template.html')+'?style='+s);await p.waitForFunction(()=>document.body.dataset.ready);await p.waitForTimeout(100);
   await p.screenshot({path:path.join(dir,'out',`${k}-${s}.jpg`),type:'jpeg',quality:92});await p.close()}}
 await b.close()})();
