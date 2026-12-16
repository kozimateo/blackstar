export function frameDiff(before,after,width,height,threshold=16){
  if(![width,height,threshold].every(Number.isSafeInteger)||width<1||height<1||width*height>1048576||threshold<0||threshold>255) throw new RangeError("Invalid image parameters");
  const size=width*height;
  for(const image of [before,after]){
    if(!(image instanceof Uint8Array)||image.length!==size) throw new TypeError("Expected matching grayscale buffers");
  }
  let x0=width,y0=height,x1=-1,y1=-1,count=0;
  for(let i=0;i<size;i++){
    if(Math.abs(before[i]-after[i])<=threshold) continue;
    const x=i%width,y=Math.floor(i/width);
    x0=Math.min(x0,x);y0=Math.min(y0,y);x1=Math.max(x1,x);y1=Math.max(y1,y);count++;
  }
  return {count,fraction:count/size,box:count?{x:x0,y:y0,width:x1-x0+1,height:y1-y0+1}:null};
}