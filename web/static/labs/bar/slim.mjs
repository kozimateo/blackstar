import {placeBar} from './index.mjs';
const $=id=>document.getElementById(id);
let expanded=false;
function draw(){
 const w=Math.max(1,document.documentElement.clientWidth),h=Math.max(1,innerHeight);
 const box=placeBar(w,h,Math.round(w*Number($('x').value)/100),Math.round(h*Number($('y').value)/100),expanded);
 for(const [key,v] of Object.entries(box))$('bar').style[key]=v+'px';
 $('meter').style.setProperty('--reading',(100*box.width/w)+'%');
 $('value').textContent=Math.round(100*box.width/w)+'%';
 $('note').textContent=box.width+' / '+w+' px';
 $('expand').textContent=expanded?'Close':'Open';
 $('expand').setAttribute('aria-expanded',String(expanded));
 $('details').hidden=!expanded;
 $('result').textContent='X '+box.left+' / Y '+box.top+' / '+box.width+' × '+box.height;
}
$('x').oninput=$('y').oninput=draw;
$('expand').onclick=()=>{expanded=!expanded;draw()};
$('reset').onclick=()=>{$('x').value=50;$('y').value=68;expanded=false;draw()};
addEventListener('keydown',e=>{if(e.key==='Escape'){expanded=false;draw()}});
addEventListener('resize',draw);
draw();


