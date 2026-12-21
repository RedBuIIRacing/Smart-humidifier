// zr2: colour z-buffer renderer with clipping planes, edge lines and SSAA.
// usage: zr2 scene.txt out.ppm
// scene: "size W H ss" | "cam elev azim persp(0/1) fovdeg" | "fit xmin ymin zmin xmax ymax zmax margin"
//        "clip nx ny nz d" (keep n.p <= d, up to 4) | "mesh file.stl r g b tx ty tz" | "bg r g b"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdint.h>
typedef struct{float v[3][3];float n[3];int m;} T;
T*tr;int nt=0,cap=0;float col[512][3];int nm=0;
float clipn[4][4];int nclip=0;
static void addstl(const char*fn,float r,float g,float b,float dx,float dy,float dz){
 FILE*f=fopen(fn,"rb");if(!f){fprintf(stderr,"no %s\n",fn);exit(1);}char h[80];fread(h,1,80,f);uint32_t n;fread(&n,4,1,f);
 col[nm][0]=r/255;col[nm][1]=g/255;col[nm][2]=b/255;
 for(uint32_t i=0;i<n;i++){float d[12];uint16_t a;fread(d,4,12,f);fread(&a,2,1,f);if(nt==cap){cap=cap?cap*2:65536;tr=realloc(tr,cap*sizeof(T));}
  for(int k=0;k<3;k++){tr[nt].v[k][0]=d[3+k*3]+dx;tr[nt].v[k][1]=d[4+k*3]+dy;tr[nt].v[k][2]=d[5+k*3]+dz;}tr[nt].n[0]=d[0];tr[nt].n[1]=d[1];tr[nt].n[2]=d[2];tr[nt].m=nm;nt++;}
 fclose(f);nm++;}
int main(int c,char**v){
 FILE*s=fopen(v[1],"r");char key[64];int W=800,H=600,SS=2;float el=25,az=-60,fov=0;int persp=0;float bb[6]={0},margin=0.06;int fit=0;float bg[3]={1,1,1};
 while(fscanf(s,"%63s",key)==1){
  if(!strcmp(key,"size"))fscanf(s,"%d %d %d",&W,&H,&SS);
  else if(!strcmp(key,"cam"))fscanf(s,"%f %f %d %f",&el,&az,&persp,&fov);
  else if(!strcmp(key,"fit")){fscanf(s,"%f %f %f %f %f %f %f",&bb[0],&bb[1],&bb[2],&bb[3],&bb[4],&bb[5],&margin);fit=1;}
  else if(!strcmp(key,"clip")){fscanf(s,"%f %f %f %f",&clipn[nclip][0],&clipn[nclip][1],&clipn[nclip][2],&clipn[nclip][3]);nclip++;}
  else if(!strcmp(key,"bg"))fscanf(s,"%f %f %f",&bg[0],&bg[1],&bg[2]),bg[0]/=255,bg[1]/=255,bg[2]/=255;
  else if(!strcmp(key,"mesh")){char fn[512];float r,g,b,x,y,z;fscanf(s,"%511s %f %f %f %f %f %f",fn,&r,&g,&b,&x,&y,&z);addstl(fn,r,g,b,x,y,z);}
 }
 fclose(s);
 int w=W*SS,h=H*SS;
 float E=el*M_PI/180,A=az*M_PI/180;
 float fw[3]={cosf(E)*cosf(A),cosf(E)*sinf(A),sinf(E)};
 float rt[3]={-sinf(A),cosf(A),0};
 float up[3]={fw[1]*rt[2]-fw[2]*rt[1],fw[2]*rt[0]-fw[0]*rt[2],fw[0]*rt[1]-fw[1]*rt[0]};
 if(!fit){bb[0]=bb[1]=bb[2]=1e9;bb[3]=bb[4]=bb[5]=-1e9;for(int i=0;i<nt;i++)for(int k=0;k<3;k++)for(int j=0;j<3;j++){if(tr[i].v[k][j]<bb[j])bb[j]=tr[i].v[k][j];if(tr[i].v[k][j]>bb[3+j])bb[3+j]=tr[i].v[k][j];}}
 float ctr[3]={(bb[0]+bb[3])/2,(bb[1]+bb[4])/2,(bb[2]+bb[5])/2};
 float rad=0;for(int j=0;j<3;j++)rad+=(bb[3+j]-bb[j])*(bb[3+j]-bb[j]);rad=sqrtf(rad)/2;
 float camd=persp? rad/tanf(fov*M_PI/360)*1.05f : 0;
 // project bbox corners to get scale
 float mn[2]={1e9,1e9},mx[2]={-1e9,-1e9};
 for(int q=0;q<8;q++){float p[3]={bb[(q&1)?3:0],bb[(q&2)?4:1],bb[(q&4)?5:2]};float d[3]={p[0]-ctr[0],p[1]-ctr[1],p[2]-ctr[2]};
  float x=d[0]*rt[0]+d[1]*rt[1]+d[2]*rt[2],y=d[0]*up[0]+d[1]*up[1]+d[2]*up[2],z=d[0]*fw[0]+d[1]*fw[1]+d[2]*fw[2];
  if(persp){float k=camd/(camd-z);x*=k;y*=k;} if(x<mn[0])mn[0]=x;if(x>mx[0])mx[0]=x;if(y<mn[1])mn[1]=y;if(y>mx[1])mx[1]=y;}
 float sc=fminf(w*(1-2*margin)/(mx[0]-mn[0]),h*(1-2*margin)/(mx[1]-mn[1]));float ox=(mx[0]+mn[0])/2,oy=(mx[1]+mn[1])/2;
 float*zb=malloc(sizeof(float)*w*h);int*idb=malloc(sizeof(int)*w*h);float*nb=malloc(sizeof(float)*w*h*3);float*cb=malloc(sizeof(float)*w*h*3);
 for(int i=0;i<w*h;i++){zb[i]=-1e30f;idb[i]=-1;}
 float L1[3]={0.45f,-0.65f,0.62f},L2[3]={-0.7f,0.2f,0.35f};
 for(int k=0;k<3;k++){} {float n1=sqrtf(L1[0]*L1[0]+L1[1]*L1[1]+L1[2]*L1[2]);for(int k=0;k<3;k++)L1[k]/=n1;float n2=sqrtf(L2[0]*L2[0]+L2[1]*L2[1]+L2[2]*L2[2]);for(int k=0;k<3;k++)L2[k]/=n2;}
 for(int i=0;i<nt;i++){
  float*a=tr[i].v[0],*b=tr[i].v[1],*cc=tr[i].v[2];
  float e1[3]={b[0]-a[0],b[1]-a[1],b[2]-a[2]},e2[3]={cc[0]-a[0],cc[1]-a[1],cc[2]-a[2]};
  double dn[3]={(double)e1[1]*e2[2]-(double)e1[2]*e2[1],(double)e1[2]*e2[0]-(double)e1[0]*e2[2],(double)e1[0]*e2[1]-(double)e1[1]*e2[0]};
  double dl=sqrt(dn[0]*dn[0]+dn[1]*dn[1]+dn[2]*dn[2]);if(dl<1e-14)continue;
  float n[3]={tr[i].n[0],tr[i].n[1],tr[i].n[2]};float nl=sqrtf(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);
  if(nl>0.5f){for(int k=0;k<3;k++)n[k]/=nl;}else{for(int k=0;k<3;k++)n[k]=(float)(dn[k]/dl);}
  float sx[3],sy[3],sz[3],wp[3][3];
  for(int k=0;k<3;k++){float*p=tr[i].v[k];float d[3]={p[0]-ctr[0],p[1]-ctr[1],p[2]-ctr[2]};
   float x=d[0]*rt[0]+d[1]*rt[1]+d[2]*rt[2],y=d[0]*up[0]+d[1]*up[1]+d[2]*up[2],z=d[0]*fw[0]+d[1]*fw[1]+d[2]*fw[2];
   if(persp){float kk=camd/(camd-z);x*=kk;y*=kk;}
   sx[k]=(x-ox)*sc+w/2.f;sy[k]=h/2.f-(y-oy)*sc;sz[k]=persp? 1.0f/(camd-z) : z;for(int j=0;j<3;j++)wp[k][j]=p[j];}
  int x0=(int)fmaxf(0,floorf(fminf(sx[0],fminf(sx[1],sx[2])))),x1=(int)fminf(w-1,ceilf(fmaxf(sx[0],fmaxf(sx[1],sx[2]))));
  int y0=(int)fmaxf(0,floorf(fminf(sy[0],fminf(sy[1],sy[2])))),y1=(int)fminf(h-1,ceilf(fmaxf(sy[0],fmaxf(sy[1],sy[2]))));
  float ar=(sx[1]-sx[0])*(sy[2]-sy[0])-(sx[2]-sx[0])*(sy[1]-sy[0]);if(fabsf(ar)<1e-9f)continue;
  float facing=n[0]*fw[0]+n[1]*fw[1]+n[2]*fw[2];
  float nn[3]={n[0],n[1],n[2]};if(facing<0){nn[0]=-n[0];nn[1]=-n[1];nn[2]=-n[2];}
  float dif=0.22f+0.48f*fmaxf(0,nn[0]*L1[0]+nn[1]*L1[1]+nn[2]*L1[2])+0.16f*fmaxf(0,nn[0]*L2[0]+nn[1]*L2[1]+nn[2]*L2[2])+0.28f*fmaxf(0,nn[0]*fw[0]+nn[1]*fw[1]+nn[2]*fw[2]);
  float hv[3]={L1[0]+fw[0],L1[1]+fw[1],L1[2]+fw[2]};float hl=sqrtf(hv[0]*hv[0]+hv[1]*hv[1]+hv[2]*hv[2]);
  float spec=powf(fmaxf(0,(nn[0]*hv[0]+nn[1]*hv[1]+nn[2]*hv[2])/hl),40)*0.18f;
  if(facing<0)dif*=0.62f,spec=0;
  float*C=col[tr[i].m];
  float rc=fminf(1,C[0]*dif+spec),gc=fminf(1,C[1]*dif+spec),bc=fminf(1,C[2]*dif+spec);
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){float px=x+0.5f,py=y+0.5f;
   float w0=((sx[1]-px)*(sy[2]-py)-(sx[2]-px)*(sy[1]-py))/ar,w1=((sx[2]-px)*(sy[0]-py)-(sx[0]-px)*(sy[2]-py))/ar,w2=1-w0-w1;
   if(w0<0||w1<0||w2<0)continue;float z=w0*sz[0]+w1*sz[1]+w2*sz[2];int id=y*w+x;if(z<=zb[id])continue;
   if(nclip){float P[3];float b0=w0,b1=w1,b2=w2;if(persp){b0*=sz[0];b1*=sz[1];b2*=sz[2];float s=b0+b1+b2;b0/=s;b1/=s;b2/=s;}
    for(int j=0;j<3;j++)P[j]=b0*wp[0][j]+b1*wp[1][j]+b2*wp[2][j];int cut=0;for(int q=0;q<nclip;q++){if(clipn[q][0]*P[0]+clipn[q][1]*P[1]+clipn[q][2]*P[2]>clipn[q][3]){cut=1;break;}}if(cut)continue;}
   zb[id]=z;idb[id]=tr[i].m*2+(facing<0);nb[id*3]=nn[0];nb[id*3+1]=nn[1];nb[id*3+2]=nn[2];cb[id*3]=rc;cb[id*3+1]=gc;cb[id*3+2]=bc;}}
 // edges
 unsigned char*img=malloc(w*h*3);
 float zr=0;{float zmin=1e9,zmax=-1e9;for(int i=0;i<w*h;i++)if(idb[i]>=0){if(zb[i]<zmin)zmin=zb[i];if(zb[i]>zmax)zmax=zb[i];}zr=zmax-zmin+1e-3f;}
 for(int y=0;y<h;y++)for(int x=0;x<w;x++){int id=y*w+x;float r,g,b;
  if(idb[id]<0){float t=(float)y/h;r=bg[0]*(1-0.06f*t);g=bg[1]*(1-0.06f*t);b=bg[2]*(1-0.04f*t);}
  else{r=cb[id*3];g=cb[id*3+1];b=cb[id*3+2];
   int edge=0;int nbx[4]={-SS,SS,0,0},nby[4]={0,0,-SS,SS};
   for(int k=0;k<4;k++){int xx=x+nbx[k],yy=y+nby[k];if(xx<0||yy<0||xx>=w||yy>=h){continue;}int j=yy*w+xx;
    if(idb[j]<0){edge=1;break;}
    if(idb[j]!=idb[id]&&fabsf(zb[j]-zb[id])>zr*0.002f){edge=1;break;}
    {int xx2=x-nbx[k],yy2=y-nby[k];if(xx2>=0&&yy2>=0&&xx2<w&&yy2<h){int j2=yy2*w+xx2;if(idb[j2]>=0&&fabsf(zb[j]+zb[j2]-2*zb[id])>zr*0.004f){edge=1;break;}}}
    float d=nb[id*3]*nb[j*3]+nb[id*3+1]*nb[j*3+1]+nb[id*3+2]*nb[j*3+2];if(d<0.6f){edge=1;break;}}
   if(edge){r*=0.35f;g*=0.35f;b*=0.37f;}}
  img[id*3]=(unsigned char)(fminf(1,r)*255);img[id*3+1]=(unsigned char)(fminf(1,g)*255);img[id*3+2]=(unsigned char)(fminf(1,b)*255);}
 // downsample
 unsigned char*out=malloc(W*H*3);
 for(int y=0;y<H;y++)for(int x=0;x<W;x++)for(int k=0;k<3;k++){int acc=0;for(int a=0;a<SS;a++)for(int bq=0;bq<SS;bq++)acc+=img[((y*SS+a)*w+(x*SS+bq))*3+k];out[(y*W+x)*3+k]=acc/(SS*SS);}
 FILE*o=fopen(v[2],"wb");fprintf(o,"P6\n%d %d\n255\n",W,H);fwrite(out,1,W*H*3,o);fclose(o);
 if(c>3){FILE*q=fopen(v[3],"w");fprintf(q,"%f %f %f\n%f %f %f\n%f %f %f\n%f %f %f\n%f %f %f %f %d %d %d %d\n",ctr[0],ctr[1],ctr[2],rt[0],rt[1],rt[2],up[0],up[1],up[2],fw[0],fw[1],fw[2],camd,sc,ox,oy,persp,W,H,SS);fclose(q);}
 return 0;}
