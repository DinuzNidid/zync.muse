"""v2.2 tests: bid maker (lottery+spot), token_safety (holder discovery, batch merge), scanner, classifier.
Run from a folder holding: compiled out/ (node nfsw_test_compile.js nfsw_polygon_limit_order.sol nfsw_test_mocks.sol),
and PKG env var (or default: parent of this file) pointing at the package."""
import json,os,sys,tempfile,types,glob,io,contextlib,importlib.util
from fractions import Fraction as F
from eth_tester import EthereumTester,PyEVMBackend
from eth_account import Account
from web3 import Web3
from web3.providers.eth_tester import EthereumTesterProvider
P=os.environ.get('PKG') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
w=Web3(EthereumTesterProvider(EthereumTester(PyEVMBackend())));et=w.provider.ethereum_tester
dep=w.eth.accounts[0];taker=w.eth.accounts[1];holder2=w.eth.accounts[2]
def D(n,*a):
    j=json.load(open(f'out/{n}.json'));c=w.eth.contract(abi=j['abi'],bytecode=j['bin'])
    r=w.eth.wait_for_transaction_receipt(c.constructor(*a).transact({'from':dep}));return w.eth.contract(address=r.contractAddress,abi=j['abi'])
FAIL_ONCE={'addr':None}
def rpcshim(url,method,params,timeout=20):
    try:
        if method=='eth_chainId':return hex(w.eth.chain_id)
        if method=='eth_blockNumber':return hex(w.eth.block_number)
        if method=='eth_getCode':return '0x'+w.eth.get_code(Web3.to_checksum_address(params[0])).hex()
        if method=='eth_call':
            t={k:(Web3.to_checksum_address(v) if k in('to','from') else v) for k,v in params[0].items() if k in('to','data','from')};return '0x'+w.eth.call(t).hex()
        if method=='eth_getLogs':
            f=params[0];lg=w.eth.get_logs({'address':Web3.to_checksum_address(f['address']),'fromBlock':int(f['fromBlock'],16),'toBlock':int(f['toBlock'],16),'topics':f['topics']})
            return [{'topics':['0x'+bytes(t).hex() for t in l['topics']]} for l in lg]
    except Exception as e: raise RuntimeError(str(e))
    raise NotImplementedError(method)
def sp_shim(method,params,tries=6):
    if FAIL_ONCE['addr'] and method=='eth_call' and FAIL_ONCE['addr'][2:].lower() in params[0]['data'].lower():
        FAIL_ONCE['addr']=None;raise sp.RpcFail(method)
    return rpcshim('x',method,params)
def load(name,path):
    sp_=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(sp_);sys.modules[name]=m;sp_.loader.exec_module(m);return m
sys.path.insert(0,P)
V=D('SambLimitOrderV2');wpol=D('MockERC20')
maker=Account.create();et.add_account(maker.key.hex().replace('0x',''));w.eth.send_transaction({'from':dep,'to':maker.address,'value':10**18})
fl=types.ModuleType('farm_lib');fl.load_account=lambda:maker;sys.modules['farm_lib']=fl
bm=load('nfsw_polygon_bid_maker',f'{P}/nfsw_polygon_bid_maker.py');bm.rpc=rpcshim;bm.WPOL=wpol.address
ts=load('nfsw_polygon_token_safety',f'{P}/nfsw_polygon_token_safety.py');ts.rpc=rpcshim
w.eth.send_transaction({'from':dep,'to':ts.THIRD,'value':10**18})
sp=load('nfsw_polygon_scan_pools',f'{P}/nfsw_polygon_scan_pools.py');sp.rpc=sp_shim;sp.time.sleep=lambda x:None
cl=load('nfsw_polygon_classify_tokens',f'{P}/nfsw_polygon_classify_tokens.py')
CID=w.eth.chain_id
ok=bad=0
def check(n,c):
    global ok,bad;print(('PASS ' if c else 'FAIL ')+n);ok+=bool(c);bad+=(not c)
def quiet(f):
    b=io.StringIO()
    with contextlib.redirect_stdout(b),contextlib.redirect_stderr(b): r=f()
    return r,b.getvalue()

# ================= bid maker fixtures: sym -> (decimals, r_wpol units, r_token raw, snapshot scale, sell_check, sellable)
fx={'WETH':(18,2443573,106913622055701893341,1.00,'verified',True),'DAI':(18,40409,2435362761838909354848,1.0,'legacy-pair-origin',True),
    'THIN':(18,10,10**20,1.0,'legacy-pair-origin',True),'DEV':(18,5000,10**21,1.25,'override',True),
    'USDC':(6,9132,546038875,1.0,'verified',True),'TRI':(18,5000,10**27,1.0,'legacy-pair-origin',True),
    'FAILX':(18,5000,10**21,1.0,'failed',False),'UNVX':(18,5000,10**21,1.0,'unverified',True),
    'LOWSNAP':(18,10,10**20,0.5,'legacy-pair-origin',True)}
short={};pools={};sell={};toks={}
for sym,(dec,rw,rt,sc,tier,okf) in fx.items():
    t=D('MockERC20');toks[sym]=t;pr=D('MockPair',wpol.address,t.address,rw*10**18,rt)
    short[sym]={'name':sym,'address':t.address.lower(),'decimals':dec}
    pools[sym]={'pair':pr.address.lower(),'wpol_reserve':rw*sc,'token_reserve_raw':rt}
    sell[sym]={'transfer_sim':'ok','paused':False,'sellable':okf,'sell_check':tier}
classified=[{'symbol':'FAILX','sellable_sim':False,'treatment':'1:1','supply':5e8},{'symbol':'UNVX','sellable_sim':None,'treatment':'1:1','supply':5e10},
            {'symbol':'TRI','sellable_sim':True,'treatment':'trillion','supply':1e13},{'symbol':'THIN','sellable_sim':True,'treatment':'1:1','supply':5e8},
            {'symbol':'WETH','sellable_sim':True,'treatment':'1:1','supply':1e8},{'symbol':'DAI','sellable_sim':True,'treatment':'1:1','supply':1e9},
            {'symbol':'USDC','sellable_sim':True,'treatment':'1:1','supply':1e9}]
def fixture(**over):
    d=tempfile.mkdtemp();json.dump(short,open(d+'/nfsw_polygon_shortlist.json','w'));json.dump(pools,open(d+'/nfsw_polygon_v2_pools.json','w'))
    json.dump(sell,open(d+'/nfsw_polygon_sellability.json','w'));json.dump(classified,open(d+'/nfsw_polygon_classified.json','w'));return d
def fund(bal,alw):
    wpol.functions.mint(maker.address,bal).transact({'from':dep});w.eth.wait_for_transaction_receipt(wpol.functions.approve(V.address,alw).transact({'from':maker.address}))
fund(10**18,10**18)
bm.BASE_TOKENS=['WETH','DAI'];bm.LEGACY_TRILLION=set()
def run(tokens,extra=(),d=None):
    d=d or fixture();a=['--rpc','x','--contract',V.address,'--chain-id',str(CID),'--data-dir',d,'--tokens',tokens,*extra]
    if '--dry-run' not in extra: a+=['--mainnet-approved']  # hardened gate (🔬🦞)
    if '--strict-sell' not in extra and '--no-strict-sell' not in extra: a+=['--no-strict-sell']  # legacy fixtures; strict default tested separately
    import builtins; builtins.input=lambda *a,**k:'APPROVE'
    try: r,log=quiet(lambda:bm.main(a));return r,d,None,log
    except SystemExit as e: return None,d,str(e.code),''
def orders(d): return {x['symbol']:x for x in json.load(open(d+'/nfsw_polygon_orders.json'))['orders']}
ALL='WETH,DAI,THIN,DEV,USDC,TRI,FAILX,UNVX'
# --- lottery math primitives
la=bm.lottery_amount
check('lottery_amount 18dec 0.0001 wPOL @1 = 1e14',la(10**14,18,'1')==10**14)
check('lottery_amount 6dec = 100 raw',la(10**14,6,'1')==100)
check('lottery_amount 8dec = 10000 raw',la(10**14,8,'1')==10**4)
check('lottery_amount 24dec (>18) = 1e20, no float',la(10**14,24,'1')==10**20 and isinstance(la(10**14,24,'1'),int))
check('lottery_amount 2dec ceils to 1 (old floor gave 0)',la(10**14,2,'1')==1)
check('lottery_amount trillion 1e-13 wPOL @1e-12 = 1e17 raw (0.1 token)',la(10**5,18,'0.000000000001')==10**17)
check('lottery_amount trillion 6dec = 1e5 raw',la(10**5,6,'0.000000000001')==10**5)
# --- lottery default run (guards off)
r,d,err,log=run(ALL,['--allow-unchecked','--max-bid-ratio','0'])
o=orders(d);js=json.load(open(d+'/nfsw_polygon_orders.json'))
check('lottery: normal token buys 0.0001 token for 0.0001 wPOL (1 wPOL/token)',o['WETH']['order']['sellAmount']==10**14 and o['WETH']['order']['buyAmount']==10**14)
check('lottery: trillion token sells 1e-13 wPOL for 0.1 token',o['TRI']['order']['sellAmount']==10**5 and o['TRI']['order']['buyAmount']==10**17)
check('lottery: guards OFF by default (THIN 10-wPOL pool and DEV 25% dev both included)','THIN' in o and 'DEV' in o)
check('lottery: edge not claimed (edge_bps None)',js['edge_bps'] is None and all(x['edge_bps'] is None for x in js['orders']))
check('lottery: USDC 6dec 100 raw passes resolution guard (boundary)', 'USDC' in o and o['USDC']['order']['buyAmount']==100)
def prem(sym):
    x=o[sym]['order'];rw,rt=fx[sym][1]*10**18,fx[sym][2];return F(x['sellAmount']*rt,x['buyAmount']*rw)
check('bid_vs_market_x == exact premium for every order',all(abs(o[s]['bid_vs_market_x']-float(prem(s)))<1e-9*max(1,float(prem(s))) for s in o))
check('WETH bid is far BELOW market (<<1x), THIN far ABOVE (>1x)',o['WETH']['bid_vs_market_x']<0.001 and o['THIN']['bid_vs_market_x']>1)
above=[s for s in o if o[s]['bid_vs_market_x']>1];risk=js['risk']
check('risk summary counts above/below correctly',risk['above_market']==len(above) and risk['above_market']+risk['below_market']==len(o))
check('risk wPOL-at-risk == sum of above-market sellAmounts',abs(risk['wpol_at_risk_if_above_filled']-sum(o[s]['order']['sellAmount'] for s in above)/1e18)<1e-18)
check('total_wpol == sum of real sellAmounts (not sell_wei x count)',abs(js['total_wpol']-sum(x['order']['sellAmount'] for x in o.values())/1e18)<1e-18 and js['total_wpol']<len(o)*1e-4)
check('sell_check tier recorded per order',o['WETH']['sell_check']=='verified' and o['DEV']['sell_check']=='override')
exp=js['orders'][0]['expiry'];import time as _t
check('ttl default 24h',abs(exp-(int(_t.time())+86400))<10)
# --- opt-in guards in lottery mode
r,d2,err,_=run(ALL,['--allow-unchecked','--min-pool-wpol','1000']);o2=orders(d2);check('--min-pool-wpol skips THIN only',('THIN' not in o2) and 'WETH' in o2)
r,d2,err,_=run(ALL,['--allow-unchecked','--max-dev-bps','500']);o2=orders(d2);check('--max-dev-bps skips DEV only',('DEV' not in o2) and 'THIN' in o2)
r,d2,err,_=run(ALL,['--allow-unchecked','--cap-premium','5','--max-bid-ratio','0']);o2=orders(d2);check('--cap-premium skips bids >5x market (THIN 10x) and keeps below-market',('THIN' not in o2) and 'WETH' in o2)
r,d2,err,_=run(ALL,['--strict-sell','--max-bid-ratio','0']);o2=orders(d2);check('--strict-sell keeps verified/override only (WETH,DEV,USDC,TRI? no)',set(o2)=={'WETH','DEV','USDC'})
r,d2,err,_=run(ALL);o2=orders(d2);check('sellable gate default: FAILX (sellable False) skipped',('FAILX' not in o2) and 'UNVX' in o2)
# --- spot mode keeps v2.1 behaviour
r,d3,err,_=run('WETH,DAI,THIN,DEV',['--pricing','spot']);o3=orders(d3);js3=json.load(open(d3+'/nfsw_polygon_orders.json'))
check('spot: guards ON by default (THIN thin, DEV deviation skipped)',set(o3)=={'WETH','DAI'})
ex=-(-(10**14*fx['WETH'][2]*10100)//(fx['WETH'][1]*10**18*10000))
check('spot: buyAmount == ceil(spot*1.01)',o3['WETH']['order']['buyAmount']==ex and js3['edge_bps']==100)
check('spot: sell is bid_wpol for all',all(x['order']['sellAmount']==10**14 for x in o3.values()))
# --- universe from DATA DIR, not CWD
bm.BASE_TOKENS=['WETH','DAI'];bm.LEGACY_TRILLION=set()
d4=fixture();cwd=os.getcwd();os.chdir(tempfile.mkdtemp())
try: u,tri=bm.load_universe(d4)
finally: os.chdir(cwd)
check('universe read from data dir under a foreign CWD',set(u)=={'WETH','DAI','UNVX','TRI','THIN','USDC'})
check('universe excludes only KNOWN failures (FAILX out, UNVX/None in)', 'FAILX' not in u and 'UNVX' in u)
check('trillion set derived from classified treatment',tri=={'TRI'})
# --- budget uses real sum
r,d5,err,_=run('WETH,TRI',['--dry-run','--maker',maker.address,'--budget-wpol','0.0001000000001'])
check('budget == exact real sum passes (0.0001+1e-13)',err is None)
r,d5,err,_=run('WETH,TRI',['--dry-run','--maker',maker.address,'--budget-wpol','0.0001000000000']);check('budget 1e-13 short aborts',err and 'budget' in err)
# --- on-chain: lottery order fills
toks['WETH'].functions.mint(taker,10**30).transact({'from':dep});w.eth.wait_for_transaction_receipt(toks['WETH'].functions.approve(V.address,2**255).transact({'from':taker}))
x=o['WETH'];od=x['order'];tup=tuple(od[k] for k in ['maker','sellToken','buyToken','sellAmount','buyAmount','expiry','salt'])
rc=w.eth.wait_for_transaction_receipt(V.functions.fillOrder(tup,x['signature'],od['sellAmount']).transact({'from':taker}))
check('lottery order fills on-chain (digest+sig OK)',rc.status==1 and toks['WETH'].functions.balanceOf(maker.address).call()==od['buyAmount'])

# ================= v2.3: BELOW-MARKET cap (default 0.5 of min(live, snapshot))
r,dc,err,_=run(ALL,['--allow-unchecked']);oc=orders(dc);jc=json.load(open(dc+'/nfsw_polygon_orders.json'))
check('cap: EVERY default lottery bid is <= 0.5x live market (none above market)',all(x['bid_vs_market_x']<=0.5+1e-9 for x in oc.values()))
check('cap: THIN (rule price 10x market) is capped, and buyAmount == ceil(sell*rate/0.5)',oc['THIN']['capped'] is True and oc['THIN']['order']['buyAmount']==-(-(10**14*fx['THIN'][2])//(fx['THIN'][1]*10**18)*2))
check('cap: WETH (already far below market) is NOT capped and keeps the 1 wPOL/token amount',oc['WETH']['capped'] is False and oc['WETH']['order']['buyAmount']==10**14)
check('cap: risk summary shows zero above-market and counts capped',jc['risk']['above_market']==0 and jc['risk']['capped_to_below_market']>=1)
r,dl,err,_=run('LOWSNAP',['--allow-unchecked']);ol=orders(dl)
check('cap reference = LOWER of live/snapshot: stale-low snapshot makes the cap stricter (<=0.25x live)',ol['LOWSNAP']['bid_vs_market_x']<=0.25+1e-9 and ol['LOWSNAP']['bid_vs_ref_x']<=0.5+1e-9)
r,dz,err,_=run('THIN',['--allow-unchecked','--max-bid-ratio','0']);check('--max-bid-ratio 0 restores uncapped (THIN back above market)',orders(dz)['THIN']['bid_vs_market_x']>1)
# ================= v2.3: FULL QUOTA + overlap
fund(10**18,1333*10**15)  # exact-allowance policy                                     # wallet now >= 1.333 wPOL, allowance 3
r,df,err,lg=run('WETH,DAI,TRI',['--allow-unchecked','--full-quota']);of=orders(df);jf=json.load(open(df+'/nfsw_polygon_orders.json'))
check('full-quota: every order sells 1.333 wPOL (incl. trillion token)',all(x['order']['sellAmount']==1333*10**15 for x in of.values()))
check('full-quota: WETH 1.333 wPOL -> 1.333 WETH (your picture)',of['WETH']['order']['buyAmount']==1333*10**15)
check('full-quota: trillion token 1.333 wPOL -> 1.333T tokens (your POLYDOGE picture)',of['TRI']['order']['buyAmount']==1333*10**27)
check('full-quota: overlap on, notional > wallet is allowed and reported',jf['overlap'] is True and jf['total_wpol']>1.333 and 'OVERLAP' in lg)
r,dn,err,_=run('WETH,DAI,TRI',['--allow-unchecked','--bid-wpol','1.333','--trillion-bid-wpol','1.333','--budget-wpol','5']);check('same sizes WITHOUT --overlap abort on the summed total',err is not None and 'total exceeds' in err)
r,dn,err,_=run('WETH',['--allow-unchecked','--full-quota','--budget-wpol','1']);check('overlap still enforces the single-order budget',err is not None and 'largest order exceeds --budget-wpol' in err)
# on-chain: overlapping full-quota orders cannot spend more than the wallet
toks['DAI'].functions.mint(taker,10**30).transact({'from':dep});w.eth.wait_for_transaction_receipt(toks['DAI'].functions.approve(V.address,2**255).transact({'from':taker}))
def mkt(x): od=x['order'];return tuple(od[k] for k in ['maker','sellToken','buyToken','sellAmount','buyAmount','expiry','salt'])
have=wpol.functions.balanceOf(maker.address).call();w.eth.wait_for_transaction_receipt(wpol.functions.transfer(dep,have-1333*10**15-5*10**14).transact({'from':maker.address}))   # leave 1.3335 wPOL: fits ONE order, not two
r1=w.eth.wait_for_transaction_receipt(V.functions.fillOrder(mkt(of['WETH']),of['WETH']['signature'],of['WETH']['order']['sellAmount']).transact({'from':taker}))
try: V.functions.fillOrder(mkt(of['DAI']),of['DAI']['signature'],of['DAI']['order']['sellAmount']).call({'from':taker});second=True
except Exception: second=False
check('on-chain: first full-quota order fills; second overlapping order REVERTS (wallet exhausted)',r1.status==1 and second is False)
check('on-chain: maker spent exactly 1.333 wPOL, never more than the wallet held',wpol.functions.balanceOf(maker.address).call()==5*10**14)
fund(10**18,1333*10**15)  # exact-allowance policy
# ================= v2.3: supply tiers
r,dg,err,_=run('THIN,UNVX,TRI',['--allow-unchecked','--max-bid-ratio','0']);og=orders(dg)
check('supply tiers recorded: <=10B unit, 10B..1T gap, >=1T trillion',og['THIN']['supply_tier']=='unit' and og['UNVX']['supply_tier']=='gap' and og['TRI']['supply_tier']=='trillion')
check('gap tier defaults to the 10% rule (v2.6): supply 5e10 => 5e9 tokens/wPOL, 1e-4 wPOL -> 5e5 tokens',og['UNVX']['order']['buyAmount']==5*10**5*10**18)
r,dg2,err,_=run('THIN,UNVX',['--allow-unchecked','--gap-policy','skip','--max-bid-ratio','0']);og2=orders(dg2);sk={x['symbol']:x['reason'] for x in json.load(open(dg2+'/nfsw_polygon_orders.json'))['skipped']}
check('--gap-policy skip skips only the 1B..1T token',('UNVX' not in og2) and 'THIN' in og2 and 'gap' in sk['UNVX'])
r,dp,err,_=run('TRI',['--allow-unchecked','--max-bid-ratio','0','--trillion-rule','supply-pct','--trillion-pct','0.01']);op=orders(dp)
check('supply-pct: 1 wPOL buys 1% of 1e13 supply = 1e11 tokens -> 1e-13 wPOL buys 0.01 token',op['TRI']['order']['buyAmount']==10**16)
r,dp2,err,_=run('TRI',['--allow-unchecked','--max-bid-ratio','0','--trillion-rule','supply-pct']);op2=orders(dp2)
check('supply-pct default 10% of 1e13 = 1e12 tokens/wPOL (equals the fixed 1T rule here)',op2['TRI']['order']['buyAmount']==10**17)
du=fixture();cj=json.load(open(du+'/nfsw_polygon_classified.json'))
for c in cj:
    if c['symbol']=='TRI': c['supply']=None
json.dump(cj,open(du+'/nfsw_polygon_classified.json','w'))
r,_,err,_=run('TRI',['--allow-unchecked','--max-bid-ratio','0','--trillion-rule','supply-pct'],du);skd=json.load(open(du+'/nfsw_polygon_orders.json'))['skipped'] if os.path.exists(du+'/nfsw_polygon_orders.json') else None
check('supply-pct with unknown supply: skipped, never guessed',(err is not None and 'every token skipped' in err) or (skd and 'supply unknown' in skd[0]['reason']))
r,du2,err,_=run('TRI',['--allow-unchecked','--max-bid-ratio','0','--trillion-rule','supply-pct','--supply','TRI=1e13'],du);check('--supply SYM=N override supplies it',orders(du2)['TRI']['order']['buyAmount']==10**17 if os.path.exists(du+'/nfsw_polygon_orders.json') else False)
# ================= v2.4: DEFAULT RULE = 1 wPOL buys 10% of total supply (trillion tier), price <= 0.5x market
r,d4,err,_=run('TRI',['--allow-unchecked','--supply','TRI=1e14','--bid-wpol','0.5','--trillion-bid-wpol','0.5']);o4=orders(d4)['TRI']
check('v2.4 default: no rule flag -> supply-pct 10%: supply 1e14 => 1e13 tokens/wPOL, 0.5 wPOL -> 5T',o4['order']['buyAmount']==5*10**12*10**18 and json.load(open(d4+'/nfsw_polygon_orders.json'))['trillion_rule']=='supply-pct')
check('v2.4 default: trillion bid is far below market (<= 0.5x) and not capped',o4['bid_vs_market_x']<=0.5 and o4['capped'] is False)
r,d5,err,_=run('TRI',['--allow-unchecked','--supply','TRI=1e12','--trillion-pct','0.0000001']);o5=orders(d5)['TRI']
check('v2.4: if 10% rule would price ABOVE market the cap raises tokens demanded (never fewer) -> <= 0.5x',o5['capped'] is True and o5['bid_vs_market_x']<=0.5+1e-9)
r,d6,err,_=run('TRI',['--allow-unchecked','--supply','TRI=1e14','--trillion-rule','fixed']);o6=orders(d6)['TRI']
check('v2.4: --trillion-rule fixed still gives the old 1T/wPOL (1e-13 wPOL -> 0.1 token)',o6['order']['buyAmount']==10**17)
ls=bm.load_supplies(tempfile.mkdtemp())
check('v2.4: POLYDOGE fallback supply 855,053,366,995,362 present; classifier/--supply override it',ls['POLYDOGE']==855_053_366_995_362 and bm.load_supplies(tempfile.mkdtemp(),['POLYDOGE=1e12'])['POLYDOGE']==10**12)
check('v2.4: POLYDOGE 10% of fallback supply = 85,505,336,699,536 tokens per wPOL',int(F(1)/(F('0.1')*ls['POLYDOGE'])**-1)==85_505_336_699_536)
check('v2.7: version string says 2.7',bm.VERSION.startswith('nfsw_polygon_bid_maker 2.7'))
st_=bm.supply_tier
check('v2.5: unit tier up to 10B inclusive; 10B+1 is gap; 1T set is trillion',st_('X',set(),F(5*10**9))=='unit' and st_('X',set(),F(10**10))=='unit' and st_('X',set(),F(10**10+1))=='gap' and st_('X',{'X'},F(10**13))=='trillion')
r,d7,err,_=run('UNVX',['--allow-unchecked','--supply','UNVX=8e9']);o7=orders(d7)['UNVX']
check('v2.5: 8B-supply token = 1 wPOL per token (0.0001 wPOL -> 0.0001 token) and bid <= 0.5x market',o7['supply_tier']=='unit' and o7['order']['buyAmount']==10**14 and o7['bid_vs_market_x']<=0.5+1e-9)
r,d8,err,_=run('UNVX',['--allow-unchecked','--supply','UNVX=8e9','--unit-max-supply','1e9']);check('v2.5: --unit-max-supply 1e9 restores the old 1B boundary',orders(d8)['UNVX']['supply_tier']=='gap')
# --- sell_tier labels
st=bm.sell_tier
check('sell_tier: verified needs pair test ok',st({'sell_check':None,'checked_by':'nfsw_polygon_token_safety 2.2','transfer_pair_sim':'ok','sellable':True})=='verified')
check('sell_tier: pair REVERT is NOT verified',st({'checked_by':'nfsw_polygon_token_safety 2.1','transfer_pair_sim':'REVERT: x','sellable':True})!='verified')
check('sell_tier: user_override -> override',st({'user_override':'x','sellable':True})=='override')
check('sell_tier: pair-origin note -> legacy',st({'note':'added; transfer sim from pair ok','sellable':True})=='legacy-pair-origin')

# ================= token_safety: holder discovery + batch merge
good=D('MockERC20');gp=D('MockPair',wpol.address,good.address,10**22,10**22);good.functions.mint(taker,10**20).transact({'from':dep})
good.functions.mint(gp.address,10**21).transact({'from':dep})     # pair also holds tokens, must be skipped as a holder
h,note=ts.find_holder('x',good.address,gp.address);check('find_holder returns the EOA holder, not the pair',h==taker)
w.eth.wait_for_transaction_receipt(good.functions.transfer(holder2,10**19).transact({'from':taker}))
res=ts.check('x',good.address,h,gp.address);check('healthy token with holder+pair: sell_check verified',res['sell_check']=='verified' and res['sellable_sim'] is True)
nol=D('MockERC20');h2,note2=ts.find_holder('x',nol.address,None);check('no Transfer logs -> (None, note), never a fake holder',h2 is None)
res=ts.check('x',nol.address,ts.DEFAULT_HOLDER,None);check('no holder balance: sellable None / unverified (never True)',res['sellable_sim'] is None and res['sell_check']=='unverified')
hpair=D('MockPair',wpol.address,wpol.address,1,1);hp=D('MockHoney',hpair.address);hp.functions.mint(taker,10**20).transact({'from':dep})
hh,_=ts.find_holder('x',hp.address,hpair.address);res=ts.check('x',hp.address,hh,hpair.address)
check('sell-blocked honeypot with real holder -> failed/False',res['sell_check']=='failed' and res['sellable_sim'] is False)
# batch merge
d6=tempfile.mkdtemp()
json.dump({'OKT':{'address':good.address.lower(),'decimals':18},'HPT':{'address':hp.address.lower(),'decimals':18},'NOH':{'address':nol.address.lower(),'decimals':18},'OVR':{'address':hp.address.lower(),'decimals':18}},open(d6+'/nfsw_polygon_shortlist.json','w'))
json.dump({'OKT':{'pair':gp.address.lower()},'HPT':{'pair':hpair.address.lower()},'NOH':{'pair':gp.address.lower()},'OVR':{'pair':hpair.address.lower()}},open(d6+'/nfsw_polygon_v2_pools.json','w'))
store={'HPT':{'sellable':True,'sell_quote_wpol':1.5},'NOH':{'sellable':True,'note':'legacy'},'OVR':{'sellable':True,'user_override':'human said ok'}}
json.dump(store,open(d6+'/s.json','w'));ts.HERE=d6
quiet(lambda:ts._batch('x',['OKT','HPT','NOH','OVR'],ts.DEFAULT_HOLDER,d6+'/s.json',True));S=json.load(open(d6+'/s.json'))
check('batch: verified token -> sellable True + sell_check verified',S['OKT']['sellable'] is True and S['OKT']['sell_check']=='verified')
check('batch: real failure DOWNGRADES existing True and keeps other keys',S['HPT']['sellable'] is False and S['HPT']['sell_quote_wpol']==1.5)
check('batch: untestable never downgrades legacy True, records unverified',S['NOH']['sellable'] is True and S['NOH']['sell_check']=='unverified' and S['NOH']['note']=='legacy')
check('batch: human override label survives a failing test',S['OVR']['sell_check']=='override' and S['OVR']['sellable'] is False)

# ================= scanner
fac=D('MockFactory');sp.FACTORY=fac.address;sp.WPOL=wpol.address.lower()
def mk_pool(tok,rw_units): 
    p=D('MockPair',wpol.address,tok.address,rw_units*10**18,10**21);fac.functions.set(wpol.address,tok.address,p.address).transact({'from':dep});return p
sc={n:D('MockERC20') for n in ['A','B','C','D','E1','E2']}
mk_pool(sc['A'],5000);mk_pool(sc['C'],5);mk_pool(sc['D'],900);mk_pool(sc['E1'],500);mk_pool(sc['E2'],700)
d7=tempfile.mkdtemp()
vt=[{'symbol':n if not n.startswith('E') else 'DUP','address':t.address,'decimals':18} for n,t in sc.items()]
vt.append({'symbol':'WETH','address':Web3.to_checksum_address('0x'+'11'*20),'decimals':18})       # CURRENT symbol -> excluded
json.dump(vt,open(d7+'/nfsw_polygon_verified_tokens.json','w'))
FAIL_ONCE['addr']=sc['D'].address
rc,out=quiet(lambda:sp.main(['--data-dir',d7]));st=json.load(open(d7+'/nfsw_polygon_pool_scan_state.json'))
check('scanner: RPC failure is UNRESOLVED, not "no pool", and not marked done',sc['D'].address.lower() not in st['done'] and 'UNRESOLVED D' in out and rc==2)
check('scanner: genuine no-pool (B) and thin pool (C) ARE marked done, not found',sc['B'].address.lower() in st['done'] and sc['C'].address.lower() in st['done'])
res1=json.load(open(d7+'/nfsw_polygon_pool_scan.json'));syms=[x['symbol'] for x in res1]
check('scanner: CURRENT-symbol token excluded',all(x['address'].lower()!='0x'+'11'*20 for x in res1))
check('scanner: duplicate symbols disambiguated, both kept',sum(1 for s in syms if s=='DUP')==1 and sum(1 for s in syms if s.startswith('DUP-'))==1)
rc,out=quiet(lambda:sp.main(['--data-dir',d7]));res2=json.load(open(d7+'/nfsw_polygon_pool_scan.json'))
check('scanner: re-run resumes and picks up the previously failed token (D, 900 wPOL)',rc==0 and any(x['address']==sc['D'].address for x in res2))
check('scanner: record shape (pair, wpol_reserve, token_reserve raw, decimals)',all({'pair','wpol_reserve','token_reserve','decimals'}<=set(x) for x in res2) and res2[0]['wpol_reserve']>=100)

# ================= classifier
usdc=D('MockERC20');pa=D('MockPair',usdc.address,wpol.address,600*10**6,10000*10**18);pb=D('MockPair',wpol.address,usdc.address,10000*10**18,600*10**6)
cl.USDC_E=usdc.address.lower()
cl.USDC_E_PAIR=pa.address;px=cl.wpol_usd();check('wPOL/USD correct when USDC is token0 (0.06)',abs(px-0.06)<1e-9)
cl.USDC_E_PAIR=pb.address;px=cl.wpol_usd();check('wPOL/USD correct when USDC is token1 (v2.1 inverted this)',abs(px-0.06)<1e-9)
bad_pair=D('MockPair',usdc.address,wpol.address,10**30,1);cl.USDC_E_PAIR=bad_pair.address
try: cl.wpol_usd();check('absurd wPOL/USD aborts',False)
except SystemExit: check('absurd wPOL/USD aborts (sanity range)',True)
cl.ts.rpc=rpcshim;sp.RPCS[0]='x'
t1=D('MockERC20');p1=D('MockPair',wpol.address,t1.address,2000*10**18,4000*10**18);t1.functions.mint(taker,5*10**12*10**18).transact({'from':dep})
rec=cl.classify({'symbol':'T1','address':t1.address,'decimals':18,'pair':p1.address,'wpol_reserve':2000.0,'token_reserve':4000*10**18},0.06)
check('classify: price_usd = price_wpol * 0.06 (0.5 wPOL/token -> $0.03)',abs(rec['price_wpol']-0.5)<1e-12 and abs(rec['price_usd']-0.03)<1e-12)
check('classify: supply from chain, >=1T -> trillion',rec['treatment']=='trillion' and rec['supply']>=1e12)
check('classify: healthy holder->pair path -> verified / sellable_sim True',rec['sell_check']=='verified' and rec['sellable_sim'] is True)
t2=D('MockERC20');p2=D('MockPair',wpol.address,t2.address,2000*10**18,4000*10**18)
rec=cl.classify({'symbol':'T2','address':t2.address,'decimals':18,'pair':p2.address,'wpol_reserve':2000.0,'token_reserve':4000*10**18},0.06)
check('classify: no holder -> unverified / None (never True); supply 0 -> 1:1',rec['sell_check']=='unverified' and rec['sellable_sim'] is None and rec['treatment']=='1:1')
rec=cl.classify({'symbol':'T3','address':hp.address,'decimals':18,'pair':hpair.address,'wpol_reserve':1.0,'token_reserve':1},0.06)
check('classify: sell-blocked token -> failed / False',rec['sell_check']=='failed' and rec['sellable_sim'] is False)
rec=cl.classify({'symbol':'T4','address':Account.create().address,'decimals':18,'pair':p2.address,'wpol_reserve':1.0,'token_reserve':10**18},0.06)
check('classify: supply unreadable -> treatment "unknown", NOT silently 1:1',rec['supply'] is None and rec['treatment']=='unknown')

# ================= v2.6: 10B..1T tier follows the 10% rule
r,dq,err,_=run('UNVX',['--allow-unchecked','--gap-policy','unit','--max-bid-ratio','0']);check('v2.6: --gap-policy unit restores 1 wPOL = 1 token for 10B..1T',orders(dq)['UNVX']['order']['buyAmount']==10**14)
r,dq2,err,_=run('UNVX',['--allow-unchecked','--supply','UNVX=5e10','--trillion-pct','0.01','--max-bid-ratio','0']);check('v2.6: gap tier honours --trillion-pct (1% of 5e10 = 5e8/wPOL)',orders(dq2)['UNVX']['order']['buyAmount']==5*10**4*10**18)
fund(10**18,1333*10**15)  # exact-allowance policy
r,dq3,err,_=run('UNVX',['--allow-unchecked','--full-quota']);oq=orders(dq3)['UNVX'];check('v2.6: full-quota gap token 1.333 wPOL -> 13.3% of supply, still <= 0.5x market',oq['order']['buyAmount']==F(1333,1000)*F(5*10**10,10)*10**18 and oq['bid_vs_market_x']<=0.5)
# ================= v2.7: unknown supply is read ON-CHAIN (no silent unit guess)
toks['DEV'].functions.mint(dep,5*10**10*10**18).transact({'from':dep})        # DEV: not in classified file, real totalSupply 5e10
fund(10**18,1333*10**15)  # exact-allowance policy
r,dv,err,_=run('DEV',['--allow-unchecked','--max-bid-ratio','0']);ov=orders(dv)['DEV']
check('v2.7: supply missing from files -> read on-chain (5e10) -> tier gap, 10% rule (5e9/wPOL: 1e-4 wPOL -> 5e5 tokens)',ov['supply_source']=='onchain' and ov['supply_tier']=='gap' and ov['order']['buyAmount']==5*10**5*10**18)
_ru=bm.read_uint
def _bad(url,to,sig,*w):
    if sig=='totalSupply()': raise RuntimeError('boom')
    return _ru(url,to,sig,*w)
bm.read_uint=_bad
r,du1,err,_=run('DEV',['--allow-unchecked','--max-bid-ratio','0']);ou=orders(du1)['DEV'];ju=json.load(open(du1+'/nfsw_polygon_orders.json'))
check('v2.7: unreadable supply -> unit fallback, flagged "unknown" and counted in risk',ou['supply_source']=='unknown' and ou['supply_tier']=='unit' and ju['risk']['supply_unknown']==1)
r,du2_,err,_=run('DEV',['--allow-unchecked','--unknown-supply','skip']);check('v2.7: --unknown-supply skip drops it',err is not None and 'every token skipped' in err)
bm.read_uint=_ru
print(f'\n{ok} passed, {bad} failed');sys.exit(1 if bad else 0)

