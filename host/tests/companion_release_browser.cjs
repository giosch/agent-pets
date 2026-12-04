// Isolated headless test of our own HTTP fixtures; no desktop/profile interaction.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..');
const descriptor=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/companion-release.json')));
const commandResult=spawnSync(process.env.HABITAT_PYTHON||'python',['-c',
  "import json,sys; from agent_pets_habitat.companion_release import check; print(json.dumps(check('0.2.0a6',release=json.load(sys.stdin))))"],
  {input:JSON.stringify(descriptor),encoding:'utf8',env:{...process.env,PYTHONPATH:path.join(root,'host')}});
assert.equal(commandResult.status,0,commandResult.stderr);
const update=JSON.parse(commandResult.stdout);
const actions=[];
let offline=false;
const connections = {
  on_demand:true, version:descriptor.version, setup_complete:false, first_use_pending:true,
  control_command:'agent-pets', device:{state:'web_setup',message:'Web setup is open.'},
  agents:{codex:{state:'available',profile:'codex/hooks.json'},claude:{state:'available',profile:'claude/settings.json'}}
};
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.json':'application/json'};
const server=http.createServer(async(req,res)=>{
  const url=new URL(req.url,'http://localhost');
  function json(value,status=200){res.writeHead(status,{'Content-Type':'application/json'});res.end(JSON.stringify(value));}
  if(url.pathname==='/release.json')return json({},404);
  if(url.pathname==='/candidate.json')return json({...descriptor,preview:true,onboarding:'live-pet'});
  if(url.pathname==='/platforms/windows-x64/candidate.json')return json({...descriptor,platform:'windows-x64',preview:true,onboarding:'live-pet'});
  if(url.pathname==='/v1/connections')return json(connections);
  if(url.pathname==='/manage'){
    let raw='';for await(const data of req)raw+=data;
    assert.equal(req.headers.authorization,'Bearer fixture-private-key');
    const body=JSON.parse(raw);actions.push(body.action);
    if(body.action==='install'){
      connections.agents[body.source].state='installed';
      return json({verified:true});
    }
    return offline?json({error:'Offline; your companion keeps working.'},400):json(update);
  }
  const web='/connections'===url.pathname||['/connections.js','/habitat.css'].includes(url.pathname);
  const relative=url.pathname==='/connections'?'connections.html':url.pathname==='/'?'index.html':url.pathname.slice(1);
  const base=path.join(root,web?'host/agent_pets_habitat/web':'site');
  const file=path.resolve(base,relative);
  if(!file.startsWith(base+path.sep)||!fs.existsSync(file)){res.writeHead(404);res.end();return;}
  res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream'});res.end(fs.readFileSync(file));
});
async function main(){
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const url='http://127.0.0.1:'+server.address().port;
  const browser=await chromium.launch({headless:true,executablePath:process.env.HABITAT_CHROMIUM||undefined});
  const errors=[];
  try{
    const context=await browser.newContext({permissions:['clipboard-read','clipboard-write'],viewport:{width:1280,height:900}});
    context.on('weberror',error=>errors.push(error.error().message));
    const page=await context.newPage();
    await page.goto(url);
    assert.equal(await page.locator('#faq details[open]').count(),0);
    await page.selectOption('#platform','windows');
    await page.getByText(/The installer listing is unavailable/).waitFor();
    assert.equal(await page.locator('#copy-install').isVisible(),false);
    await page.getByRole('button',{name:'Copy command to reopen Connections'}).click();
    assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/Scripts\/python\.exe.* settings$/);
    await page.selectOption('#platform','');
    assert.equal(await page.locator('[data-command="settings"]').isEnabled(),false);
    let finishLookup;
    const listingPending=new Promise(resolve=>{finishLookup=resolve;});
    await page.route('**/platforms/ubuntu-26.04-x64/release.json',async route=>{
      await listingPending;
      await route.fulfill({status:503,body:''});
    });
    await page.selectOption('#platform','linux');
    assert.equal(await page.locator('#command').inputValue(),'');
    await page.getByRole('button',{name:'Copy status command'}).click();
    const statusCommand=await page.evaluate(()=>navigator.clipboard.readText());
    assert.match(statusCommand,/bin\/agent-pets" status$/);
    finishLookup();
    await page.getByText(/The installer listing is unavailable/).waitFor();
    assert.equal(await page.locator('#controls-command').inputValue(),statusCommand);
    await page.selectOption('#platform','macos-arm64');
    await page.getByText('Preview for testing · Companion 0.3.0',{exact:false}).waitFor();
    assert.equal(await page.locator('#journey-steps').isVisible(),true);
    assert.equal(await page.locator('#legacy-finish').isVisible(),false);
    await page.getByRole('button',{name:'Copy preview setup command'}).click();
    assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),update.command);
    assert.equal(await page.locator('a.secondary-link').getAttribute('href'),descriptor.web_url);
    assert.equal(await page.locator('#updates a[href^="https:"]').getAttribute('href'),descriptor.web_url);
    await page.screenshot({path:'site-desktop.png',fullPage:true});
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.screenshot({path:'site-mobile.png',fullPage:true});
    await page.locator('#setup').getByRole('link',{name:'Go wireless steps'}).click();
    await page.locator('#bluetooth-companion-offline').waitFor();
    assert.equal(await page.locator('#faq details[open]').count(),1);
    await page.locator('#faq details[open] summary').click();
    assert.equal(await page.locator('#faq details[open]').count(),0);
    const linkedPage=await context.newPage();
    await linkedPage.goto(url+'/#bluetooth-companion-offline');
    await linkedPage.locator('#bluetooth-companion-offline').waitFor();
    assert.equal(await linkedPage.locator('#faq details[open]').count(),1);
    await linkedPage.close();
    await page.goto(url+'/connections#manage=fixture-private-key');
    await page.locator('#journey').getByText(/Which coding agent/).waitFor();
    await page.getByRole('button',{name:'Connect Claude Code'}).click();
    await page.locator('#journey').getByText(/tap Use this pet/).waitFor();
    connections.device = {state:'connected',transport:'USB',message:'Connected by USB'};
    await page.locator('#journey').getByText(/Send a prompt in a new Claude Code chat/).waitFor();
    assert.equal(await page.locator('#device-pair').isVisible(),false);
    connections.first_use_pending = false;
    connections.setup_complete = true;
    connections.first_live_agent = 'claude';
    await page.locator('#journey').getByText(/Your Claude Code pet is live/).waitFor();
    assert.equal(await page.locator('#finish').isVisible(),false);
    assert.equal(await page.locator('#device-pair').isVisible(),true);
    assert.equal(await page.locator('#device-update').count(),0);
    assert.equal(await page.locator('#web-settings').isVisible(),true);
    await page.getByRole('button',{name:'Check companion updates'}).click();
    await page.getByRole('button',{name:'Copy update command'}).click();
    assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),update.command);
    await page.locator('#companion-maintenance summary').click();
    await page.getByRole('button',{name:'Copy Rollback command'}).click();
    assert.ok((await page.evaluate(()=>navigator.clipboard.readText())).endsWith(' rollback'));
    assert.deepEqual(actions,['install','updates']);
    offline=true;
    await page.getByRole('button',{name:'Check companion updates'}).click();
    await page.getByText('Could not check for updates. Offline; your companion keeps working.').waitFor();
    assert.equal(await page.locator('#copy-update').isVisible(),false);
    await page.screenshot({path:'companion-connections.png',fullPage:true});
    assert.deepEqual(errors,[]);
    await context.close();
    const fallback=await browser.newContext();
    await fallback.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{value:undefined}));
    const plain=await fallback.newPage();await plain.goto(url);
    await plain.selectOption('#platform','macos-arm64');
    await plain.getByRole('button',{name:'Copy preview setup command'}).click();
    await plain.getByText('Command selected. Copy it and run it in your terminal.').waitFor();
    assert.equal(await plain.locator('#command').inputValue(),update.command);
    await plain.goto(url+'/?preview=1');
    await plain.selectOption('#platform','windows');
    await plain.getByRole('button',{name:'Copy preview setup command'}).click();
    assert.match(await plain.locator('#command').inputValue(),/Scripts\/python\.exe.*setup --sha256/);
    await plain.route('**/release.json',route=>route.fulfill({json:descriptor}));
    await plain.goto(url+'/#updates');
    await plain.selectOption('#platform','macos-arm64');
    await plain.getByRole('button',{name:'Copy setup command',exact:true}).waitFor();
    assert.equal(await plain.locator('#legacy-finish').isVisible(),true);
    assert.equal(await plain.locator('#journey-steps').isVisible(),false);
    assert.equal(await plain.locator('#updates').getByText('Save for offline use',{exact:true}).isVisible(),true);
    console.log('Website desktop/mobile, pinned clipboard/fallback, authenticated Connections update and offline recovery passed.');
    await fallback.close();
  }finally{await browser.close();await new Promise(resolve=>server.close(resolve));}
}
main().catch(error=>{console.error(error);server.close();process.exitCode=1;});
