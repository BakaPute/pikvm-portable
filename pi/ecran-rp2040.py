# PIKVM-APP32
import os,gc,sys,framebuf,binascii,micropython;import hashlib;from machine import Pin,I2C,SoftI2C,UART,disable_irq,enable_irq;from time import ticks_ms as now,ticks_diff as diff,sleep_ms as wait;VER=b'4.8';ag=b'\x1f';aA=b'\x1e';PA=Pin(3,Pin.IN,Pin.PULL_UP);PB=Pin(4,Pin.IN,Pin.PULL_UP);an=Pin(5,Pin.IN,Pin.PULL_UP);au=Pin(11,Pin.IN,Pin.PULL_DOWN);TR=(0,-1,1,0,1,0,0,-1,-1,0,0,1,0,1,-1,0);ad=[3,0,0,4]
def a2(c):
 b=(PA.value()<<1)|PB.value();a=ad[1]+TR[4*ad[0]+b];ad[0]=b
 if b==3:
  if a>=2 or(a>0 and ad[3]==2):ad[2]-=1
  elif a<=-2 or(a<0 and ad[3]==2):ad[2]+=1
  a=0
 elif b==0 and ad[3]==2:
  if a>0:ad[2]-=1
  elif a<0:ad[2]+=1
  a=0
 ad[1]=a
ab=[0,0,0,0]
def a1(c):
 b=now();a=diff(b,ab[1]);ab[1]=b
 if c.value():
  if ab[0]==2 and 75<=a<=145:ab[3]=a;ab[0]=3
  else:ab[0]=1 if a>=250 else 0
 elif ab[0]==1 and 75<=a<=145:ab[2]=a;ab[0]=2
 else:ab[0]=0
al=bytearray(1024);aH=bytearray(1024);FB=framebuf.FrameBuffer(al,128,64,framebuf.MONO_VLSB);av=framebuf.FrameBuffer(bytearray(b'\x01'),2,1,framebuf.MONO_HLSB);av.pixel(0,0,1);av.pixel(1,0,0);F6=binascii.a2b_base64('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');F5=binascii.a2b_base64('AAAAAAAAAF8AAAAHAAcAJH4kfiRESv8yAMYwDGMAME5ZJlAAAAcAAAA8QoEAAIFCPABUODhUABAQfBAQAIBgAAAQEBAQAAAAQAAAwDAMAwA8Uko8AABEfkAAZFJSTAAkQko0AB4QfBAATkpKMgA8SkowAAZiEg4ANEpKNAAMUlI8AAAASAAAAIBoAAAAGCRCACgoKCgAAEIkGAACUQkGADxCWlwAfBISfAB+Sko0ADxCQkIAfkJCPAA8SkpCAHwSEgIAPEJKegB+CAh+AABCfkIAQEI+AgB+CAh2AD5AQEAAfgwMfgB+DDB+ADxCQjwAfhISDAA8QsK8AH4SEmwAREpKMgACAn4CAj5AQH4AHmBgHgB+MDB+AGYYGGYATlBQPgBiUkpGAAD/gYEAAwwwwAAAgYH/AAgEAgQIgICAgAAAAQIAACBUVHgAf0REOAA4REREADhERH8AOFRUXAAIfgkBAJikpFwAfwQEeAAACHpAAICAegAAfxAoRAAAP0BAAHwYGHwAfAQEeAA4REQ4APwkJBgAGCQk/AB4BAQMAEhUVCQABD9EQAA8QEB8ABxgYBwAfDAwfABkGBhkAJygoHwARGRUTAAYfoGBAAAA/wAAgYF+GAAQCBAQCAgcPggICAgqHAggACAAIDhUVl0AIFVWeAA4VVZcACBWVXoAOFZVXgA4VlReACBWVHoAAAp5QgAACnhCADhGRToAOEZEOgA8QUJ8ADxCQX4APEJAfgA4RMREADhUVUUAOFVVRAA4VVVFAHgFBXgAeAUFeQAARX1FADhFRTkAPEFBfQA8QsJCAAQKCgQAAAgUCBQUCBQIAAAACAAACBwqIgAIHCoICAgEPgQICBA+EAgAHBwcAA==');aP=binascii.a2b_base64('AMDgMBAQEBAw4MAAAP//YDAYDAYD//8AAAEDBgQEBAQGAwEAAADAYDDw8AAAAAAAAAAAAAD//wAAAAAAAAAEBAQHBwQEBAAAAEBgMBAQEBAw4MAAAAAAgMBgMBgMBwMAAAYHBQQEBAQEBgYAAEBgMBAQEBAw4MAAAAAAAAQEBAQO+/EAAAEDBgQEBAQGAwEAAPDwAAAAAICAAAAAAH9/QEBAQP//QEAAAAAAAAAAAAcHAAAAAPDwEBAQEBAQMDAAAAcHBAQEBAQM+PAAAAEDBgQEBAQGAwEAAMDgMBAQEBAQMCAAAP//BAQEBAQM+PAAAAEDBgQEBAQGAwEAADAwEBAQEBAQ8PAAAAAAAODwGAwGAwEAAAAAAAcHAAAAAAAAAMDgMBAQEBAw4MAAAPH7DgQEBAQO+/EAAAEDBgQEBAQGAwEAAMDgMBAQEBAw4MAAAAcPGBAQEBAQ//8AAAIGBAQEBAQGAwEAAIDAQMCAAIDgYAAAAAEDguN5nsdBwIAAAAAGBwEAAQMCAwEAAAAAAAAAAAAAAAAAAAAAAAAMDAAAAAAAAAAAAAAGBgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGBgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEBgPBwAAAAAAAPDwAAAAAAAA8PAAAD//wAAAAADA/z8AAAAAAQMGBgMBAAAAAAAAAAAAAAAAAAAAAAAQEBAQEBAQEAAAAAAAAAAAAAAAAAAAAPDwAAAAAAAAAAAAAP//AQEBAQED/vwAAAcHAAAAAAAABwcAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA');aO=b'0123456789%:.,V-h ';G6={};G5={};aG={}
@micropython.viper
def aF(e:ptr8,f:ptr8,b:int)->int:
 a=0
 while a<128 and e[b+a]==f[b+a]:a+=1
 if a==128:return-1
 c=127
 while e[b+c]==f[b+c]:c-=1
 d=a
 while d<=c:f[b+d]=e[b+d];d+=1
 return a<<8|c
def aD(f,g,e,d,a):b=e*(d//8);c=framebuf.FrameBuffer(bytearray(g[a*b:a*b+b]),e,d,framebuf.MONO_VLSB);f[a]=c;return c
def aa(f,b,d,e=0):
 for a in f:
  if b>127:break
  if b>-6 and a!=32:
   a=a-32 if a<127 else a-33;c=G6.get(a)or aD(G6,F6,6,16,a)
   if e:FB.blit(c,b,d,1,av)
   else:FB.blit(c,b,d,0)
  b+=6
 return b
def ac(f,b,d,e=0):
 for a in f:
  if b>127:break
  if b>-5 and a!=32:
   a=a-32 if a<127 else a-33;c=G5.get(a)or aD(G5,F5,5,8,a)
   if e:FB.blit(c,b,d,1,av)
   else:FB.blit(c,b,d,0)
  b+=5
 return b
def aw(d,b,e):
 for a in d:
  c=aO.find(bytes((a,)))
  if a==58 or a==46 or a==44:b-=3
  if c>=0 and a!=32:FB.blit(aG.get(c)or aD(aG,aP,12,24,c),b,e,0)
  b+=9 if a in(58,46,44)else 12
 return b
def aI(d,e,c,b,a=1):FB.fill_rect(d+1,e,c-2,b,a);FB.fill_rect(d,e+1,c,b-2,a)
def aq(d,e,c,a,f):
 FB.rect(d,e,c,a,1);b=(c-4)*max(0,min(100,f))//100
 if b:FB.fill_rect(d+2,e+2,b,a-4,1)
def aE(c,f,b,e):
 a=len(c)*b-f
 if a<=0:return 0
 G.j=True;d=diff(now(),e)%(1600+a*45);return-max(0,min(a,(d-900)//40))
def am(f,d):
 c=[]
 for e in f.split(b'\n'):
  a=b''
  for b in e.split(b' '):
   while len(b)>d:
    if a:c.append(a);a=b''
    c.append(b[:d]);b=b[d:]
   if a and len(a)+1+len(b)>d:c.append(a);a=b
   else:a=a+b' '+b if a else b
  c.append(a)
 return c
def ae(a,b=0):
 try:return int(a)
 except ValueError:return b
class aR:pass
G=aR();ar=b'\x01\x02abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -_.@!?#$%&*+=/\\:;,\'"()[]{}<>|~^`';az=(2,28,54,64);aQ=(b'abc',b'ABC',b'123',b'-_@')
def aM():G.r={};G.d=[];G.g={};G.a=[[b'h',b'',0,0,0]];G.m=0;G.M=0;G.w=0;G.n=None;G.e=None;G.o=0;G.J=b'';G.v=-1;G.s=b'';G.k=None;G.b=[80,60,300,0,4,0,1,2,10];G.E=None;G.i=0;G.j=False;G.p=None;G.f=False;G.B=999;G.K=None;G.O=0;G.h=now();G.H=now();G.t=None;G.x=0;G.c=True;G.l=[];G.z=0;G.F=0;G.N=b'';G.y=None
UA=[None]
def aX(b):a=b.encode();return a+b'*%02X\n'%(sum(a)&255)
def aN(a):return b'%04X%04X'%(sum(a)&65535,(sum(a[:len(a)//2])*31+len(a))&65535)
def ai(a):UA[0].write(b'\x01'+a+aN(a)+b'\n')
def ah(a,*b):
 G.F=(G.F+1)%100
 if len(G.l)<24:
  G.l.append(b'E%02d'%G.F+a+ag.join(b))
  if len(G.l)==1:G.z=now();ai(G.l[0])
def ao(a,*b):G.o=now();ah(a,*b)
def ax(b,a,c):G.M=b[2];b[2]=a;G.m=c;ah(b'h',G.d[a]);G.h=now()
def af():return G.a[-1]
def ap():
 if len(G.a)>1:
  a=G.a.pop()
  if a[0]==b'r':ah(b'k',b'x')
 G.o=0;G.h=now()
def aj(a):
 if len(G.a)>12:G.a.pop(1)
 G.a.append(a);G.h=now()
def aK(a):
 aj([b'm',a,0,0,0])
 if a not in G.g:G.o=now()
 ah(b'o',a)
def aV(b,a,c):return max(0,min(len(b)-1,a))
def aL(d):a,b=((0,0),(40,15),(60,25),(110,45))[G.b[7]];c=0 if G.B>=a else 1 if G.B>=b else 2;return((1,5,10)if d>=50 else(1,2,5))[c]
def a7(b,e):
 a=af();c=a[0]
 if c==b'h':
  if e:G.b[0]=max(1,min(100,G.b[0]+b*aL(99)));G.t=now();aC(G.b[0]);ah(b'j',b'%d'%G.b[0])
  elif not a[2]:G.n=(now(),[b'Clic : les pages'],1500)
  elif len(G.d)>2:ax(a,(a[2]-1+b)%(len(G.d)-1)+1,128 if b>0 else-128)
 elif c==b'm':
  f=G.g.get(a[1])
  if f and f[1]:a[2]=aV(f[1],a[2]+b*(4 if e else 1),b);G.h=now()
 elif c==b'n':h,g,i=a[4];a[3]=max(h,min(g,a[3]+b*i*(aL(g-h)if i==1 else 1)));a[6]=1
 elif c==b't':
  if e:
   d=0
   while d<3 and a[2]>=az[d+1]:d+=1
   a[2]=az[(d+(1 if b>0 else-1))%4]
  else:a[2]=(a[2]+b)%len(ar)
 elif c==b'c':a[2]=1 if b>0 else 0
 elif c==b'v':a[2]=max(0,min(max(0,len(a[3])-5),a[2]+b))
 elif c==b'r':ah(b'k',b'%s%d'%(b'R'if e else b'r',b))
def aT():
 a=af();c=a[0]
 if c==b'h':
  if a[2]:aK(G.d[a[2]%len(G.d)])
  elif len(G.d)>1:ax(a,1,128)
 elif c==b'm':
  h=G.g.get(a[1])
  if h and a[2]<len(h[1]):
   b=h[1][a[2]];d=b[0][:1];e=b[0][1:]
   if d==b'>':aK(b[3])
   elif d==b'!'or d==b'o':
    if b[3]:aj([b'c',a[1],0,am(b[3],21),(a[1],e)])
    else:ao(b'a',a[1],e,b'')
   elif d==b'x':b[2]=b'0'if b[2]==b'1'else b'1';ao(b'a',a[1],e,b[2])
   elif d==b'#':f=b[3].split(b',');aj([b'n',a[1],b[1],ae(b[2]),(ae(f[0]),ae(f[1],100),ae(f[2],1)),e,0,ae(b[2]),f[3]if len(f)>3 else b''])
   elif d==b'<':ap()
   elif d==b'T':aj([b't',a[1],2,bytearray(b[2]),b[3],e])
 elif c==b'n':b=a;G.a.pop();ao(b'a',b[1],b[5],b'%d'%b[3])
 elif c==b't':
  g=ar[a[2]]
  if g==1:G.a.pop();ao(b'a',a[1],a[5],bytes(a[3]))
  elif g==2:
   if a[3]:a[3]=a[3][:-1]
  elif len(a[3])<64:a[3].append(g)
 elif c==b'c':
  G.a.pop()
  if a[2]:
   if a[1]is None:G.A=now()
   else:ao(b'a',a[4][0],a[4][1],b'')
 elif c==b'q':G.y[2]=not G.y[2]
 elif c==b'v':ap()
 elif c==b'r':ah(b'k',b'c')
def aJ():
 a=af()
 if a[0]==b't'and a[3]:a[3]=a[3][:-1]
 elif a[0]==b'n':ap();ah(b'e',a[1],a[5],b'%d'%a[7])
 elif a[0]==b'h'and a[2]and G.d:ax(a,0,-128)
 else:ap()
def aS(a,b):
 c=G.p;FB.rect(a,b,13,7,1);FB.vline(a+13,b+2,3,1)
 if c:
  e=min(9,(c[1]*9+500)//1000)
  if e:FB.fill_rect(a+2,b+2,e,3,1)
  d=b'%d'%((c[1]+5)//10);ac(d,a-1-5*len(d),b);return a-2-5*len(d)
 ac(b'?',a+4,b);return a-2
def ak(f):
 a=aS(114,0)
 if G.v>=0:
  a-=10
  if G.v==5:ac(b'AP',a-1,0);a-=1
  else:
   for b in range(4):
    d=1+b*2
    if b<G.v:FB.fill_rect(a+b*2,7-d,1,d,1)
    else:FB.pixel(a+b*2,6,1)
  a-=3
 if G.w:c=b'%d'%G.w;a-=5*len(c);ac(c,a,0);a-=3
 if G.s:a=a-5*len(G.s);ac(G.s,a,0);a-=3
 if G.o and diff(now(),G.o)>180:G.j=True;a-=6;b=diff(now(),G.o)//90%4;FB.fill_rect(a+(0,3,3,0)[b],(1,1,4,4)[b],2,2,1);a-=2
 e=max(0,a//5);ac(f[:e],0,0);FB.hline(0,9,128,1)
def aB(i,a):
 d=G.r.get(i)
 if not d:aa(b'...',a+55,30);return
 h=d[1];b=d[3]
 if h==b'a':
  aw(b[0],a,12)
  if len(b)>3:ac(b[3],a+127-5*len(b[3]),13)
  if len(b)>4:ac(b[4],a+127-5*len(b[4]),24)
  c=b[1];aa(c,a+(aE(c,128,6,G.h)if not a else 0),37);ac(b[2][:25],a,52)
 elif h==b'b':
  g=G.p
  if g:aw(b'%d%%'%((g[1]+5)//10),a,13);FB.rect(a+58,15,60,19,1);FB.fill_rect(a+118,20,3,9,1);j=56*min(1000,g[1])//1000;FB.fill_rect(a+60,17,j,15,1)
  else:aa(b'Jauge absente',a,18)
  aa(b[0][:21],a,38);ac(b[1][:25],a,52)
 elif h==b'g':
  e=12
  for f in range(0,len(b)-2,3):ac(b[f][:6],a,e+1);aq(a+32,e,56,9,ae(b[f+1]));ac(b[f+2],a+128-5*len(b[f+2]),e+1);e+=12
 else:
  if d[2]:FB.blit(d[2],a+1,18,0)
  c=b[0]
  if len(c)<=14 or a:aa(c[:14],a+40,12)
  else:
   aa(c,40+aE(c,88,6,G.h),12);FB.fill_rect(34,11,5,14,0)
   if d[2]:FB.fill_rect(0,11,39,14,0);FB.blit(d[2],1,18,0)
  e=28
  for c in b[1:5]:ac(c[:18],a+40,e);e+=9
def aZ(a):
 t=G.g.get(a[1])
 if not t:aa(b'Chargement...',25,30);return
 s=t[1];h=len(s)
 if not h:aa(b'Vide',52,30);return
 a[2]=min(a[2],h-1);i=a[2];g=a[3]
 if i*13*16<g:g=i*13*16
 elif(i*13+13)*16>g+52*16:g=(i*13+13-52)*16
 g=max(0,min(g,max(0,h*13-52)*16))
 if g!=a[3]:j=g-a[3];a[3]=g if abs(j)<24 else a[3]+j*7//16;G.j=True
 k=i*13*16
 if a[4]!=k:j=k-a[4];a[4]=k if abs(j)<24 else a[4]+j*9//16;G.j=True
 o=a[3]//16;v=11+a[4]//16-o;p=124 if h>4 else 128;q=o//13
 for n in range(q,min(h,q+6)):
  l=s[n];b=11+n*13-o;f=l[0][:1];e=p-6;c=l[2]
  if f==b'x':e-=20
  elif f==b'>':e-=6*len(c)+(12 if c else 8)
  elif f==b'o':e-=10
  elif f!=b'T'and c:
   if f==b'#':u=l[3].split(b',');c=c+(u[3]if len(u)>3 else b'')
   e-=6*len(c)+6
  e=max(24,e);m=l[1]
  if n==i and len(m)*6>e and a[4]==k:aa(m,4+aE(m,e,6,G.h),b);FB.fill_rect(0,b,4,13,0);FB.fill_rect(4+e,b,128,13,0)
  else:aa(m[:e//6],4,b)
  d=p-3
  if f==b'x':
   w=c==b'1';FB.rect(d-17,b+2,17,9,1)
   if w:FB.fill_rect(d-9,b+4,7,5,1)
   else:FB.rect(d-15,b+4,7,5,1)
  elif f==b'>':
   FB.line(d-4,b+3,d-1,b+6,1);FB.line(d-1,b+6,d-4,b+9,1)
   if c:aa(c,d-9-6*len(c),b)
  elif f==b'o':
   FB.rect(d-8,b+2,8,8,1)
   if c==b'1':FB.fill_rect(d-6,b+4,4,4,1)
  elif f!=b'T'and c:aa(c,d-6*len(c),b)
 FB.fill_rect(0,0,128,11,0);aY(0,v,p,13)
 if h>4:r=max(6,53*4//h);FB.vline(126,11,53,0);FB.fill_rect(126,11+(53-r)*i//max(1,h-1),2,r,1)
@micropython.viper
def aW(f:ptr8,i:int,h:int,d:int,e:int):
 a=d>>3
 while a<=(e-1)>>3:
  c=255
  if a*8<d:c&=255<<(d-a*8)
  if a*8+8>e:c&=255>>(a*8+8-e)
  b=a*128+i;g=b+h
  while b<g:f[b]=f[b]^c;b+=1
  a+=1
def aY(b,a,d,c):
 e=max(11,a);f=min(64,a+c)
 if e<f:
  aW(al,b,d,e,f)
  for h,g in((b,a),(b+d-1,a),(b,a+c-1),(b+d-1,a+c-1)):
   if 11<=g<64:FB.pixel(h,g,0)
def a3(d,a=None):
 a=len(d)*12+6;b=64-a;FB.fill_rect(0,b-1,128,a+1,0);FB.rect(0,b,128,a,1)
 for e,c in enumerate(d):aa(c,max(4,64-3*len(c)),b+3+e*12)
def aU(d):
 i=bytes(d[3]);j=i[-20:];a=aa(j,2,13);FB.vline(a,14,10,1);FB.hline(0,26,128,1);h=len(ar)
 for b in range(-5,6):
  e=ar[(d[2]+b)%h];a=61+b*13+(4 if b>0 else-4 if b<0 else 0);g=b'OK'if e==1 else b'\x80'if e==2 else b'_'if e==32 else bytes((e,))
  if b==0:aI(54,30,20,18);aa(g,64-3*len(g),33,1)
  else:aa(g,a-3*(len(g)-1),33)
 c=0
 while c<3 and d[2]>=az[c+1]:c+=1
 for f in range(4):
  a=6+f*31
  if f==c and d[2]>1:FB.fill_rect(a-2,53,19,10,1)
  ac(aQ[f],a,54,f==c and d[2]>1)
def a6():
 G.j=False;FB.fill(0);l=now()
 if G.k:
  for a,c in enumerate(G.k):aa(c,64-3*len(c),18+a*13)
  if G.L:G.j=True;a=diff(l,G.h)//12%176;FB.fill_rect(max(0,a-48),60,min(48,a,176-a),2,1)
  return
 b=af();e=b[0]
 if not G.f and e!=b'c':
  aw(b'%d%%'%((G.p[1]+5)//10)if G.p else b'-',0,0);k=am(G.I,21)
  for a,c in enumerate(k[:2]):aa(c,0,28+a*12)
  a=diff(l,G.h)//12%176;FB.fill_rect(max(0,a-48),60,min(48,a,176-a),2,1);G.j=True
 elif e==b'h':
  d=len(G.d)
  if d:
   b[2]%=d;j=G.d[b[2]]
   if G.m:
    u=1 if G.m>0 else-1;aB(j,G.m);aB(G.d[G.M%d],G.m-128*u);FB.fill_rect(0,0,128,11,0);G.m=G.m*9//16 if abs(G.m)>6 else 0
    if G.m<0 and G.m>-7:G.m=0
    G.j=True
   else:aB(j,0);FB.fill_rect(0,0,128,11,0)
   i=G.r.get(j);ak(i[0]if i else b'')
   if b[2]:r=128//(d-1);FB.hline((b[2]-1)*r,63,r,1)
  else:ak(b'PiKVM');aa(b'Chargement...',25,30)
 elif e==b'm':aZ(b);o=G.g.get(b[1]);ak(o[0]if o else b'')
 elif e==b'n':ak(b[2]);q=b'%d'%b[3];h=aw(q,64-6*len(q)-3*len(b[8]),16);aa(b[8],h+2,26);n,w,y=b[4];aq(4,48,120,10,100*(b[3]-n)//max(1,w-n))
 elif e==b't':aU(b);ak(b[4])
 elif e==b'c':
  for a,c in enumerate(b[3][:4]):aa(c,64-3*len(c),1+a*12)
  for a,c in enumerate((b'Non',b'Oui')):
   if b[2]==a:aI(8+a*58,50,54,14)
   else:FB.rect(8+a*58,50,54,14,1)
   aa(c,26+a*58,51,b[2]==a)
 elif e==b'q':
  f=G.y;d=f[0];g=d*2 if d*2<=64 else 64;p=(64-g)//2
  if f[2]:FB.fill_rect(0,0,64,64,1)
  i=0 if f[2]else 1
  for m in range(d):
   t=m*g//d;v=(m+1)*g//d-t;x=f[1][m]
   for h in range(d):
    if x>>(d-1-h)&1:s=h*g//d;FB.fill_rect(p+s,p+t,(h+1)*g//d-s,v,i)
  for a,c in enumerate(f[3][:7]):ac(c[:12],68,1+a*9)
 elif e==b'v':
  for a,c in enumerate(b[3][b[2]:b[2]+5]):ac(c,0,13+a*10)
  if len(b[3])>5:FB.fill_rect(126,11+43*b[2]//(len(b[3])-5),2,10,1)
  ak(b[1])
 elif e==b'r':
  ak(b[1])
  for a,c in enumerate(b[3][:5]):ac(c,0,13+a*10)
 if G.t is not None:FB.fill_rect(0,44,128,20,0);FB.rect(0,45,128,19,1);ac(b'Luminosit\x83',4,47);aq(4,55,120,7,G.b[0])
 if G.e:
  k=am(G.e[1],20)[:2];FB.fill_rect(2,14,124,46,0);FB.rect(3,15,122,44,1)
  for a,c in enumerate(k):aa(c,64-3*len(c),18+a*12)
  if G.e[0]>=0:aq(10,47,108,8,G.e[0])
  else:a=diff(l,G.h)//14%140;FB.fill_rect(10+max(0,a-32),49,min(32,a,140-a),3,1);G.j=True
 elif G.n:a3(G.n[1])
 if G.q>1200:
  FB.fill_rect(0,0,128,64,0)
  if G.q>=10000:aa(b'Annul\x83',46,26)
  elif G.q>=3000:aa(b'Rel\x86che pour',31,18);aa(b'\x83teindre',41,31)
  else:aa(b'Garde appuy\x83',31,18);aa(b'pour \x83teindre',25,31);aq(14,50,100,8,(G.q-1200)//18)
  G.j=True
def a5(c,b):
 G.c=True
 if c==b'S':a=b.split(ag);G.c=(a[0],ae(a[1],-1),a[2])!=(G.J,G.v,G.s);G.J=a[0];G.v=ae(a[1],-1);G.s=a[2];return
 if c!=b'c'and c!=b'C'and c!=b'H':G.o=0
 if c==b'H':
  j=[ae(f)for f in b.split(b',')]
  if len(j)>=8:
   u=j[5]!=G.b[5];G.b[:len(j)]=j;ad[3]=j[4]
   if u:G.D=True
   aC(j[0])
 elif c==b'W':G.E=[ae(f)for f in b.split(b',')]
 elif c==b'C':
  o=G.d[G.a[0][2]%len(G.d)]if G.d else None;G.d=[f for f in b.split(ag)if f]
  if o in G.d:G.a[0][2]=G.d.index(o)
  for f in list(G.r):
   if f not in G.d:del G.r[f]
 elif c==b'c':
  a=b.split(ag);h=G.r.get(a[0]);k=None
  if len(a[3])==64:
   if h and h[4]==a[3]:k=h[2]
   else:
    s=framebuf.FrameBuffer(bytearray(binascii.unhexlify(a[3])),16,16,framebuf.MONO_VLSB);k=framebuf.FrameBuffer(bytearray(128),32,32,framebuf.MONO_VLSB)
    for d in range(256):
     if s.pixel(d&15,d>>4):k.fill_rect((d&15)*2,(d>>4)*2,2,2,1)
  G.r[a[0]]=(a[1],a[2],k,a[4:],a[3])
 elif c==b'M':
  q=b.split(aA);g,t=q[0].split(ag);l=[]
  for i in q[1:]:
   i=i.split(ag)
   while len(i)<4:i.append(b'')
   l.append(i)
  l.append([b'<',b'\xa0 Retour',b'',b'']);v=[e[1]for e in G.a]+G.d
  if g not in G.g and len(G.g)>14:
   for f in list(G.g):
    if f not in v:
     del G.g[f]
     if len(G.g)<12:break
  h=G.g.get(g)
  for e in G.a:
   if e[0]==b'm'and e[1]==g and h and e[2]<len(h[1]):
    r=h[1][e[2]][0][1:]
    for d,i in enumerate(l):
     if i[0][1:]==r:e[4]+=(d-e[2])*13*16;e[2]=d;break
  G.g[g]=(t,l)
 elif c==b'X':G.g.pop(b,None)
 elif c==b'G':
  p=b[:1];g=b[1:]
  while af()[0]in(b'c',b'n',b't'):G.a.pop()
  if p==b'h':G.a=G.a[:1]
  elif p==b'b':ap()
  else:
   for d,e in enumerate(G.a):
    if e[0]==b'm'and e[1]==g:G.a=G.a[:d+1];break
   else:aj([b'm',g,0,0,0])
  G.h=now()
 elif c==b'T':G.e=None;G.n=(now(),am(b[1:],20)[:4],4500 if b[:1]==b'!'else 2200);ay()
 elif c==b'B':
  a=b.split(ag)
  if len(a)<2:G.e=None
  else:
   if not G.e:G.h=now()
   G.e=(ae(a[0],-1),a[1])
 elif c==b'Q':
  a=b.split(ag);m=ae(a[0]);n=(m+7)//8*2;G.y=[m,[int(a[2][d*n:d*n+n],16)>>(n*4-m)for d in range(m)],a[1]==b'1',a[3:]]
  if af()[0]!=b'q':aj([b'q',b'',0,0,0])
 elif c==b'V':
  a=b.split(aA)
  if af()[0]==b'v':G.a.pop()
  aj([b'v',a[0],0,a[1:],0])
 elif c==b'R':
  a=b.split(aA)
  if af()[0]==b'r':G.a.pop()
  aj([b'r',a[0],0,a[1:],0])
 elif c==b'P':G.k=am(b[1:],21)if b else None;G.L=b[:1]==b'1';G.h=now();ay()
 elif c==b'L':G.x=ae(b);G.u=255 if G.x else 0
 elif c==b'I':G.C.append(b)
def aC(a):G.G=8+(max(1,a)-1)*92//99
def ay():
 G.H=now()
 if G.i:G.i=0;aC(G.b[0]);G.c=True
def run(a,e,d,f):
 b=main(a,e,d)
 while b:
  try:os.rename('next32.py','trial32.py');os.sync();sys.modules.pop('trial32',None);trial32=None;gc.collect();import trial32;b=trial32.main(a,a4,1)
  except Exception as c:
   sys.print_exception(c);a.value(1)
   if isinstance(c,MemoryError)and'trial32.py'in os.listdir():os.rename('trial32.py','next32.py')
   b=main(a,a0,d)
def a0():pass
def a4():os.rename('trial32.py','active32.py');os.sync()
def main(W,ZM,L):
 from neopixel import NeoPixel;ZY=NeoPixel(Pin(16,Pin.OUT),1);R=[0,0,0];ZX=now();G.G=80;G.D=False;G.q=0;G.A=None;G.C=[];G.u=0;G.L=False;G.I=b'D\x83marrage du PiKVM';aM();ad[0]=(PA.value()<<1)|PB.value();ad[1]=ad[2]=0
 for ZE in(PA,PB):ZE.irq(handler=a2,trigger=Pin.IRQ_RISING|Pin.IRQ_FALLING,hard=True)
 ab[0]=0;ab[1]=now();au.irq(handler=a1,trigger=Pin.IRQ_RISING|Pin.IRQ_FALLING,hard=True);v=UART(0,baudrate=115200,bits=8,parity=None,stop=1,tx=Pin(12),rx=Pin(13),timeout=0,rxbuf=4096,txbuf=2048);UA[0]=v;P=binascii.hexlify(os.urandom(3));n=None;l=None;Q=0
 def E(*ZO):n.writeto(l,bytes((0,)+ZO))
 def ZH():
  nonlocal n,l,Q;Q+=1
  if Q%4==3:n=SoftI2C(sda=Pin(6),scl=Pin(7),freq=100000,timeout=5000)
  else:n=I2C(1,sda=Pin(6),scl=Pin(7),freq=400000 if Q%4!=2 else 100000)
  for l in(0x3c,0x3d):
   try:
    A=G.b[5];E(0xae,0xd5,0xf0,0xa8,63,0xd3,0,0x40,0x8d,0x14,0x20,0,0xa0 if A else 0xa1,0xc0 if A else 0xc8,0xda,0x12,0x81,80,0xd9,0xf1,0xdb,0x30,0x2e,0xa4,0xa6)
    for a in range(1024):aH[a]=al[a]^255
    return
   except OSError:pass
  l=None
 def ZJ():
  try:
   ZQ=int.from_bytes(n.readfrom_mem(0x36,2,2),'big')*10//128;ZS=int.from_bytes(n.readfrom_mem(0x36,4,2),'big')*10//256;ZP=int.from_bytes(n.readfrom_mem(0x36,8,2),'big');B=0
   if ZP&0xfff0==0x10:B=int.from_bytes(n.readfrom_mem(0x36,0x16,2),'big');B=B-65536 if B>32767 else B
   if 2000<=ZQ<=4400 and ZS<=1100:return ZQ,min(1000,ZS),B,ZP
  except(OSError,AttributeError):pass
  return None
 c=None;g=None;Z8=False
 def r(ZF):v.write(aX(ZF))
 def ZD(q):
  nonlocal c,g,Z8;p,e=q[:2]
  if len(e)!=8 or len(binascii.unhexlify(e))!=4:return
  if p=='PING34':r('PONG34,'+e)
  elif p=='INFO32':r('STATE32,%s,%d,%d,%d,%d,%d,%d'%(e,au.value(),an.value(),W.value(),g is not None,1,L))
  elif p=='ARM32':
   if(g is None and c is None and not au.value()and j==0 and not an.value()and diff(now(),K)>250):
    H=disable_irq()
    try:ab[0]=0;ab[1]=now();g=now()
    finally:enable_irq(H)
    r('ARMED32,'+e)
  elif p=='RELOAD32':
   if g is None and c is None and'next32.py'in os.listdir():r('OK32,'+e);Z8=True
  elif p=='CANCEL32':g=None;c=None;r('OK32,'+e)
  elif g is not None:return
  elif p=='BEGIN32':
   O=int(q[2])
   if not 1<=O<=65536 or len(q[3])!=64:return
   c=[O,q[3],open('new32.tmp','wb'),now(),0,hashlib.sha256(),q[4]if len(q)>4 else''];r('OK32,'+e)
  elif c is not None and p=='DATA32':
   x=binascii.unhexlify(q[3]);J=int(q[2]);c[3]=now()
   if J==c[4]and J+len(x)<=c[0]:
    if J==0 and not x.startswith(b'# PIKVM-APP32\n'):c=None;return
    c[2].write(x);c[5].update(x);c[4]+=len(x);G.e=(c[4]*100//c[0],b'Mise \x84 jour');G.c=True
   elif J+len(x)!=c[4]:return
   r('OK32,'+e)
  elif c is not None and p=='END32':
   O,U,u,ZC,ZI,M,ZB=c;u.close();c=None;G.e=None
   if ZI!=O or binascii.hexlify(M.digest()).decode()!=U:return
   M=hashlib.sha256()
   with open('new32.tmp','rb')as u:
    while 1:
     f=u.read(512)
     if not f:break
     M.update(f)
   if binascii.hexlify(M.digest()).decode()!=U:return
   os.rename('new32.tmp','next32.py');os.sync();r('SAVED32,'+e+','+U)
 s=b'';C=an.value();K=now();j=C;D=not C;z=None;w=False;Y=None;Z=0;h=8;Z2=now();ZR=now();S=-1;Z3=L!=1;Z4=now();Z6=now();V=None
 while True:
  b=now();ZT=an.value()
  if ZT!=C:C=ZT;K=b
  t=False
  if C!=j and diff(b,K)>=12:
   j=C
   if j:z=b;w=False
   else:
    if D and z is not None:
     F=diff(b,z)
     if 3000<=F<10000 and G.q:
      if G.f:G.o=b;ah(b'P')
      else:aj([b'c',None,0,am(b'Le Pi ne r\x83pond pas. Couper le courant ?',21),None])
     elif not w:t=True
    D=True;z=None;G.q=0;G.c=True
  T=False;H=disable_irq()
  try:
   if(ab[0]==3 and au.value()and diff(now(),ab[1])>=160 and j==0 and an.value()==0 and diff(now(),K)>=40):
    ab[0]=4
    if g is not None and 0<=diff(now(),g)<180000:W.value(0);T=True
  finally:enable_irq(H)
  if G.A is not None and not G.f and j==0 and diff(b,G.A)>400:W.value(0);T=True
  while T:wait(1000)
  if g is not None:
   if diff(b,g)>=180000:g=None;G.k=None
   elif ab[0]in(1,2,3)and diff(b,ab[1])<200:wait(2);continue
  if c is not None and diff(b,c[3])>=15000:c[2].close();c=None;G.e=None;G.c=True
  H=disable_irq();m=ad[2];ad[2]=0;enable_irq(H)
  if G.b[3]:m=-m
  while G.C:
   a=G.C.pop(0)
   if a[:1]==b'r':m+=ae(a[1:])
   elif a==b'c':t=True
   elif a==b'l':ay();aJ();G.c=True
  if m or t or(j and D):
   if G.i:m=0;t=False;w=True
   ay()
  ZW=G.f or af()[0]==b'c'
  if G.k or G.e or not ZW:m=0;t=t and G.k is None and af()[0]==b'c'
  if m:
   G.n=None;Z1=diff(b,ZR)//abs(m);ZR=b;I=m;G.B=Z1
   if Z1<28 and af()[0]in(b'm',b't',b'v'):
    d=af()
    if d[0]!=b'm'or len(G.g.get(d[1],(0,()))[1])>9:I=m*3
   if j:w=True
   a7(I,j and D);G.c=True
  if t:
   if G.n:G.n=None
   else:aT()
   G.c=True
  if j and D and z is not None:
   F=diff(b,z)
   if F>=500 and not w and ZW and not G.k:w=True;aJ();G.c=True;G.holdable=True
   if F>1200 and not G.k and(not w or getattr(G,'holdable',False)):G.q=F;G.c=True
  elif not j:G.holdable=False
  d=af()
  if d[0]==b'n'and d[6]and diff(b,Z6)>120:d[6]=0;Z6=b;ah(b'e',d[1],d[5],b'%d'%d[3])
  I=v.any()
  if I:
   s+=v.read(I)or b''
   while 1:
    a=s.find(b'\n')
    if a<0:break
    N=s[:a];s=s[a+1:]
    try:
     if N[:1]==b'\x01':
      y=N[1:-8]
      if aN(y)!=N[-8:]:continue
      G.K=b
      if y[:1]==b'k':
       if G.l and G.l[0][1:3]==y[1:3]:
        G.l.pop(0)
        if G.l:G.z=b;ai(G.l[0])
       continue
      e=y[:2];ZZ=y[2:3]
      if e!=G.N or ZZ==b'H':a5(ZZ,y[3:]);G.N=e
      ai(b'K'+e)
      if not G.f:G.f=True;G.O=b;G.k=None;G.c=True
     else:
      Z9,Z5=N.split(b'*')
      if len(Z9)<=700 and len(Z5)==2 and sum(Z9)&255==int(Z5,16):ZD(Z9.decode().split(','))
    except(ValueError,UnicodeError,IndexError,OSError,KeyError,TypeError)as ZK:print('trame',repr(ZK))
   if len(s)>6000:s=b''
  if Z8:v.flush();v.deinit();return True
  if G.l and diff(b,G.z)>250:G.z=b;ai(G.l[0])
  if V is None or(not(G.f and G.d)and diff(b,V)>1000):V=b;ai(b'N'+ag.join((VER,b'%d'%L,P)))
  if G.f and diff(b,G.K)>6000 and c is None:Z0=G.k;ZN=G.p;ZL=G.b;aM();G.b=ZL;G.p=ZN;G.k=Z0 if g is not None else None;G.I=b'Red\x83marrage du Pi...'if Z0 else b'Liaison avec le Pi perdue';P=binascii.hexlify(os.urandom(3))
  if not Z3 and G.f and l is not None and diff(b,G.O)>15000:Z3=True;ZM();L=2;P=binascii.hexlify(os.urandom(3));ai(b'N'+ag.join((VER,b'2',P)))
  if Y is None or diff(b,Y)>=2000 or G.i!=Z:
   Y=b;Z=G.i
   if l is None or G.D:G.D=False;ZH();h=0;S=-1;G.P=True
   f=ZJ()
   if f!=G.p:G.p=f;G.c=True
   if G.f:ai(b'b%d,%d,%d,%d'%f if f else b'b');ai(b'z%d'%Z)
   ZG=l is None or(f is not None and f[1]<100 and f[2]<=0)
  if diff(b,ZX)>=30:
   ZX=b;i=G.E if G.f and G.E else(12,0,0,0,0)if ZG else(0,3,0,0,0)if G.f else(5,2,0,0,0);u=i[3];k=256
   if not G.b[6]or(i[4]and G.i==2):k=0
   elif u==1:k=b%3000;k=min(k,3000-k);k=k*k*256//2250000
   elif u==2:k=256 if b%800<400 else 0
   elif u==3:ZV=max(i[:3]);a=(b>>3)%768;i=[0,0,0];i[a>>8]=(255-(a&255))*ZV//255;i[((a>>8)+1)%3]=(a&255)*ZV//255
   i=[(i[a]*k>>8)-R[a]for a in range(3)]
   if any(i):
    for a in range(3):R[a]+=i[a]if abs(i[a])<4 else i[a]//3
    ZY[0]=R;ZY.write()
  X=diff(b,G.H)//1000;d=af();a=0
  if d[0]==b'h'and d[2]and G.f and not G.e and G.b[8]:
   a=max(0,G.b[8]-X)
   if not a:ax(d,0,-128)
  if a!=G.w:G.w=a;G.c=True
  if G.f and not G.e and not G.k and d[0]not in(b'q',b'r'):
   if G.b[2]and X>=G.b[2]and G.i<2:G.i=2
   elif G.b[1]and X>=G.b[1]and not G.i:G.i=1;G.G=8
  if G.n and diff(b,G.n[0])>G.n[2]:G.n=None;G.c=True
  if G.t is not None and diff(b,G.t)>1200:G.t=None;G.c=True
  if G.o and diff(b,G.o)>15000:G.o=0;G.c=True
  if(G.c or(G.j and h>7 and diff(b,Z2)>=16))and G.i<2:G.c=False;Z2=b;a6();h=0
  if l is not None:
   try:
    o=1000 if G.i==2 else G.G
    if o!=S and h>7:
     if o==1000:E(0xae)
     else:a=1+o*14//100;E(0xd9,a<<4|16-a,0xdb,0 if o<15 else 0x20 if o<40 else 0x30,0x81,max(o,o*o*255//10000));E(0xaf)
     S=o
    while h<8:
     A=aF(al,aH,h*128)
     if A>=0:
      Z7=A>>8;f=A&255;E(0x21,Z7,f,0x22,h,h);ZU=h*128;n.writeto(l,b'\x40'+memoryview(al)[ZU+Z7:ZU+f+1])
      if G.x:G.u|=1<<h
      h+=1;break
     h+=1
   except OSError:l=None
  if h>7:
   if G.x and G.u and v.txdone():
    for a in range(8):
     if G.u>>a&1:G.u&=~(1<<a);ai(b'm%d'%a+binascii.b2a_base64(memoryview(al)[a*128:a*128+128])[:-1]);break
   elif not G.j and not G.c:
    if diff(b,Z4)>3000:Z4=b;gc.collect()
    wait(3)
