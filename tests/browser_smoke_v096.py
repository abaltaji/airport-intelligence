from pathlib import Path
from copy import deepcopy
import json,sys
sys.path.insert(0,str(Path.cwd()))
from tests.test_v090_scenario import model
from app.scenario_v090 import evaluate,defaults
from app.grid_intelligence import analyze_grid,demand_memberships
from app.visibility import vga
from playwright.sync_api import sync_playwright
c=model();c.update(name='Airport A',candidate_id='a',app_format='0.9.6',model3d={'visibility':{'complete':False}},checkpoint_stages=['checkin','security','passport']);
for s in c['spaces']:
    poly=s['polygon'];s['bounds']=[poly[0][0],poly[0][1],poly[2][0],poly[2][1]]
for i,e in enumerate(c['connections']):e.update(id=str(i),length_m=10)
params=defaults(c);params['peak']=80
op=evaluate(c,params);grid=analyze_grid(c,1.5);grid['demand_memberships']=demand_memberships(c,grid);vis=vga(c,spacing=1.5,max_points=40,allow_partial=True,full_grid=True,allow_footprint_preview=True)
e={'checks':[],'summary':{},'benchmarks':[],'categories':[],'provisional_performance':{'categories':[]},'flow_analysis':{}}
records={i:dict(id=i,candidate={**c,'name':'Airport '+i.upper(),'candidate_id':i},evaluation=e,operations=op,grid=grid,visibility_vga=vis) for i in ('a','b')}
web=Path('app/web');calls=[];errors=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    page=browser.new_page(viewport={'width':1440,'height':900});page.on('pageerror',lambda e:errors.append(str(e)))
    def intercept(r):
        path=r.request.url.split('http://aic.local')[-1];calls.append((r.request.method,path))
        if path=='/api/candidates':return r.fulfill(json={'candidates':[{'id':i,'name':'Airport '+i.upper(),'spaces':len(c['spaces']),'connections':len(c['connections']),'source':'IFC'} for i in records]})
        if path.startswith('/api/candidates/'):return r.fulfill(json=records[path.rsplit('/',1)[-1]])
        if path=='/api/parameters':return r.fulfill(json={'result':op,'saved':params})
        if path=='/api/visibility':return r.fulfill(json=vis)
        p=web/path.lstrip('/');return r.fulfill(body=p.read_bytes(),content_type='text/javascript' if p.suffix=='.js' else 'text/html') if p.is_file() else r.fulfill(status=404,body='')
    data={'/api/candidates':{'candidates':[{'id':i,'name':'Airport '+i.upper(),'spaces':len(c['spaces']),'connections':len(c['connections']),'source':'IFC'} for i in records]},**{'/api/candidates/'+i:r for i,r in records.items()},'/api/parameters':{'result':op,'saved':params},'/api/visibility':vis}
    init='<script>window.mockCalls=[];window.mockData='+json.dumps(data).replace('</','<\\/')+';window.fetch=async (url,opts)=>{window.mockCalls.push([opts?.method||"GET",url]);return {ok:true,json:async()=>window.mockData[url]||{}}}</script>'
    html=(web/'index.html').read_text();import re
    html=re.sub(r'<script src="/([^"]+)"></script>',lambda m:'<script>'+(web/m[1]).read_text().replace('</script','<\\/script')+'</script>',html)
    html=html.replace('<head>','<head>'+init,1)
    page.set_content(html);page.wait_for_selector('.radial096');print('Overview radial OK')
    page.locator('[data-page90="performance"]').click();page.wait_for_selector('#dailyMetric092');assert 'Average movement time' not in page.locator('#dailyMetric092').inner_text();page.locator('[data-perfmode092="comfort"]').click();assert 'on' in page.locator('[data-perfmode092="comfort"]').get_attribute('class');page.locator('#dailyMetric092').select_option('average_distance');assert page.locator('[data-series096]').count()==1;page.locator('[data-series096]').click();assert page.locator('[data-series096]').get_attribute('aria-pressed')=='false';print('Performance graphs, toggle OK')
    page.locator('[data-page90="graph"]').click();page.locator('#graphAnalysis').select_option('betweenness');assert page.locator('#betMode095').count()==0;assert page.locator('.centrality-grid rect').count()>0;page.locator('#graphAnalysis').select_option('visibility');assert 'FOOTPRINT-ONLY' in page.locator('body').inner_text();print('Betweenness and VGA provisional render OK')
    page.locator('[data-page90="compare"]').click();page.wait_for_selector('#compareSummary096 .radial096');assert page.locator('.compareBar096').count()==2;assert page.locator('#v90compareName').count()==0;print('Compare summary and bars OK')
    page.locator('#candidateSelect').select_option('b');page.wait_for_function("document.querySelector('#candidateSelect').value==='b' && document.querySelector('#compareSummary096 .radial096')");calls=page.evaluate('window.mockCalls');assert not [q for q in calls if q[0]=='POST' and q[1] in ('/api/parameters','/api/grid')];print('Switch airport without calculation request OK')
    page.locator('[data-page90="journeys"]').click();page.wait_for_selector('[data-p90="peak"]');assert page.locator('#v90SavedList').count()==0;page.locator('[data-p90="peak"]').fill('100');page.locator('[data-p90="peak"]').dispatch_event('change');page.wait_for_timeout(600);assert ['POST','/api/parameters'] in page.evaluate('window.mockCalls');print('Parameter edit recalculation OK')
    print('JS errors:',errors);assert not errors
    browser.close()
