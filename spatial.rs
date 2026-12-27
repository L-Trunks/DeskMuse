//! CPU orthographic projection and depth-tested rasterization for premultiplied RGBA paintings.
use std::{slice, f32};

#[derive(Copy, Clone)]
struct Vertex { x:f32, y:f32, z:f32, u:f32, v:f32 }

fn sample(src:&[u8], w:usize, h:usize, u:f32, v:f32, out:&mut [u8]) {
    let x=(u-0.5).clamp(0.,(w-1) as f32);
    let y=(v-0.5).clamp(0.,(h-1) as f32);
    let (i,j)=(x as usize,y as usize);
    let (dx,dy)=(x-i as f32,y-j as f32);
    let a=(j*w+i)*4;
    let b=a+if i+1<w {4} else {0};
    let row=if j+1<h {4*w} else {0};
    for k in 0..4 {
        let top=src[a+k] as f32*(1.-dx)+src[b+k] as f32*dx;
        let bottom=src[a+row+k] as f32*(1.-dx)+src[b+row+k] as f32*dx;
        out[k]=(top+(bottom-top)*dy+0.5) as u8;
    }
}

// Geometry and texture buffers are owned by mesh3d.py for the entire call. Both sides validate sizes.
#[no_mangle]
pub unsafe extern "C" fn draw_model(model:*const u8, length:usize, rgba:*const u8, in_len:usize,
    pixels:*mut u8, out_len:usize, ow:usize, oh:usize, pose:*const f32)->i32 {
    if model.is_null() || rgba.is_null() || pixels.is_null() || pose.is_null() || length<32 {return -1}
    let data=slice::from_raw_parts(model,length);
    if &data[..4]!=b"DM3A" {return -2}
    let int=|p|u32::from_le_bytes(data[p..p+4].try_into().unwrap()) as usize;
    let real=|p|f32::from_le_bytes(data[p..p+4].try_into().unwrap());
    let (w,h,n,faces)=(int(4),int(8),int(12),int(16));
    if [w,h,ow,oh].iter().any(|&x|x==0 || x>4096) || n>150000 || faces>300000 ||
        length!=32+n*24+faces*12 || in_len!=4*w*h || out_len!=4*ow*oh {return -3}
    let src=slice::from_raw_parts(rgba,in_len);
    let dst=slice::from_raw_parts_mut(pixels,out_len);
    let args=slice::from_raw_parts(pose,10);
    let (cx,cy,sep)=(real(20),real(24),real(28));
    let (yaw,pitch,roll)=(args[0]*0.355,args[1]*0.206,args[2]);
    let mut vertices=Vec::with_capacity(n);
    let sx=ow as f32/w as f32;
    let sy=oh as f32/h as f32;
    let (sr,cr)=roll.sin_cos();
    for i in 0..n {
        let p=32+24*i;
        let (u,v,z,weight,lock)=(real(p),real(p+4),real(p+8),real(p+12),real(p+16));
        let (x,y)=(u-cx,v-cy);
        let (sa,ca)=(yaw*weight).sin_cos();
        let (sb,cb)=(pitch*weight).sin_cos();
        let rx=x*ca+z*sa;
        let rz=z*ca-x*sa;
        let ry=y*cb+rz*sb;
        let depth=rz*cb-y*sb;
        // Roll around the jaw, not the image centre. Hair lags behind the head, shoulders do not.
        let px=cx+rx+weight*((cr-1.)*rx-sr*(ry-sep))+lock*sep*args[3];
        let chest=(1.-((y/sep-2.2)/1.5).abs()).max(0.);
        let shoulder=(1.-((x/sep-args[7]*1.55)/1.3).abs()).max(0.);
        let py=cy+ry+weight*(sr*rx+(cr-1.)*(ry-sep)+args[5]*sep)+chest*sep*(args[4]-args[6]*shoulder);
        let eye=(1.-((x.abs()/sep-0.5)/0.34).powi(2)-((y/sep)/0.24).powi(2)).max(0.);
        vertices.push(Vertex{x:px*sx,y:py*sy,z:depth,u:u-args[8]*eye*sep,v:v-args[9]*eye*sep});
    }
    dst.fill(0);
    let mut zbuffer=vec![f32::NEG_INFINITY;ow*oh];
    for i in 0..faces {
        let p=32+24*n+12*i;
        let (ia,ib,ic)=(int(p),int(p+4),int(p+8));
        if ia>=n || ib>=n || ic>=n {return -4}
        let (a,b,c)=(vertices[ia],vertices[ib],vertices[ic]);
        let (bx,by,cx,cy)=(b.x-a.x,b.y-a.y,c.x-a.x,c.y-a.y);
        let det=bx*cy-by*cx;
        if det<=0.00001 {continue}
        let inv=1./det;
        let left=a.x.min(b.x).min(c.x) as usize;
        let top=a.y.min(b.y).min(c.y) as usize;
        let right=(a.x.max(b.x).max(c.x).ceil() as usize).min(ow);
        let bottom=(a.y.max(b.y).max(c.y).ceil() as usize).min(oh);
        for j in top..bottom {
            let y=j as f32+0.5-a.y;
            for i in left..right {
                let x=i as f32+0.5-a.x;
                let s=(x*cy-y*cx)*inv;
                let t=(y*bx-x*by)*inv;
                if s< -0.0001 || t< -0.0001 || s+t>1.0001 {continue}
                let id=j*ow+i;
                let z=a.z+s*(b.z-a.z)+t*(c.z-a.z);
                if z<=zbuffer[id] {continue}
                let u=a.u+s*(b.u-a.u)+t*(c.u-a.u);
                let v=a.v+s*(b.v-a.v)+t*(c.v-a.v);
                let mut color=[0u8;4];
                sample(src,w,h,u,v,&mut color);
                if color[3]==0 {continue}
                dst[id*4..id*4+4].copy_from_slice(&color);
                zbuffer[id]=z;
            }
        }
    }
    0
}
