export function placeBar(width,height,x,y,expanded=false){
  if(![width,height,x,y].every(Number.isSafeInteger)||width<1||height<1||typeof expanded!=="boolean") throw new RangeError("Invalid viewport or anchor");
  const w=Math.min(width,expanded?480:280),h=Math.min(height,expanded?252:56);
  return {left:Math.max(0,Math.min(x-Math.floor(w/2),width-w)),top:Math.max(0,Math.min(y,height-h)),width:w,height:h};
}