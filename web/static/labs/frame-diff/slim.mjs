import {frameDiff} from './index.mjs';
const $=id=>document.getElementById(id);
const ctx=$('grid').getContext('2d');
const w=64,h=48,a=new Uint8Array(w*h),b=new Uint8Array(w*h);
let step=0;
function draw(){
 const t=Number($('threshold').value);
 $('level').textContent=t;
 for(let i=0;i<a.length;i++){
  const x=i%w,y=Math.floor(i/w);
  a[i]=Math.max(14,230-Math.floor(Math.hypot(x-22,y-24)*11));
  b[i]=Math.max(14,230-Math.floor(Math.hypot(x-30-step*4,y-24)*11));
 }
 const result=frameDiff(a,b,w,h,t);
 for(let i=0;i<a.length;i++){
  const x=i%w,y=Math.floor(i/w);
  for(const [offset,v] of [[0,a[i]],[66,b[i]],[132,Math.abs(a[i]-b[i])>t?236:18]]){
   ctx.fillStyle='rgb('+v+','+v+','+v+')';
   ctx.fillRect(x+offset,y,1,1);
  }
 }
 $('value').textContent=(result.fraction*100).toFixed(1)+'%';
 $('meter').style.setProperty('--reading',(result.fraction*100)+'%');
 $('note').textContent=result.count+' / '+a.length+' pixels';
 const box=result.box;
 $('result').textContent=result.count+' px / '+(100*result.fraction).toFixed(1)+'%'+(box?' / '+box.width+' × '+box.height:'');
}
$('threshold').oninput=draw;
$('advance').onclick=()=>{step=(step+1)%5;draw()};
draw();


