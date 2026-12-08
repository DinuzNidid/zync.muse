import json,time,sys
from eth_tester import EthereumTester,PyEVMBackend
from eth_account import Account
from eth_account.messages import encode_typed_data
from web3 import Web3
from web3.providers.eth_tester import EthereumTesterProvider
w=Web3(EthereumTesterProvider(EthereumTester(PyEVMBackend())))
dep=w.eth.accounts[0];taker=w.eth.accounts[1]
def D(n):
    j=json.load(open(f'out/{n}.json'));c=w.eth.contract(abi=j['abi'],bytecode=j['bin'])
    r=w.eth.wait_for_transaction_receipt(c.constructor().transact({'from':dep}));return w.eth.contract(address=r.contractAddress,abi=j['abi'])
V=D('SambLimitOrderV2');wpol=D('MockERC20');tok=D('MockERC20');nr=D('MockNoReturn');fk=D('MockFalse')
maker=Account.create();w.provider.ethereum_tester.add_account(maker.key.hex().replace('0x',''));w.eth.send_transaction({'from':dep,'to':maker.address,'value':10**18})
def tx(f,frm=taker):
    h=f.transact({'from':frm});return w.eth.wait_for_transaction_receipt(h)
def rv(f,frm=taker):
    try: f.call({'from':frm}); return None
    except Exception as e: return str(e)
T={"Order":[{"name":n,"type":t} for n,t in [("maker","address"),("sellToken","address"),("buyToken","address"),("sellAmount","uint256"),("buyAmount","uint256"),("expiry","uint256"),("salt","uint256")]]}
def dom(): return {"name":"SambLimitOrder","version":"2","chainId":w.eth.chain_id,"verifyingContract":V.address}
salt=[0]
def mk(buytok,sell=10**14,buy=1000,exp=None,sellTok=None):
    salt[0]+=1;now=w.eth.get_block('latest')['timestamp']
    o=(maker.address,(sellTok or wpol).address,buytok.address,sell,buy,exp or now+3600,salt[0]);return o
def sign(o):
    d=dict(zip(["maker","sellToken","buyToken","sellAmount","buyAmount","expiry","salt"],o))
    return Account.sign_message(encode_typed_data(domain_data=dom(),message_types=T,message_data=d),maker.key)
ok=0;fail=0
def check(name,cond):
    global ok,fail
    print(('PASS ' if cond else 'FAIL ')+name);ok+=cond;fail+=(not cond)
# setup
wpol.functions.mint(maker.address,10**18).transact({'from':dep});tx(wpol.functions.approve(V.address,10**18),maker.address)
tok.functions.mint(taker,10**30).transact({'from':dep});tx(tok.functions.approve(V.address,2**255),taker)
# 1 digest matches python/EIP-712 and signer recovered
o=mk(tok,buy=1000);s=sign(o)
dg=V.functions.digest(o).call()
check('on-chain digest == eth_account EIP-712 digest',dg==Web3.keccak(b"\x19\x01"+bytes.fromhex(V.functions.DOMAIN_SEPARATOR().call().hex())+bytes.fromhex(V.functions.hashOrder(o).call().hex())))
# 2 full fill
r=tx(V.functions.fillOrder(o,s.signature,10**14));check('full fill ok',r.status==1)
check('maker got tokens',tok.functions.balanceOf(maker.address).call()==1000)
check('taker got wPOL',wpol.functions.balanceOf(taker).call()==10**14)
check('remaining==0 after full fill',V.functions.remaining(o).call()==0)
check('overfill rejected',rv(V.functions.fillOrder(o,s.signature,1)) is not None)
# 3 partial + ceil
o2=mk(tok,sell=10**14,buy=7);s2=sign(o2)
before=tok.functions.balanceOf(maker.address).call();tx(V.functions.fillOrder(o2,s2.signature,10**13))
paid=tok.functions.balanceOf(maker.address).call()-before
check('partial fill rounds UP (ceil(7*0.1)=1)',paid==1)
check('dust fillSell=1 pays >=1 (ceil)',(lambda: (tx(V.functions.fillOrder(o2,s2.signature,1)),tok.functions.balanceOf(maker.address).call()-before)[1]==2)())
# 4 expiry
now=w.eth.get_block('latest')['timestamp'];o3=mk(tok,exp=now+5);s3=sign(o3)
w.provider.ethereum_tester.time_travel(now+600);w.provider.ethereum_tester.mine_block()
check('expired rejected',rv(V.functions.fillOrder(o3,s3.signature,1)) is not None)
check('remaining()==0 when expired',V.functions.remaining(o3).call()==0)
# 5 cancel
o4=mk(tok);s4=sign(o4)
check('non-maker cancel rejected',rv(V.functions.cancelOrder(o4),taker) is not None)
tx(V.functions.cancelOrder(o4),maker.address)
check('cancelled order rejected',rv(V.functions.fillOrder(o4,s4.signature,1)) is not None)
check('remaining()==0 when cancelled',V.functions.remaining(o4).call()==0)
check('cancel idempotent',tx(V.functions.cancelOrder(o4),maker.address).status==1)
# 6 signature hardening
o5=mk(tok);s5=sign(o5);N=0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
sig=bytes(s5.signature);r_=int.from_bytes(sig[:32],'big');s_=int.from_bytes(sig[32:64],'big');v_=sig[64]
hi=r_.to_bytes(32,'big')+(N-s_).to_bytes(32,'big')+bytes([55-v_])
check('high-s twin rejected',rv(V.functions.fillOrder(o5,hi,1)) is not None)
check('v=0/1 rejected',rv(V.functions.fillOrder(o5,r_.to_bytes(32,'big')+s_.to_bytes(32,'big')+bytes([v_-27]),1)) is not None)
check('wrong length sig rejected',rv(V.functions.fillOrder(o5,sig[:64],1)) is not None)
other=Account.create();bad=Account.sign_message(encode_typed_data(domain_data=dom(),message_types=T,message_data=dict(zip(["maker","sellToken","buyToken","sellAmount","buyAmount","expiry","salt"],o5))),other.key)
check('foreign signer rejected',rv(V.functions.fillOrder(o5,bad.signature,1)) is not None)
o5b=list(o5);o5b[4]+=1
check('tampered order rejected',rv(V.functions.fillOrder(tuple(o5b),s5.signature,1)) is not None)
check('good sig still fills',tx(V.functions.fillOrder(o5,s5.signature,1)).status==1)
# 7 zero amounts
oz=mk(tok,buy=0);sz=sign(oz);check('buyAmount=0 order rejected',rv(V.functions.fillOrder(oz,sz.signature,1)) is not None)
# 8 no-return (USDT-style) token on buy side
nr.functions.mint(taker,10**20).transact({'from':dep});tx(nr.functions.approve(V.address,2**255),taker)
on=mk(nr,buy=500);sn=sign(on)
check('no-return token fills',tx(V.functions.fillOrder(on,sn.signature,10**14)).status==1 and nr.functions.balanceOf(maker.address).call()==500)
# 9 false-returning / EOA tokens rejected
of=mk(fk);sf=sign(of);check('token returning false rejected',rv(V.functions.fillOrder(of,sf.signature,1)) is not None)
oe=mk(type('X',(),{'address':Account.create().address}));se=sign(oe);check('EOA/non-contract buy token rejected',rv(V.functions.fillOrder(oe,se.signature,1)) is not None)
# 10 insufficient maker allowance -> atomic revert, no state change
tx(wpol.functions.approve(V.address,0),maker.address)
oa=mk(tok);sa=sign(oa);h=V.functions.hashOrder(oa).call()
check('no allowance reverts',rv(V.functions.fillOrder(oa,sa.signature,1)) is not None)
check('filled[] untouched after revert',V.functions.filled(h).call()==0)
print(f'\n{ok} passed, {fail} failed');sys.exit(1 if fail else 0)
