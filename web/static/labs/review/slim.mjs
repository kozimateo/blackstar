import {createReview} from './index.mjs';
const $=id=>document.getElementById(id);
const session=createReview();
let pending;
function show(message,active=false){
 $('result').textContent=message;
 $('yes').disabled=$('no').disabled=!active;
}
function reset(){
 session.cancel(); pending=null; show('No pending proposal');
}
$('target').oninput=$('action').onchange=reset;
$('new').onclick=()=>{
 reset();
 try {
  pending=session.propose($('action').value,$('target').value);
  show(pending.action+' / '+pending.target,true);
 } catch { show('Use letters, digits, _ or - in the ID.'); }
};
for(const id of ['yes','no']) $(id).onclick=()=>{
 if(!pending)return;
 const result=session.decide(pending,$('target').value,id==='yes');
 if(result==='accepted')accepted++;else rejected++;
 updateMeter(); pending=null; show('Decision / '+result);
};

let accepted=0,rejected=0;
function updateMeter(){
 const count=accepted+rejected;
 $('value').textContent=accepted+' / '+count;
 $('meter').style.setProperty('--reading',(count?100*accepted/count:0)+'%');
 $('note').textContent=rejected+' rejected';
}
updateMeter();
