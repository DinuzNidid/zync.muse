const solc=require('solc'),fs=require('fs');
const files=process.argv.slice(2);const sources={};
for(const f of files)sources[require('path').basename(f)]={content:fs.readFileSync(f,'utf8')};
const out=JSON.parse(solc.compile(JSON.stringify({language:'Solidity',sources,settings:{optimizer:{enabled:true,runs:200},outputSelection:{'*':{'*':['abi','evm.bytecode.object']}}}})));
let bad=false;(out.errors||[]).forEach(e=>{console.log(e.severity+': '+e.formattedMessage);if(e.severity==='error')bad=true});
if(bad)process.exit(1);
fs.mkdirSync('out',{recursive:true});
for(const [f,cs] of Object.entries(out.contracts))for(const [n,c] of Object.entries(cs)){fs.writeFileSync('out/'+n+'.json',JSON.stringify({abi:c.abi,bin:c.evm.bytecode.object}));console.log('compiled',n)}
