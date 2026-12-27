//! CPU orthographic projection and depth-tested rasterization for premultiplied RGBA paintings.
use std::{slice, f32};

#[derive(Copy, Clone)]
struct Vertex { x:f32, y:f32, z:f32, u:f32, v:f32, light:f32 }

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
    if pose.is_null() {return -1}
    let mut extended=[0.0f32;17];
    extended[..10].copy_from_slice(slice::from_raw_parts(pose,10));
    draw_rig(model,length,rgba,in_len,pixels,out_len,ow,oh,extended.as_ptr())
}

// Keep draw_model compatible with the original ten-channel ABI.
#[no_mangle]
pub unsafe extern "C" fn draw_rig(model:*const u8, length:usize, rgba:*const u8, in_len:usize,
    pixels:*mut u8, out_len:usize, ow:usize, oh:usize, pose:*const f32)->i32 {
    if pose.is_null() {return -1}
    let mut extended=[0.0f32;27];
    extended[..17].copy_from_slice(slice::from_raw_parts(pose,17));
    draw_layers(model,length,rgba,in_len,pixels,out_len,ow,oh,extended.as_ptr(),std::ptr::null(),0)
}

// One four-channel weight per vertex: fringe, side locks, cloth and ornament.
#[no_mangle]
pub unsafe extern "C" fn draw_layers(model:*const u8, length:usize, rgba:*const u8, in_len:usize,
    pixels:*mut u8, out_len:usize, ow:usize, oh:usize, pose:*const f32, masks:*const u8, mask_len:usize)->i32 {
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
    let weights=if mask_len==0 { &[][..] } else {
        if masks.is_null() || mask_len!=4*n {return -5}
        slice::from_raw_parts(masks,mask_len)
    };
    let args=slice::from_raw_parts(pose,27);
    let (cx,cy,sep)=(real(20),real(24),real(28));
    let (yaw,pitch,roll)=(args[0]*0.355,args[1]*0.206,args[2]);
    let (lean,turn,left,right,nod,jaw,expression)=(args[10],args[11],args[12],args[13],args[14],args[15],args[16]);
    let (bang,tail,cloth,clavicle,recoil)=(args[17],args[18],args[19],args[20],args[21]);
    let (emphasis,smile,brow_angle,clock,voice)=(args[22],args[23],args[24],args[25],args[26]);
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
        // Spine pivots at the waist. Each clavicle drives its own sleeve, while
        // the neck inherits a smaller delayed roll. The chair and desk stay put.
        let (nx,ny)=(x/sep,y/sep);
        let smooth=|t:f32|{let a=t.clamp(0.,1.);a*a*(3.-2.*a)};
        let spine=smooth((4.1-ny)/2.65)*smooth((2.85-nx.abs())/1.15);
        let collar=smooth((ny-0.6)/1.12)*smooth((3.9-ny)/1.5);
        let arm=smooth((nx.abs()-0.36)/1.12)*smooth((3.36-nx.abs())/1.0);
        let stroke=if nx<0. {left} else {right};
        let turn_angle=turn*spine*0.115*(1.-0.62*weight);
        let (st,ct)=turn_angle.sin_cos();
        let px=px+(ct-1.)*rx+st*rz+sep*(turn*spine*0.045-nx*arm*collar*0.026*lean);
        let depth=ct*depth-st*rx+lean*spine*sep*0.12;
        let jaw_w=smooth((ny-0.54)/0.34)*smooth((1.52-ny)/0.38)*smooth((0.85-nx.abs())/0.47);
        let brow=smooth((0.36-(ny+0.30).abs())/0.25)*smooth((0.48-(nx.abs()-0.5).abs())/0.36);
        let py=py+sep*(spine*(0.095*lean+0.029*turn*nx)+collar*arm*(0.081*stroke-0.05*lean)
            +weight*(nod*0.07+jaw*jaw_w*0.055-expression*brow*0.025));
        let mut light=0.;
        let (mut px,mut py)=(px,py);
        if !weights.is_empty() {
            let factor=|c:usize|weights[4*i+c] as f32/255.;
            let (fringe,locks,fabric,trim)=(factor(0),factor(1),factor(2),factor(3));
            let side=nx.clamp(-1.,1.);
            let wave=(2.3*clock-ny*1.9+nx*2.1).sin();
            let secondary=(0.105*bang+0.016*wave)*fringe+(0.102*tail+0.021*wave)*locks;
            let jawline=smooth((ny-0.45)/0.54)*smooth((1.42-ny)/0.38);
            let cheek=smooth((0.56-(nx.abs()-0.61).abs())/0.47)*smooth((0.45-(ny-0.31).abs())/0.4);
            let inner=(0.55-nx.abs()).clamp(-0.35,0.35);
            let sweep=(0.05*cloth+0.018*turn)*fabric+trim*(0.072*cloth+0.034*tail*smooth(1.52-ny));
            px+=sep*(secondary+sweep+0.048*clavicle*spine+0.031*weight*(recoil-lean)
                +weight*(0.016*smile*cheek*side-0.013*jawline*side*voice));
            py+=sep*(0.025*side*secondary+0.034*locks*nod+0.035*fabric*stroke+trim*0.043*(recoil-lean)
                +0.045*arm*collar*side*clavicle+0.063*weight*(recoil-lean)
                -weight*(0.044*smile*cheek+brow*(0.04*emphasis+0.12*inner*brow_angle)));
            // Model-local shading, independent of window or screen position.
            light=(0.070*side*args[0]*weight+0.043*side*turn*spine-0.035*lean*collar
                  +0.025*args[1]*weight*(ny+0.5).clamp(-1.,1.)+0.11*trim*cloth).clamp(-0.12,0.12);
        }
        let eye=(1.-((x.abs()/sep-0.5)/0.34).powi(2)-((y/sep)/0.24).powi(2)).max(0.);
        vertices.push(Vertex{x:px*sx,y:py*sy,z:depth,u:u-args[8]*eye*sep,v:v-args[9]*eye*sep,light});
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
                let lum=1.+a.light+s*(b.light-a.light)+t*(c.light-a.light);
                let alpha=color[3] as f32;
                for k in 0..3 { color[k]=(color[k] as f32*lum+0.5).min(alpha) as u8; }
                zbuffer[id]=z;
            }
        }
    }
    0
}
