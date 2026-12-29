// Invoke the real Atlas file reader on an exported pair, no invented receipt log.
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict")
const js=path.resolve(process.argv[2]),dir=process.argv[3]
const code=fs.readFileSync(path.join(js,"handshake-data.js"),"utf8")
const {hsRead,hsData}=new Function(code+"\nreturn {hsRead,hsData}")()
require(path.join(js,'harmony-math.js'))
;(async()=>{
 const files=['legend.json','exchanges.csv'].map(name=>new File([fs.readFileSync(path.join(dir,name))],name))
 const data=hsData((await hsRead(files)).source)
 const rows=data.events.map(e=>({id:e.exchange,giver:e.giver,taker:e.taker,phase:e.phase}))
 assert(rows.length>0)
 assert.equal(rows.length,data.ids.size)
 assert.equal(data.source.native,undefined)
 const order=Array.from(new Set(rows.flatMap(r=>[r.giver,r.taker])))
 const score=HarmonyMath.score(rows,order,'2',1)
 assert.equal(score.total,rows.length)
 console.log(JSON.stringify({exchanges:rows.length,identities:data.ids.size,aligned:score.aligned,total:score.total}))
})().catch(e=>{console.error(e);process.exitCode=1})
