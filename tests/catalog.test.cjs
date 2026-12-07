const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const context=vm.createContext({Intl,console});
vm.runInContext(fs.readFileSync('catalog_patch.js','utf8'),context);
const previous=vm.runInContext('cpMergeExtras(cpCsvObjects('+JSON.stringify(fs.readFileSync('HDNails_Catalogo_Facebook_Commerce.csv','utf8'))+').map(cpMapProduct))',context);
const latest=JSON.parse(fs.readFileSync('prodotti.json','utf8'));
const products=context.cpLatestProducts(latest,previous);
test('current official prices replace every historical price, preserving IDs and Danea codes',()=>{
 const byKey=new Map(previous.map(x=>[context.cpKey(x),x]));
 let preserved=0;
 latest.forEach((source,i)=>{
  const item=products[i];
  assert.equal(item.prezzo,source.prezzo);
  const oldItem=byKey.get(context.cpKey({link:source.url}));
  const expected=oldItem?.disponibilita==='Da configurare'&&source.disponibilita!=='Esaurito'?'Da configurare':source.disponibilita;
  assert.equal(item.disponibilita,expected);
  assert.equal(item.immagine,source.immagine);
  const old=byKey.get(context.cpKey({link:source.url}));
  if(old&&previous.filter(x=>context.cpKey(x)===context.cpKey(old)).length===1){assert.equal(item.id,old.id);assert.equal(item.sku,old.sku);preserved++;}
 });
 assert.ok(preserved>500);
 assert.equal(new Set(products.map(x=>x.id)).size,latest.length);
 assert.equal(products.length,latest.length);
 console.log('ID storici conservati:',preserved,'su',products.length);
});
test('incomplete or corrupt price feed is rejected before use',()=>{
 assert.throws(()=>context.cpLatestProducts([],previous));
 const bad=structuredClone(latest);bad[0].prezzo=-1;
 assert.throws(()=>context.cpLatestProducts(bad,previous));
 bad[0].prezzo='NaN';assert.throws(()=>context.cpLatestProducts(bad,previous));
});

test('ambiguous legacy links never turn individual colors into a kit in saved carts',()=>{
 const rows=structuredClone(latest);
 rows[0]={...rows[0],nome:'Kit prova',url:'https://www.hdnails.it/kit-prova'};
 const old=[{id:'color-1',nome:'Colore 1',link:rows[0].url},{id:'color-2',nome:'Colore 2',link:rows[0].url}];
 const result=context.cpLatestProducts(rows,old);
 assert.equal(result[0].id,'HDN-WEB-kit-prova');
});
