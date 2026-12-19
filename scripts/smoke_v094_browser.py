import sys,json,pathlib
# Run from the application root; requires optional playwright and Chromium.
sys.path.insert(0,str(pathlib.Path.cwd()))
from tests.test_v094_event_queues import full_model
from app.scenario_v090 import defaults,evaluate
from app.grid_intelligence import analyze_grid
from playwright.sync_api import sync_playwright
c=full_model();c.update(name='Synthetic terminal',candidate_id='test094',warnings=[],source='IFC',model3d={});p=defaults(c);p['peak']=80;p['equipment'].pop('C');r=evaluate(c,p)
g=analyze_grid(c,step=1.5)
# Real scenario and graph outputs; legacy diagnostic stubs only for UI initialization.
record={'id':'test094','candidate':c,'evaluation':{'checks':[],'summary':{},'categories':[],'provisional_performance':{},'flow_analysis':{},'coverage':{}},'visibility_vga':None}
responses={'/api/candidates':{'candidates':[{'id':'test094','name':c['name']}]},'/api/candidates/test094':record,'/api/scenario':{'result':r,'saved':p,'active':'Initial scenario','names':['Initial scenario']},'/api/grid':g}
root=pathlib.Path('app/web');html=(root/'index.html').read_text()
for name in ('viewer3d.js','app.js','scenario090.js'):
 html=html.replace(f'<script src="/{name}"></script>','<script>'+ (root/name).read_text().replace('</script>','<\\/script>')+'</script>')
html=html.replace('<script>','<script>window.fetch=async (url,opts)=>{let data=window.__api94[url];return {ok:!!data,json:async()=>data||{error:"Unknown test URL"}}};window.__api94='+json.dumps(responses).replace('</','<\\/')+';</script><script>',1)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1500,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_content(html,wait_until='domcontentloaded');page.wait_for_function('state.result090?.version === "0.9.4"',timeout=15000)
 page.evaluate("page('journeys')");assert page.locator('#resetRecommended094').count()==1;assert 'Recommended quantity assumed' in page.locator('body').text_content();assert '15.75' in page.locator('body').text_content();page.screenshot(path='/tmp/aic94-journey.png')
 page.evaluate("state.graphAnalysis='degree';page('graph')");page.wait_for_function('state.gridData?.points?.length>0');
 for metric in ('degree','betweenness','closeness'):
  page.evaluate(f"state.graphAnalysis='{metric}';render()")
  assert page.locator('.canvas-header #graphHour91').count()==1,metric
  assert page.locator('#graphHour91').count()==1
  page.locator('#graphHour91').select_option('16');assert page.evaluate('state.hour090')==16
  assert 'Actual speed (m/s)' in page.locator('body').inner_text()
 page.evaluate("page('performance')");assert page.locator('#dailyMetric092').count()==1
 for metric in ('average_time','average_movement','average_wait','average_distance'):
  page.locator('#dailyMetric092').select_option(metric)
 assert not errors,errors
 print('Browser synthetic smoke passed: equipment panel, fixed processing, all three centrality hour controls, shared hour and four performance graphs. No JS errors.')
 b.close()
