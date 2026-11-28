// Run with Node.js. Tests the local browser component with mocked browser APIs.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname,'../src/geolocation_frontend/location.js'),'utf8');
function simulate({secure=true, geolocation}={}) {
  let click;
  const messages=[];
  const button={disabled:false,textContent:'Use my current location',addEventListener(name,fn){if(name==='click')click=fn;}};
  const status={textContent:''};
  const parent={postMessage(message,origin){assert.equal(origin,'http://localhost:8501');messages.push(message);}};
  const window={parent,location:{origin:'http://localhost:8501'},isSecureContext:secure,addEventListener(){}};
  const document={getElementById(id){return id==='locate'?button:status;},body:{style:{},getBoundingClientRect(){return {height:64};}}};
  vm.runInNewContext(source,{window,document,navigator:{geolocation},Date});
  assert.equal(messages[0].type,'streamlit:componentReady');
  click();
  return messages.filter(m=>m.type==='streamlit:setComponentValue').map(m=>m.value);
}
const success=simulate({geolocation:{getCurrentPosition(ok,err,options){assert.equal(options.maximumAge,0);ok({coords:{latitude:37.45,longitude:126.65,accuracy:30},timestamp:1});}}});
assert.equal(success[0].status,'pending');
assert.equal(success[1].status,'ok');
assert.equal(success[1].latitude,37.45);
assert.equal(success[1].longitude,126.65);
for (const code of [1,2,3]) {
  const result=simulate({geolocation:{getCurrentPosition(ok,err){err({code});}}});
  assert.equal(result[1].status,'error');
  assert.equal(result[1].code,String(code));
  assert.equal(result[1].latitude,undefined);
}
assert.equal(simulate({secure:false})[0].code,'insecure');
assert.equal(simulate()[0].code,'unsupported');
console.log('6 browser-component mock scenarios passed.');
