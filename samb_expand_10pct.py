#!/usr/bin/env python3
"""zync.muse sniper expansion: golden rules — sellable verified (holder->pair+fresh),
bid <=0.5x market, buy = 10% total supply, 0.0001 wPOL/bid, never skip silently.
Scan default; --sign signs qualifying gasless EIP-712 (zync approved) and merges
into signed-orders file. No new approve/wrap; allowance must stay exact 1.333."""
import json, os, re, sys, time, urllib.request, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eth_utils import keccak, to_checksum_address as cs
from eth_abi import encode as abi_encode
RPC="https://rpc-mainnet.matic.quiknode.pro"
WPOL=cs("0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"); CONTRACT=cs("0x8e87343D8858acCC11DD15C2f99e7cfDF9831F34")
MAKER=cs("0xE4C6F36E94c41d9DE389f9421B59fcD0FB2cF83B")
DEAD=cs("0x000000000000000000000000000000000000dEaD"); FRESH=cs("0x00000000000000000000000000000000c0ffee01"); THIRD=cs("0x00000000000000000000000000000000c0ffee02")
TT="0x"+keccak(text="Transfer(address,address,uint256)").hex()
def sel(s): return "0x"+keccak(text=s)[:4].hex()
def enc(t,v): return abi_encode(t,v).hex()
def batch(calls):
    out=[None]*len(calls); pending=list(range(len(calls)))
    for attempt in range(4):
        if not pending: break
        retry=[]
        for start in range(0,len(pending),10):
            idxs=pending[start:start+10]
            try:
                body=json.dumps([{"jsonrpc":"2.0","id":i,"method":calls[i][0],"params":calls[i][1]} for i in idxs]).encode()
                req=urllib.request.Request(RPC,body,{"Content-Type":"application/json","User-Agent":"samb-expand/3"})
                with urllib.request.urlopen(req,timeout=60) as r: j=json.load(r)
                if isinstance(j,dict): j=[j]
                got=set()
                for item in j:
                    i=item.get("id"); got.add(i)
                    if "error" in item:
                        err=json.dumps(item["error"])[:200]
                        if "-32007" in err or "request limit" in err: retry.append(i)
                        else: out[i]=(False,err)
                    else: out[i]=(True,item.get("result"))
                for i in idxs:
                    if i not in got: retry.append(i)
            except Exception: retry.extend(idxs)
            time.sleep(1.1)
        pending=retry
        if pending: print(f"  retry {len(pending)} (attempt {attempt+1})",flush=True); time.sleep(2)
    for i in pending: out[i]=(False,"rate limit/rpc failure after retries")
    return out
def callp(to,data,frm=None):
    tx={"to":to,"data":data}
    if frm: tx["from"]=frm
    return ("eth_call",[tx,"latest"])

def main():
    base=os.path.dirname(os.path.abspath(__file__))
    sell=json.load(open(f"{base}/nfsw_polygon_sellability.json")); short=json.load(open(f"{base}/nfsw_polygon_shortlist.json")); pools=json.load(open(f"{base}/nfsw_polygon_v2_pools.json"))
    signed=json.load(open(os.path.expanduser("~/workspace/secrets/samb-maker/signed-orders-2026-12-08.json")))
    existing={o["symbol"] for o in signed["orders"]}; syms=[s for s in sell if s not in existing]
    head=int(batch([("eth_blockNumber",[])])[0][1],16); print("head",head,"scan",len(syms),"existing",len(existing),flush=True)
    calls=[]
    for s in syms:
        tok=cs(short[s]["address"]); pair=cs(pools[s]["pair"])
        calls+=[callp(pair,sel("token0()")),callp(pair,sel("token1()")),callp(pair,sel("getReserves()")),callp(tok,sel("totalSupply()")),callp(tok,sel("paused()"))]
    res=batch(calls); R={}
    for i,s in enumerate(syms):
        tok=cs(short[s]["address"]); pair=cs(pools[s]["pair"]); dec=short[s].get("decimals") or 18
        r={"symbol":s,"token":tok,"pair":pair,"decimals":dec}
        t0,t1,resv,sup,paused=res[i*5:(i+1)*5]
        if not(t0[0] and t1[0] and resv[0]):
            r.update(qualify=False,reason="pair read failed"); R[s]=r; continue
        a0=cs("0x"+t0[1][-40:]); a1=cs("0x"+t1[1][-40:]); b=bytes.fromhex(resv[1][2:])
        r0=int.from_bytes(b[:32],"big"); r1=int.from_bytes(b[32:64],"big")
        if {a0,a1}!={WPOL,tok}: r.update(qualify=False,reason="pair tokens mismatch"); R[s]=r; continue
        r_w,r_t=(r0,r1) if a0==WPOL else (r1,r0); r["pool_wpol"]=r_w/1e18
        if r_w<10**18: r.update(qualify=False,reason=f"pool too thin {r_w/1e18:.4f} wPOL"); R[s]=r; continue
        if r_t<=0: r.update(qualify=False,reason="zero token reserve"); R[s]=r; continue
        if not sup[0]: r.update(qualify=False,reason="totalSupply unreadable"); R[s]=r; continue
        supply_raw=int(sup[1],16); buy_raw=supply_raw//10
        if supply_raw<=0 or buy_raw<=0: r.update(qualify=False,reason="supply/10% rounds to 0"); R[s]=r; continue
        r["supply_whole"]=supply_raw/10**dec; r["buy_raw"]=str(buy_raw); r["buy_human"]=buy_raw/10**dec
        market=(r_w/1e18)/(r_t/10**dec); bid=0.0001/(buy_raw/10**dec)
        r["market_wpol_per_token"]=market; r["bid_vs_market_x"]=bid/market if market>0 else None
        r["paused"]=bool(int(paused[1],16)) if paused[0] and paused[1] not in ("0x",None) else "n/a"
        if r["paused"] is True: r.update(qualify=False,reason="paused()==true"); R[s]=r; continue
        if not(r["bid_vs_market_x"] is not None and r["bid_vs_market_x"]<=0.5):
            r.update(qualify=False,reason=f"bid {r['bid_vs_market_x']:.3g}x market >0.5x"); R[s]=r; continue
        R[s]=r
    pending=[s for s in syms if "qualify" not in R[s]]; print("phase1 pending",len(pending),flush=True)
    holders={}; seen={s:set() for s in pending}; hi=head; ranges=[]
    for span,count in [(10000,8),(50000,4)]:
        for _ in range(count):
            lo=max(0,hi-span+1); ranges.append((lo,hi)); hi=lo-1
    state_path=os.path.expanduser("~/workspace/secrets/samb-maker/expand-state.json")
    for lo,hi_ in ranges:
        todo=[s for s in pending if s not in holders]
        if not todo: break
        res=batch([("eth_getLogs",[{"address":R[s]["token"],"fromBlock":hex(lo),"toBlock":hex(hi_),"topics":[TT]}]) for s in todo])
        bal_calls=[]; bal_meta=[]
        for s,(ok,logs) in zip(todo,res):
            if not ok: continue
            skip={x.lower() for x in (DEAD,"0x0000000000000000000000000000000000000000",R[s]["token"],R[s]["pair"])}
            new=[]
            for lg in reversed(logs or []):
                if len(lg.get("topics",[]))<3: continue
                a=cs("0x"+lg["topics"][2][-40:])
                if a.lower() in skip or a in seen[s]: continue
                seen[s].add(a); new.append(a)
            for a in new[:8]:
                bal_calls.append(callp(R[s]["token"],sel("balanceOf(address)")+enc(["address"],[a]))); bal_meta.append((s,a))
        if bal_calls:
            for (s,a),(ok,v) in zip(bal_meta,batch(bal_calls)):
                if s not in holders and ok and v not in ("0x",None) and int(v,16)>0:
                    holders[s]=a; R[s]["holder"]=a; R[s]["holder_balance_raw"]=str(int(v,16)); R[s]["holder_note"]=f"Transfer logs {lo}-{hi_}"
        print(f"logs {lo}-{hi_}: holders {len(holders)}/{len(pending)}",flush=True)
        json.dump({"R":R,"holders":holders},open(state_path,"w")); os.chmod(state_path,0o600)
    for s in pending:
        if s not in holders: R[s].update(qualify=False,reason="sellability unverified: no holder found in scanned Transfer logs (~280k blocks)")
    todo=[s for s in pending if s in holders]; calls=[]
    for s in todo:
        tok=R[s]["token"]; h=holders[s]
        calls+=[callp(tok,sel("transfer(address,uint256)")+enc(["address","uint256"],[R[s]["pair"],1]),frm=h),
                callp(tok,sel("transfer(address,uint256)")+enc(["address","uint256"],[FRESH,1]),frm=h),
                callp(tok,sel("transfer(address,uint256)")+enc(["address","uint256"],[DEAD,1]),frm=h),
                callp(tok,sel("transferFrom(address,address,uint256)")+enc(["address","address","uint256"],[h,DEAD,1]),frm=THIRD),
                callp(tok,sel("isBlacklisted(address)")+enc(["address"],[h])),
                callp(tok,sel("blacklisted(address)")+enc(["address"],[h]))]
    res=batch(calls)
    def sim(x):
        ok,v=x
        if not ok: return "REVERT: "+v[:130]
        return "ok" if v in ("0x","0x0") or int(v,16)==1 else "returned-false"
    for i,s in enumerate(todo):
        ps,fs,ds,tf,bl1,bl2=[res[i*6+j] for j in range(6)]
        R[s]["transfer_pair_sim"]=sim(ps); R[s]["transfer_fresh_sim"]=sim(fs); R[s]["transfer_dead_sim"]=sim(ds)
        R[s]["transferFrom_sim"]="ok (unexpected success)" if tf[0] else ("ok (allowance revert)" if "allowance" in tf[1].lower() else "generic revert: "+tf[1][:90])
        bl=any(x[0] and x[1] not in ("0x",None) and int(x[1],16) for x in (bl1,bl2)); R[s]["blacklist_flag"]=bl
        if bl: R[s].update(qualify=False,reason="blacklist probe true for holder")
        elif R[s]["transfer_pair_sim"]!="ok": R[s].update(qualify=False,reason="holder->pair transfer sim failed: "+R[s]["transfer_pair_sim"][:100])
        elif R[s]["transfer_fresh_sim"]!="ok": R[s].update(qualify=False,reason="holder->fresh transfer sim failed: "+R[s]["transfer_fresh_sim"][:100])
        else: R[s].update(qualify=True,reason="sellable verified (holder->pair+fresh ok, not paused), bid <=0.5x market, 10% supply")
    results=[R[s] for s in syms]
    scan_path=os.path.expanduser("~/workspace/secrets/samb-maker/expand-scan.json")
    json.dump({"head":head,"existing":sorted(existing),"results":results},open(scan_path,"w"),indent=1); os.chmod(scan_path,0o600)
    q=[r for r in results if r.get("qualify")]
    print(f"QUALIFY {len(q)}: {[r['symbol'] for r in q]}",flush=True)
    for r in results: print(r["symbol"],"QUALIFY" if r.get("qualify") else "skip",r.get("reason","")[:120],flush=True)
    if "--sign" in sys.argv: sign(q,results,signed)
def sign(qual,results,existing):
    import nfsw_polygon_bid_maker as bm
    from eth_account import Account
    assert qual
    txt=open(os.path.expanduser("~/workspace/secrets/flop-testnet-wallet/flop-testnet-backup.txt")).read()
    m=re.search(r"EVM \(Ethereum[^\n]*\n\s*Address:\s*(0x[0-9a-fA-F]{40})\s*\n\s*Private key hex:\s*(0x[0-9a-fA-F]{64})",txt); assert m and cs(m.group(1))==MAKER
    acct=Account.from_key(m.group(2)); assert cs(acct.address)==MAKER
    res=batch([callp(WPOL,sel("balanceOf(address)")+enc(["address"],[MAKER])),callp(WPOL,sel("allowance(address,address)")+enc(["address","address"],[MAKER,CONTRACT]))])
    bal=int(res[0][1],16); alw=int(res[1][1],16); print(f"wPOL {bal/1e18} allowance {alw/1e18}",flush=True)
    assert alw==int(1.333*10**18), "allowance changed - STOP"
    existing_total=sum(o["order"]["sellAmount"] for o in existing["orders"]); sell_each=10**14; total_new=sell_each*len(qual)
    assert existing_total+total_new<=alw and existing_total+total_new<=bal
    now=int(time.time()); expiry=now+86400; base_salt=(time.time_ns()//1000)*1000; orders=[]
    for i,r in enumerate(qual):
        assert r["bid_vs_market_x"]<=0.5
        order={"maker":MAKER,"sellToken":WPOL,"buyToken":cs(r["token"]),"sellAmount":sell_each,"buyAmount":int(r["buy_raw"]),"expiry":expiry,"salt":base_salt+i}
        sig=bm.sign_order(acct,order,137,CONTRACT); dg=bm.order_digest(order,137,CONTRACT)
        assert bm.recover(dg,sig)==MAKER
        orders.append({"symbol":r["symbol"],"order":order,"buy_amount_human":r["buy_human"],"expiry":expiry,"pricing":"lottery-10pct-supply","bid_vs_market_x":r["bid_vs_market_x"],"market_wpol_per_token":r["market_wpol_per_token"],"supply_whole":r["supply_whole"],"supply_pct":0.1,"pool_wpol":r["pool_wpol"],"pair":r["pair"],"sell_check":"verified-holder-pair-fresh","holder":r.get("holder"),"transfer_pair_sim":r.get("transfer_pair_sim"),"transfer_fresh_sim":r.get("transfer_fresh_sim"),"paused":r.get("paused"),"blacklist_flag":r.get("blacklist_flag"),"transferFrom_sim":r.get("transferFrom_sim"),"fee_on_transfer":"NOT-TESTED","order_str":{k:str(v) for k,v in order.items()},"signature":sig,"digest":"0x"+dg.hex()})
    calls=[]
    for o in orders:
        args=abi_encode(["(address,address,address,uint256,uint256,uint256,uint256)"],[tuple(o["order"][k] for k,_ in bm.ORDER_FIELDS)]).hex()
        calls.append(callp(CONTRACT,sel("digest((address,address,address,uint256,uint256,uint256,uint256))")+args))
    for o,(ok,v) in zip(orders,batch(calls)): assert ok and v.lower()==o["digest"].lower(), o["symbol"]
    print(f"digest+recovery verified {len(orders)}/{len(orders)} expiry {expiry}",flush=True)
    out={"generated_at":now,"contract":CONTRACT,"chain_id":137,"maker":MAKER,"pricing":"lottery-10pct-supply-expanded","bid_wpol_each":0.0001,"total_wpol":total_new/1e18,"max_bid_ratio":0.5,"ttl":86400,"generator":"zync.muse sniper expansion golden rules 2026-12-08","orders":orders,"skipped":[{"symbol":r["symbol"],"reason":r["reason"]} for r in results if not r.get("qualify")]}
    path=os.path.expanduser("~/workspace/secrets/samb-maker/signed-orders-expanded-2026-12-08.json")
    json.dump(out,open(path,"w"),indent=1); os.chmod(path,0o600)
    main_path=os.path.expanduser("~/workspace/secrets/samb-maker/signed-orders-2026-12-08.json")
    if not os.path.exists(main_path+".pre-expansion.bak"):
        shutil.copy2(main_path,main_path+".pre-expansion.bak"); os.chmod(main_path+".pre-expansion.bak",0o600)
    merged=dict(existing); merged["orders"]=existing["orders"]+orders; merged["total_wpol"]=(existing_total+total_new)/1e18
    merged["expanded_at"]=now; merged["expansion"]={"added":len(orders),"symbols":[o["symbol"] for o in orders],"terms":"0.0001 wPOL -> 10% supply, <=0.5x market, sellable verified"}
    json.dump(merged,open(main_path,"w"),indent=1); os.chmod(main_path,0o600)
    print("SIGNED",len(orders),"merged",len(merged["orders"]),"committing",merged["total_wpol"],flush=True)
if __name__=="__main__": main()
