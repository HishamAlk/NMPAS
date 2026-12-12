// Optional: npm install playwright && npx playwright install chromium
// Start python -m nmpas.server first. Browser testing is not required to run the app.
const {chromium}=require('playwright');
(async()=>{
const b=await chromium.launch({headless:true});const p=await b.newPage();const errors=[];p.on('pageerror',e=>errors.push(String(e)));
await p.goto('http://127.0.0.1:8765');await p.waitForFunction(()=>document.querySelector('#split').textContent.includes('60/20'));
for(const dataset of ['custom','cicids2017','nsl_kdd']){
 await p.selectOption('#dataset',dataset);await p.click('[data-page=\"data\"]');await p.click('#demo');
 await p.waitForFunction(()=>document.querySelector('#message').textContent.includes('Saved'));
 if(!await p.locator('#recent tbody tr').count())throw Error('Missing predictions');
}
await p.selectOption('#dataset','custom');await p.click('[data-page=\"alerts\"]');
await p.locator('[data-ack]').first().click();await p.waitForFunction(()=>document.querySelector('#message').textContent.includes('acknowledged'));
await p.setViewportSize({width:390,height:844});
const overflow=await p.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth);
await b.close();console.log({errors,overflow});if(errors.length||overflow)process.exit(1);
})();
