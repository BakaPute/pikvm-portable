# PIKVM-APP32
import os,gc,sys,framebuf,binascii,micropython
import hashlib
from machine import Pin,I2C,SoftI2C,UART,disable_irq,enable_irq
from time import ticks_ms as now,ticks_diff as diff,sleep_ms as ao
VER=b'4.4'
SEP=b'\x1f'
ITEM=b'\x1e'
PA=Pin(3,Pin.IN,Pin.PULL_UP)
PB=Pin(4,Pin.IN,Pin.PULL_UP)
BTN=Pin(5,Pin.IN,Pin.PULL_UP)
LIVE=Pin(11,Pin.IN,Pin.PULL_DOWN)
TR=(0,-1,1,0,1,0,0,-1,-1,0,0,1,0,1,-1,0)
ENC=[3,0,0,4]
def bk(pin):
 s=(PA.value()<<1)|PB.value()
 a=ENC[1]+TR[4*ENC[0]+s]
 ENC[0]=s
 if s==3:
  if a>=2 or(a>0 and ENC[3]==2):
   ENC[2]-=1
  elif a<=-2 or(a<0 and ENC[3]==2):
   ENC[2]+=1
  a=0
 elif s==0 and ENC[3]==2:
  if a>0:
   ENC[2]-=1
  elif a<0:
   ENC[2]+=1
  a=0
 ENC[1]=a
SIG=[0,0,0,0]
def bl(pin):
 t=now()
 d=diff(t,SIG[1])
 SIG[1]=t
 if pin.value():
  if SIG[0]==2 and 75<=d<=145:
   SIG[3]=d
   SIG[0]=3
  else:
   SIG[0]=1 if d>=250 else 0
 elif SIG[0]==1 and 75<=d<=145:
  SIG[2]=d
  SIG[0]=2
 else:
  SIG[0]=0
BUF=bytearray(1024)
OLD=bytearray(1024)
FB=framebuf.FrameBuffer(BUF,128,64,framebuf.MONO_VLSB)
PAL=framebuf.FrameBuffer(bytearray(b'\x01'),2,1,framebuf.MONO_HLSB)
PAL.pixel(0,0,1)
PAL.pixel(1,0,0)
F6=binascii.a2b_base64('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')
F5=binascii.a2b_base64('AAAAAAAAAF8AAAAHAAcAJH4kfiRESv8yAMYwDGMAME5ZJlAAAAcAAAA8QoEAAIFCPABUODhUABAQfBAQAIBgAAAQEBAQAAAAQAAAwDAMAwA8Uko8AABEfkAAZFJSTAAkQko0AB4QfBAATkpKMgA8SkowAAZiEg4ANEpKNAAMUlI8AAAASAAAAIBoAAAAGCRCACgoKCgAAEIkGAACUQkGADxCWlwAfBISfAB+Sko0ADxCQkIAfkJCPAA8SkpCAHwSEgIAPEJKegB+CAh+AABCfkIAQEI+AgB+CAh2AD5AQEAAfgwMfgB+DDB+ADxCQjwAfhISDAA8QsK8AH4SEmwAREpKMgACAn4CAj5AQH4AHmBgHgB+MDB+AGYYGGYATlBQPgBiUkpGAAD/gYEAAwwwwAAAgYH/AAgEAgQIgICAgAAAAQIAACBUVHgAf0REOAA4REREADhERH8AOFRUXAAIfgkBAJikpFwAfwQEeAAACHpAAICAegAAfxAoRAAAP0BAAHwYGHwAfAQEeAA4REQ4APwkJBgAGCQk/AB4BAQMAEhUVCQABD9EQAA8QEB8ABxgYBwAfDAwfABkGBhkAJygoHwARGRUTAAYfoGBAAAA/wAAgYF+GAAQCBAQCAgcPggICAgqHAggACAAIDhUVl0AIFVWeAA4VVZcACBWVXoAOFZVXgA4VlReACBWVHoAAAp5QgAACnhCADhGRToAOEZEOgA8QUJ8ADxCQX4APEJAfgA4RMREADhUVUUAOFVVRAA4VVVFAHgFBXgAeAUFeQAARX1FADhFRTkAPEFBfQA8QsJCAAQKCgQAAAgUCBQUCBQIAAAACAAACBwqIgAIHCoICAgEPgQICBA+EAgAHBwcAA==')
F12=binascii.a2b_base64('AMDgMBAQEBAw4MAAAP//YDAYDAYD//8AAAEDBgQEBAQGAwEAAADAYDDw8AAAAAAAAAAAAAD//wAAAAAAAAAEBAQHBwQEBAAAAEBgMBAQEBAw4MAAAAAAgMBgMBgMBwMAAAYHBQQEBAQEBgYAAEBgMBAQEBAw4MAAAAAAAAQEBAQO+/EAAAEDBgQEBAQGAwEAAPDwAAAAAICAAAAAAH9/QEBAQP//QEAAAAAAAAAAAAcHAAAAAPDwEBAQEBAQMDAAAAcHBAQEBAQM+PAAAAEDBgQEBAQGAwEAAMDgMBAQEBAQMCAAAP//BAQEBAQM+PAAAAEDBgQEBAQGAwEAADAwEBAQEBAQ8PAAAAAAAODwGAwGAwEAAAAAAAcHAAAAAAAAAMDgMBAQEBAw4MAAAPH7DgQEBAQO+/EAAAEDBgQEBAQGAwEAAMDgMBAQEBAw4MAAAAcPGBAQEBAQ//8AAAIGBAQEBAQGAwEAAIDAQMCAAIDgYAAAAAEDguN5nsdBwIAAAAAGBwEAAQMCAwEAAAAAAAAAAAAAAAAAAAAAAAAMDAAAAAAAAAAAAAAGBgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGBgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEBgPBwAAAAAAAPDwAAAAAAAA8PAAAD//wAAAAADA/z8AAAAAAQMGBgMBAAAAAAAAAAAAAAAAAAAAAAAQEBAQEBAQEAAAAAAAAAAAAAAAAAAAAPDwAAAAAAAAAAAAAP//AQEBAQED/vwAAAcHAAAAAAAABwcAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')
BIG=b'0123456789%:.,V-h '
G6={}
G5={}
G12={}
@micropython.viper
def bu(a:ptr8,b:ptr8,o:int)->int:
 i=0
 while i<128 and a[o+i]==b[o+i]:
  i+=1
 if i==128:
  return-1
 j=127
 while a[o+j]==b[o+j]:
  j-=1
 k=i
 while k<=j:
  b[o+k]=a[o+k]
  k+=1
 return i<<8|j
def bd(cache,data,w,h,c):
 n=w*(h//8)
 g=framebuf.FrameBuffer(bytearray(data[c*n:c*n+n]),w,h,framebuf.MONO_VLSB)
 cache[c]=g
 return g
def ad(s,x,y,inv=0):
 for c in s:
  if x>127:
   break
  if x>-6 and c!=32:
   c=c-32 if c<127 else c-33
   g=G6.get(c)or bd(G6,F6,6,16,c)
   if inv:
    FB.blit(g,x,y,1,PAL)
   else:
    FB.blit(g,x,y,0)
  x+=6
 return x
def af(s,x,y,inv=0):
 for c in s:
  if x>127:
   break
  if x>-5 and c!=32:
   c=c-32 if c<127 else c-33
   g=G5.get(c)or bd(G5,F5,5,8,c)
   if inv:
    FB.blit(g,x,y,1,PAL)
   else:
    FB.blit(g,x,y,0)
  x+=5
 return x
def big(s,x,y):
 for c in s:
  i=BIG.find(bytes((c,)))
  if c==58 or c==46 or c==44:
   x-=3
  if i>=0 and c!=32:
   FB.blit(G12.get(i)or bd(G12,F12,12,24,i),x,y,0)
  x+=9 if c in(58,46,44)else 12
 return x
def box(x,y,w,h,c=1):
 FB.fill_rect(x+1,y,w-2,h,c)
 FB.fill_rect(x,y+1,w,h-2,c)
def bar(x,y,w,h,pct):
 FB.rect(x,y,w,h,1)
 n=(w-4)*max(0,min(100,pct))//100
 if n:
  FB.fill_rect(x+2,y+2,n,h-4,1)
def be(s,width,cw,t0):
 a4=len(s)*cw-width
 if a4<=0:
  return 0
 G.ag=True
 t=diff(now(),t0)%(1600+a4*45)
 return-max(0,min(a4,(t-900)//40))
def bc(s,n):
 a8=[]
 for part in s.split(b'\n'):
  line=b''
  for word in part.split(b' '):
   while len(word)>n:
    if line:
     a8.append(line)
     line=b''
    a8.append(word[:n])
    word=word[n:]
   if line and len(line)+1+len(word)>n:
    a8.append(line)
    line=word
   else:
    line=line+b' '+word if line else word
  a8.append(line)
 return a8
def num(b,d=0):
 try:
  return int(b)
 except ValueError:
  return d
class State:
 pass
G=State()
ABC=b'\x01\x02abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -_.@!?#$%&*+=/\\:;,\'"()[]{}<>|~^`'
GROUPS=(2,28,54,64)
GNAMES=(b'abc',b'ABC',b'123',b'-_@')
def av():
 G.a1={}
 G.ab=[]
 G.ah={}
 G.aa=[[b'h',b'',0,0,0]]
 G.aj=0
 G.am=None
 G.ap=None
 G.ao=0
 G.br=b''
 G.bg=-1
 G.bh=b''
 G.ak=None
 G.a2=[80,60,300,0,4,0,1,2]
 G.cd=None
 G.ai=0
 G.ag=False
 G.bj=None
 G.ae=False
 G.b0=999
 G.b7=None
 G.bs=0
 G.aq=now()
 G.bi=now()
 G.a4=None
 G.a5=0
 G.ac=True
 G.a8=[]
 G.bq=0
 G.a6=0
 G.bt=b''
 G.qr=None
UA=[None]
def b1(txt):
 raw=txt.encode()
 return raw+b'*%02X\n'%(sum(raw)&255)
def b2(body):
 return b'%04X%04X'%(sum(body)&65535,(sum(body[:len(body)//2])*31+len(body))&65535)
def a7(body):
 UA[0].write(b'\x01'+body+b2(body)+b'\n')
def al(kind,*parts):
 G.a6=(G.a6+1)%100
 if len(G.a8)<24:
  G.a8.append(b'E%02d'%G.a6+kind+SEP.join(parts))
  if len(G.a8)==1:
   G.bq=now()
   a7(G.a8[0])
def ask(kind,*parts):
 G.ao=now()
 al(kind,*parts)
def top():
 return G.aa[-1]
def bf():
 if len(G.aa)>1:
  s=G.aa.pop()
  if s[0]==b'r':
   al(b'k',b'x')
 G.ao=0
 G.aq=now()
def a3(s):
 if len(G.aa)>12:
  G.aa.pop(1)
 G.aa.append(s)
 G.aq=now()
def a0(mid):
 a3([b'm',mid,0,0,0])
 if mid not in G.ah:
  G.ao=now()
 al(b'o',mid)
def first(items,i,step):
 return max(0,min(len(items)-1,i))
def b3(bu):
 a,b=((0,0),(40,15),(60,25),(110,45))[G.a2[7]]
 i=0 if G.b0>=a else 1 if G.b0>=b else 2
 return((1,5,10)if bu>=50 else(1,2,5))[i]
def b9(n,pressed):
 s=top()
 k=s[0]
 if k==b'h':
  if pressed:
   G.a2[0]=max(1,min(100,G.a2[0]+n*b3(99)))
   G.a4=now()
   ay(G.a2[0])
   al(b'j',b'%d'%G.a2[0])
  elif G.ab:
   c=len(G.ab)
   s[2]=(s[2]+n)%c
   G.aj=128 if n>0 else-128
   al(b'h',G.ab[s[2]])
   G.aq=now()
 elif k==b'm':
  m=G.ah.get(s[1])
  if m and m[1]:
   s[2]=first(m[1],s[2]+n*(4 if pressed else 1),n)
   G.aq=now()
 elif k==b'n':
  lo,hi,step=s[4]
  s[3]=max(lo,min(hi,s[3]+n*step*(b3(hi-lo)if step==1 else 1)))
  s[6]=1
 elif k==b't':
  if pressed:
   g=0
   while g<3 and s[2]>=GROUPS[g+1]:
    g+=1
   s[2]=GROUPS[(g+(1 if n>0 else-1))%4]
  else:
   s[2]=(s[2]+n)%len(ABC)
 elif k==b'c':
  s[2]=1 if n>0 else 0
 elif k==b'v':
  s[2]=max(0,min(max(0,len(s[3])-5),s[2]+n))
 elif k==b'r':
  al(b'k',b'%s%d'%(b'R'if pressed else b'r',n))
def b4():
 s=top()
 k=s[0]
 if k==b'h':
  if G.ab:
   a0(G.ab[s[2]%len(G.ab)])
 elif k==b'm':
  m=G.ah.get(s[1])
  if m and s[2]<len(m[1]):
   it=m[1][s[2]]
   kind=it[0][:1]
   key=it[0][1:]
   if kind==b'>':
    a0(it[3])
   elif kind==b'!'or kind==b'o':
    if it[3]:
     a3([b'c',s[1],0,bc(it[3],21),(s[1],key)])
    else:
     ask(b'a',s[1],key,b'')
   elif kind==b'x':
    it[2]=b'0'if it[2]==b'1'else b'1'
    ask(b'a',s[1],key,it[2])
   elif kind==b'#':
    r=it[3].split(b',')
    a3([b'n',s[1],it[1],num(it[2]),(num(r[0]),num(r[1],100),num(r[2],1)),key,0,num(it[2]),r[3]if len(r)>3 else b''])
   elif kind==b'<':
    bf()
   elif kind==b'T':
    a3([b't',s[1],2,bytearray(it[2]),it[3],key])
 elif k==b'n':
  it=s
  G.aa.pop()
  ask(b'a',it[1],it[5],b'%d'%it[3])
 elif k==b't':
  c=ABC[s[2]]
  if c==1:
   G.aa.pop()
   ask(b'a',s[1],s[5],bytes(s[3]))
  elif c==2:
   if s[3]:
    s[3]=s[3][:-1]
  elif len(s[3])<64:
   s[3].append(c)
 elif k==b'c':
  G.aa.pop()
  if s[2]:
   if s[1]is None:
    G.bz=now()
   else:
    ask(b'a',s[4][0],s[4][1],b'')
 elif k==b'q':
  G.qr[2]=not G.qr[2]
 elif k==b'v':
  bf()
 elif k==b'r':
  al(b'k',b'c')
def ax():
 s=top()
 if s[0]==b't'and s[3]:
  s[3]=s[3][:-1]
 elif s[0]==b'n':
  bf()
  al(b'e',s[1],s[5],b'%d'%s[7])
 elif s[0]==b'h'and s[2]and G.ab:
  s[2]=0
  G.aj=-128
  al(b'h',G.ab[0])
 else:
  bf()
def bm(x,y):
 b=G.bj
 FB.rect(x,y,13,7,1)
 FB.vline(x+13,y+2,3,1)
 if b:
  n=min(9,(b[1]*9+500)//1000)
  if n:
   FB.fill_rect(x+2,y+2,n,3,1)
  p=b'%d'%((b[1]+5)//10)
  af(p,x-1-5*len(p),y)
  return x-2-5*len(p)
 af(b'?',x+4,y)
 return x-2
def an(title):
 x=bm(114,0)
 if G.bg>=0:
  x-=10
  if G.bg==5:
   af(b'AP',x-1,0)
   x-=1
  else:
   for i in range(4):
    h=1+i*2
    if i<G.bg:
     FB.fill_rect(x+i*2,7-h,1,h,1)
    else:
     FB.pixel(x+i*2,6,1)
  x-=3
 if G.bh:
  x=x-5*len(G.bh)
  af(G.bh,x,0)
  x-=3
 if G.ao and diff(now(),G.ao)>180:
  G.ag=True
  x-=6
  i=diff(now(),G.ao)//90%4
  FB.fill_rect(x+(0,3,3,0)[i],(1,1,4,4)[i],2,2,1)
  x-=2
 n=max(0,x//5)
 af(title[:n],0,0)
 FB.hline(0,9,128,1)
def bv(cid,dx):
 c=G.a1.get(cid)
 if not c:
  ad(b'...',dx+55,30)
  return
 kind=c[1]
 f=c[3]
 if kind==b'a':
  big(f[0],dx,12)
  if len(f)>3:
   af(f[3],dx+127-5*len(f[3]),13)
  if len(f)>4:
   af(f[4],dx+127-5*len(f[4]),24)
  w=f[1]
  ad(w,dx+(be(w,128,6,G.aq)if not dx else 0),37)
  af(f[2][:25],dx,52)
 elif kind==b'b':
  b=G.bj
  if b:
   big(b'%d%%'%((b[1]+5)//10),dx,13)
   FB.rect(dx+58,15,60,19,1)
   FB.fill_rect(dx+118,20,3,9,1)
   n=56*min(1000,b[1])//1000
   FB.fill_rect(dx+60,17,n,15,1)
  else:
   ad(b'Jauge absente',dx,18)
  ad(f[0][:21],dx,38)
  af(f[1][:25],dx,52)
 elif kind==b'g':
  y=12
  for i in range(0,len(f)-2,3):
   af(f[i][:6],dx,y+1)
   bar(dx+32,y,56,9,num(f[i+1]))
   af(f[i+2],dx+128-5*len(f[i+2]),y+1)
   y+=12
 else:
  if c[2]:
   FB.blit(c[2],dx+1,18,0)
  w=f[0]
  if len(w)<=14 or dx:
   ad(w[:14],dx+40,12)
  else:
   ad(w,40+be(w,88,6,G.aq),12)
   FB.fill_rect(34,11,5,14,0)
   if c[2]:
    FB.fill_rect(0,11,39,14,0)
    FB.blit(c[2],1,18,0)
  y=28
  for w in f[1:5]:
   af(w[:18],dx+40,y)
   y+=9
def ca(s):
 m=G.ah.get(s[1])
 if not m:
  ad(b'Chargement...',25,30)
  return
 items=m[1]
 n=len(items)
 if not n:
  ad(b'Vide',52,30)
  return
 s[2]=min(s[2],n-1)
 sel=s[2]
 au=s[3]
 if sel*13*16<au:
  au=sel*13*16
 elif(sel*13+13)*16>au+52*16:
  au=(sel*13+13-52)*16
 au=max(0,min(au,max(0,n*13-52)*16))
 if au!=s[3]:
  d=au-s[3]
  s[3]=au if abs(d)<24 else s[3]+d*7//16
  G.ag=True
 aim=sel*13*16
 if s[4]!=aim:
  d=aim-s[4]
  s[4]=aim if abs(d)<24 else s[4]+d*9//16
  G.ag=True
 off=s[3]//16
 hy=11+s[4]//16-off
 wide=124 if n>4 else 128
 first_row=off//13
 for i in range(first_row,min(n,first_row+6)):
  it=items[i]
  y=11+i*13-off
  k=it[0][:1]
  room=wide-6
  val=it[2]
  if k==b'x':
   room-=20
  elif k==b'>':
   room-=6*len(val)+(12 if val else 8)
  elif k==b'o':
   room-=10
  elif k!=b'T'and val:
   if k==b'#':
    u=it[3].split(b',')
    val=val+(u[3]if len(u)>3 else b'')
   room-=6*len(val)+6
  room=max(24,room)
  t=it[1]
  if i==sel and len(t)*6>room and s[4]==aim:
   ad(t,4+be(t,room,6,G.aq),y)
   FB.fill_rect(0,y,4,13,0)
   FB.fill_rect(4+room,y,128,13,0)
  else:
   ad(t[:room//6],4,y)
  r=wide-3
  if k==b'x':
   on=val==b'1'
   FB.rect(r-17,y+2,17,9,1)
   if on:
    FB.fill_rect(r-9,y+4,7,5,1)
   else:
    FB.rect(r-15,y+4,7,5,1)
  elif k==b'>':
   FB.line(r-4,y+3,r-1,y+6,1)
   FB.line(r-1,y+6,r-4,y+9,1)
   if val:
    ad(val,r-9-6*len(val),y)
  elif k==b'o':
   FB.rect(r-8,y+2,8,8,1)
   if val==b'1':
    FB.fill_rect(r-6,y+4,4,4,1)
  elif k!=b'T'and val:
   ad(val,r-6*len(val),y)
 FB.fill_rect(0,0,128,11,0)
 bw(0,hy,wide,13)
 if n>4:
  h=max(6,53*4//n)
  FB.vline(126,11,53,0)
  FB.fill_rect(126,11+(53-h)*sel//max(1,n-1),2,h,1)
@micropython.viper
def cb(b:ptr8,x:int,w:int,y0:int,y1:int):
 p=y0>>3
 while p<=(y1-1)>>3:
  m=255
  if p*8<y0:
   m&=255<<(y0-p*8)
  if p*8+8>y1:
   m&=255>>(p*8+8-y1)
  i=p*128+x
  e=i+w
  while i<e:
   b[i]=b[i]^m
   i+=1
  p+=1
def bw(x,y,w,h):
 a=max(11,y)
 b=min(64,y+h)
 if a<b:
  cb(BUF,x,w,a,b)
  for px,py in((x,y),(x+w-1,y),(x,y+h-1),(x+w-1,y+h-1)):
   if 11<=py<64:
    FB.pixel(px,py,0)
def b5(lines,h=None):
 h=len(lines)*12+6
 y=64-h
 FB.fill_rect(0,y-1,128,h+1,0)
 FB.rect(0,y,128,h,1)
 for i,l in enumerate(lines):
  ad(l,max(4,64-3*len(l)),y+3+i*12)
def bx(s):
 t=bytes(s[3])
 v=t[-20:]
 x=ad(v,2,13)
 FB.vline(x,14,10,1)
 FB.hline(0,26,128,1)
 n=len(ABC)
 for d in range(-5,6):
  c=ABC[(s[2]+d)%n]
  x=61+d*13+(4 if d>0 else-4 if d<0 else 0)
  lab=b'OK'if c==1 else b'\x80'if c==2 else b'_'if c==32 else bytes((c,))
  if d==0:
   box(54,30,20,18)
   ad(lab,64-3*len(lab),33,1)
  else:
   ad(lab,x-3*(len(lab)-1),33)
 g=0
 while g<3 and s[2]>=GROUPS[g+1]:
  g+=1
 for i in range(4):
  x=6+i*31
  if i==g and s[2]>1:
   FB.fill_rect(x-2,53,19,10,1)
  af(GNAMES[i],x,54,i==g and s[2]>1)
def by():
 G.ag=False
 FB.fill(0)
 t=now()
 if G.ak:
  for i,l in enumerate(G.ak):
   ad(l,64-3*len(l),18+i*13)
  if G.az:
   G.ag=True
   i=diff(t,G.aq)//12%176
   FB.fill_rect(max(0,i-48),60,min(48,i,176-i),2,1)
  return
 s=top()
 k=s[0]
 if not G.ae and k!=b'c':
  big(b'%d%%'%((G.bj[1]+5)//10)if G.bj else b'-',0,0)
  lines=bc(G.b8,21)
  for i,l in enumerate(lines[:2]):
   ad(l,0,28+i*12)
  i=diff(t,G.aq)//12%176
  FB.fill_rect(max(0,i-48),60,min(48,i,176-i),2,1)
  G.ag=True
 elif k==b'h':
  n=len(G.ab)
  if n:
   s[2]%=n
   cid=G.ab[s[2]]
   if G.aj:
    d=1 if G.aj>0 else-1
    bv(cid,G.aj)
    bv(G.ab[(s[2]-d)%n],G.aj-128*d)
    FB.fill_rect(0,0,128,11,0)
    G.aj=G.aj*9//16 if abs(G.aj)>6 else 0
    if G.aj<0 and G.aj>-7:
     G.aj=0
    G.ag=True
   else:
    bv(cid,0)
    FB.fill_rect(0,0,128,11,0)
   c=G.a1.get(cid)
   an(c[0]if c else b'')
   w=128//n
   FB.hline(s[2]*w,63,w,1)
  else:
   an(b'PiKVM')
   ad(b'Chargement...',25,30)
 elif k==b'm':
  ca(s)
  m=G.ah.get(s[1])
  an(m[0]if m else b'')
 elif k==b'n':
  an(s[2])
  v=b'%d'%s[3]
  x=big(v,64-6*len(v)-3*len(s[8]),16)
  ad(s[8],x+2,26)
  lo,hi,_=s[4]
  bar(4,48,120,10,100*(s[3]-lo)//max(1,hi-lo))
 elif k==b't':
  bx(s)
  an(s[4])
 elif k==b'c':
  for i,l in enumerate(s[3][:4]):
   ad(l,64-3*len(l),1+i*12)
  for i,l in enumerate((b'Non',b'Oui')):
   if s[2]==i:
    box(8+i*58,50,54,14)
   else:
    FB.rect(8+i*58,50,54,14,1)
   ad(l,26+i*58,51,s[2]==i)
 elif k==b'q':
  q=G.qr
  n=q[0]
  size=n*2 if n*2<=64 else 64
  o=(64-size)//2
  if q[2]:
   FB.fill_rect(0,0,64,64,1)
  c=0 if q[2]else 1
  for y in range(n):
   y0=y*size//n
   h=(y+1)*size//n-y0
   row=q[1][y]
   for x in range(n):
    if row>>(n-1-x)&1:
     x0=x*size//n
     FB.fill_rect(o+x0,o+y0,(x+1)*size//n-x0,h,c)
  for i,l in enumerate(q[3][:7]):
   af(l[:12],68,1+i*9)
 elif k==b'v':
  for i,l in enumerate(s[3][s[2]:s[2]+5]):
   af(l,0,13+i*10)
  if len(s[3])>5:
   FB.fill_rect(126,11+43*s[2]//(len(s[3])-5),2,10,1)
  an(s[1])
 elif k==b'r':
  an(s[1])
  for i,l in enumerate(s[3][:5]):
   af(l,0,13+i*10)
 if G.a4 is not None:
  FB.fill_rect(0,44,128,20,0)
  FB.rect(0,45,128,19,1)
  af(b'Luminosit\x83',4,47)
  bar(4,55,120,7,G.a2[0])
 if G.ap:
  lines=bc(G.ap[1],20)[:2]
  FB.fill_rect(2,14,124,46,0)
  FB.rect(3,15,122,44,1)
  for i,l in enumerate(lines):
   ad(l,64-3*len(l),18+i*12)
  if G.ap[0]>=0:
   bar(10,47,108,8,G.ap[0])
  else:
   i=diff(t,G.aq)//14%140
   FB.fill_rect(10+max(0,i-32),49,min(32,i,140-i),3,1)
   G.ag=True
 elif G.am:
  b5(G.am[1])
 if G.ar>1200:
  FB.fill_rect(0,0,128,64,0)
  if G.ar>=10000:
   ad(b'Annul\x83',46,26)
  elif G.ar>=3000:
   ad(b'Rel\x86che pour',31,18)
   ad(b'\x83teindre',41,31)
  else:
   ad(b'Garde appuy\x83',31,18)
   ad(b'pour \x83teindre',25,31)
   bar(14,50,100,8,(G.ar-1200)//18)
  G.ag=True
def bn(kind,body):
 G.ac=True
 if kind==b'S':
  p=body.split(SEP)
  G.ac=(p[0],num(p[1],-1),p[2])!=(G.br,G.bg,G.bh)
  G.br=p[0]
  G.bg=num(p[1],-1)
  G.bh=p[2]
  return
 if kind!=b'c'and kind!=b'C'and kind!=b'H':
  G.ao=0
 if kind==b'H':
  v=[num(x)for x in body.split(b',')]
  if len(v)>=8:
   turned=v[5]!=G.a2[5]
   G.a2=v
   ENC[3]=v[4]
   if turned:
    G.ba=True
   ay(v[0])
 elif kind==b'W':
  G.cd=[num(x)for x in body.split(b',')]
 elif kind==b'C':
  cur=G.ab[G.aa[0][2]%len(G.ab)]if G.ab else None
  G.ab=[x for x in body.split(SEP)if x]
  if cur in G.ab:
   G.aa[0][2]=G.ab.index(cur)
  for x in list(G.a1):
   if x not in G.ab:
    del G.a1[x]
 elif kind==b'c':
  p=body.split(SEP)
  old=G.a1.get(p[0])
  icon=None
  if len(p[3])==64:
   if old and old[4]==p[3]:
    icon=old[2]
   else:
    src=framebuf.FrameBuffer(bytearray(binascii.unhexlify(p[3])),16,16,framebuf.MONO_VLSB)
    icon=framebuf.FrameBuffer(bytearray(128),32,32,framebuf.MONO_VLSB)
    for i in range(256):
     if src.pixel(i&15,i>>4):
      icon.fill_rect((i&15)*2,(i>>4)*2,2,2,1)
  G.a1[p[0]]=(p[1],p[2],icon,p[4:],p[3])
 elif kind==b'M':
  rows=body.split(ITEM)
  mid,title=rows[0].split(SEP)
  items=[]
  for r in rows[1:]:
   r=r.split(SEP)
   while len(r)<4:
    r.append(b'')
   items.append(r)
  items.append([b'<',b'\xa0 Retour',b'',b''])
  used=[s[1]for s in G.aa]+G.ab
  if mid not in G.ah and len(G.ah)>14:
   for x in list(G.ah):
    if x not in used:
     del G.ah[x]
     if len(G.ah)<12:
      break
  old=G.ah.get(mid)
  for s in G.aa:
   if s[0]==b'm'and s[1]==mid and old and s[2]<len(old[1]):
    key=old[1][s[2]][0][1:]
    for i,r in enumerate(items):
     if r[0][1:]==key:
      s[4]+=(i-s[2])*13*16
      s[2]=i
      break
  G.ah[mid]=(title,items)
 elif kind==b'X':
  G.ah.pop(body,None)
 elif kind==b'G':
  op=body[:1]
  mid=body[1:]
  while top()[0]in(b'c',b'n',b't'):
   G.aa.pop()
  if op==b'h':
   G.aa=G.aa[:1]
  elif op==b'b':
   bf()
  else:
   for i,s in enumerate(G.aa):
    if s[0]==b'm'and s[1]==mid:
     G.aa=G.aa[:i+1]
     break
   else:
    a3([b'm',mid,0,0,0])
  G.aq=now()
 elif kind==b'T':
  G.ap=None
  G.am=(now(),bc(body[1:],20)[:4],4500 if body[:1]==b'!'else 2200)
  bo()
 elif kind==b'B':
  p=body.split(SEP)
  if len(p)<2:
   G.ap=None
  else:
   if not G.ap:
    G.aq=now()
   G.ap=(num(p[0],-1),p[1])
 elif kind==b'Q':
  p=body.split(SEP)
  n=num(p[0])
  w=(n+7)//8*2
  G.qr=[n,[int(p[2][i*w:i*w+w],16)>>(w*4-n)for i in range(n)],p[1]==b'1',p[3:]]
  if top()[0]!=b'q':
   a3([b'q',b'',0,0,0])
 elif kind==b'V':
  p=body.split(ITEM)
  if top()[0]==b'v':
   G.aa.pop()
  a3([b'v',p[0],0,p[1:],0])
 elif kind==b'R':
  p=body.split(ITEM)
  if top()[0]==b'r':
   G.aa.pop()
  a3([b'r',p[0],0,p[1:],0])
 elif kind==b'P':
  G.ak=bc(body[1:],21)if body else None
  G.az=body[:1]==b'1'
  G.aq=now()
  bo()
 elif kind==b'L':
  G.a5=num(body)
  G.a9=255 if G.a5 else 0
 elif kind==b'I':
  G.bb.append(body)
def ay(v):
 G.au=8+(max(1,v)-1)*92//99
def bo():
 G.bi=now()
 if G.ai:
  G.ai=0
  ay(G.a2[0])
  G.ac=True
def run(hold,boot_ok,external,sha):
 again=main(hold,boot_ok,external)
 while again:
  try:
   os.rename('next32.py','trial32.py')
   os.sync()
   sys.modules.pop('trial32',None)
   trial32=None
   gc.collect()
   import trial32
   again=trial32.main(hold,promote,1)
  except Exception as e:
   sys.print_exception(e)
   hold.value(1)
   if isinstance(e,MemoryError)and'trial32.py'in os.listdir():
    os.rename('trial32.py','next32.py')
   again=main(hold,bp,external)
def bp():
 pass
def promote():
 os.rename('trial32.py','active32.py')
 os.sync()
def main(hold,boot_ok,external):
 from neopixel import NeoPixel
 led=NeoPixel(Pin(16,Pin.OUT),1)
 color=[0,0,0]
 lit=now()
 G.au=80
 G.ba=False
 G.ar=0
 G.bz=None
 G.bb=[]
 G.a9=0
 G.az=False
 G.b8=b'D\x83marrage du PiKVM'
 av()
 ENC[0]=(PA.value()<<1)|PB.value()
 ENC[1]=ENC[2]=0
 for p in(PA,PB):
  p.irq(handler=bk,trigger=Pin.IRQ_RISING|Pin.IRQ_FALLING,hard=True)
 SIG[0]=0
 SIG[1]=now()
 LIVE.irq(handler=bl,trigger=Pin.IRQ_RISING|Pin.IRQ_FALLING,hard=True)
 uart=UART(0,baudrate=115200,bits=8,parity=None,stop=1,tx=Pin(12),rx=Pin(13),timeout=0,rxbuf=4096,txbuf=2048)
 UA[0]=uart
 token=binascii.hexlify(os.urandom(3))
 bus=None
 oled=None
 tries=0
 def cmd(*args):
  bus.writeto(oled,bytes((0,)+args))
 def cc():
  nonlocal bus,oled,tries
  tries+=1
  if tries%4==3:
   bus=SoftI2C(sda=Pin(6),scl=Pin(7),freq=100000,timeout=5000)
  else:
   bus=I2C(1,sda=Pin(6),scl=Pin(7),freq=400000 if tries%4!=2 else 100000)
  for oled in(0x3c,0x3d):
   try:
    r=G.a2[5]
    cmd(0xae,0xd5,0xf0,0xa8,63,0xd3,0,0x40,0x8d,0x14,0x20,0,0xa0 if r else 0xa1,0xc0 if r else 0xc8,0xda,0x12,0x81,80,0xd9,0xf1,0xdb,0x30,0x2e,0xa4,0xa6)
    for i in range(1024):
     OLD[i]=BUF[i]^255
    return
   except OSError:
    pass
  oled=None
 def b6():
  try:
   v=int.from_bytes(bus.readfrom_mem(0x36,2,2),'big')*10//128
   soc=int.from_bytes(bus.readfrom_mem(0x36,4,2),'big')*10//256
   ver=int.from_bytes(bus.readfrom_mem(0x36,8,2),'big')
   rate=0
   if ver&0xfff0==0x10:
    rate=int.from_bytes(bus.readfrom_mem(0x36,0x16,2),'big')
    rate=rate-65536 if rate>32767 else rate
   if 2000<=v<=4400 and soc<=1100:
    return v,min(1000,soc),rate,ver
  except(OSError,AttributeError):
   pass
  return None
 transfer=None
 deadline=None
 reload=False
 def aw(msg):
  uart.write(b1(msg))
 def update(parts):
  nonlocal transfer,deadline,reload
  op,a6=parts[:2]
  if len(a6)!=8 or len(binascii.unhexlify(a6))!=4:
   return
  if op=='PING34':
   aw('PONG34,'+a6)
  elif op=='INFO32':
   aw('STATE32,%s,%d,%d,%d,%d,%d,%d'%(a6,LIVE.value(),BTN.value(),hold.value(),deadline is not None,1,external))
  elif op=='ARM32':
   if(deadline is None and transfer is None and not LIVE.value()and stable==0 and not BTN.value()and diff(now(),changed)>250):
    irq=disable_irq()
    try:
     SIG[0]=0
     SIG[1]=now()
     deadline=now()
    finally:
     enable_irq(irq)
    aw('ARMED32,'+a6)
  elif op=='RELOAD32':
   if deadline is None and transfer is None and'next32.py'in os.listdir():
    aw('OK32,'+a6)
    reload=True
  elif op=='CANCEL32':
   deadline=None
   transfer=None
   aw('OK32,'+a6)
  elif deadline is not None:
   return
  elif op=='BEGIN32':
   size=int(parts[2])
   if not 1<=size<=65536 or len(parts[3])!=64:
    return
   transfer=[size,parts[3],open('new32.tmp','wb'),now(),0,hashlib.sha256(),parts[4]if len(parts)>4 else'']
   aw('OK32,'+a6)
  elif transfer is not None and op=='DATA32':
   block=binascii.unhexlify(parts[3])
   at=int(parts[2])
   transfer[3]=now()
   if at==transfer[4]and at+len(block)<=transfer[0]:
    if at==0 and not block.startswith(b'# PIKVM-APP32\n'):
     transfer=None
     return
    transfer[2].write(block)
    transfer[5].update(block)
    transfer[4]+=len(block)
    G.ap=(transfer[4]*100//transfer[0],b'Mise \x84 jour')
    G.ac=True
   elif at+len(block)!=transfer[4]:
    return
   aw('OK32,'+a6)
  elif transfer is not None and op=='END32':
   size,digest,f,_,got,h,mode=transfer
   f.close()
   transfer=None
   G.ap=None
   if got!=size or binascii.hexlify(h.digest()).decode()!=digest:
    return
   h=hashlib.sha256()
   with open('new32.tmp','rb')as f:
    while 1:
     b=f.read(512)
     if not b:
      break
     h.update(b)
   if binascii.hexlify(h.digest()).decode()!=digest:
    return
   os.rename('new32.tmp','next32.py')
   os.sync()
   aw('SAVED32,'+a6+','+digest)
 buf=b''
 sample=BTN.value()
 changed=now()
 stable=sample
 armed=not sample
 pressed_at=None
 used=False
 measure=None
 page=8
 drawn=now()
 turned=now()
 current=-1
 confirmed=external!=1
 collected=now()
 beat=now()
 hello=None
 while True:
  t=now()
  raw=BTN.value()
  if raw!=sample:
   sample=raw
   changed=t
  clicked=False
  if sample!=stable and diff(t,changed)>=12:
   stable=sample
   if stable:
    pressed_at=t
    used=False
   else:
    if armed and pressed_at is not None:
     ar=diff(t,pressed_at)
     if 3000<=ar<10000 and G.ar:
      if G.ae:
       G.ao=t
       al(b'P')
      else:
       a3([b'c',None,0,bc(b'Le Pi ne r\x83pond pas. Couper le courant ?',21),None])
     elif not used:
      clicked=True
    armed=True
    pressed_at=None
    G.ar=0
    G.ac=True
  bz=False
  irq=disable_irq()
  try:
   if(SIG[0]==3 and LIVE.value()and diff(now(),SIG[1])>=160 and stable==0 and BTN.value()==0 and diff(now(),changed)>=40):
    SIG[0]=4
    if deadline is not None and 0<=diff(now(),deadline)<180000:
     hold.value(0)
     bz=True
  finally:
   enable_irq(irq)
  if G.bz is not None and not G.ae and stable==0 and diff(t,G.bz)>400:
   hold.value(0)
   bz=True
  while bz:
   ao(1000)
  if deadline is not None:
   if diff(t,deadline)>=180000:
    deadline=None
    G.ak=None
   elif SIG[0]in(1,2,3)and diff(t,SIG[1])<200:
    ao(2)
    continue
  if transfer is not None and diff(t,transfer[3])>=15000:
   transfer[2].close()
   transfer=None
   G.ap=None
   G.ac=True
  irq=disable_irq()
  steps=ENC[2]
  ENC[2]=0
  enable_irq(irq)
  if G.a2[3]:
   steps=-steps
  while G.bb:
   i=G.bb.pop(0)
   if i[:1]==b'r':
    steps+=num(i[1:])
   elif i==b'c':
    clicked=True
   elif i==b'l':
    bo()
    ax()
    G.ac=True
  if steps or clicked or(stable and armed):
   if G.ai:
    steps=0
    clicked=False
    used=True
   bo()
  live=G.ae or top()[0]==b'c'
  if G.ak or G.ap or not live:
   steps=0
   clicked=clicked and G.ak is None and top()[0]==b'c'
  if steps:
   G.am=None
   b0=diff(t,turned)//abs(steps)
   turned=t
   n=steps
   G.b0=b0
   if b0<28 and top()[0]in(b'm',b't',b'v'):
    s=top()
    if s[0]!=b'm'or len(G.ah.get(s[1],(0,()))[1])>9:
     n=steps*3
   if stable:
    used=True
   b9(n,stable and armed)
   G.ac=True
  if clicked:
   if G.am:
    G.am=None
   else:
    b4()
   G.ac=True
  if stable and armed and pressed_at is not None:
   ar=diff(t,pressed_at)
   if ar>=500 and not used and live and not G.ak:
    used=True
    ax()
    G.ac=True
    G.holdable=True
   if ar>1200 and not G.ak and(not used or getattr(G,'holdable',False)):
    G.ar=ar
    G.ac=True
  elif not stable:
   G.holdable=False
  s=top()
  if s[0]==b'n'and s[6]and diff(t,beat)>120:
   s[6]=0
   beat=t
   al(b'e',s[1],s[5],b'%d'%s[3])
  n=uart.any()
  if n:
   buf+=uart.read(n)or b''
   while 1:
    i=buf.find(b'\n')
    if i<0:
     break
    line=buf[:i]
    buf=buf[i+1:]
    try:
     if line[:1]==b'\x01':
      body=line[1:-8]
      if b2(body)!=line[-8:]:
       continue
      G.b7=t
      if body[:1]==b'k':
       if G.a8 and G.a8[0][1:3]==body[1:3]:
        G.a8.pop(0)
        if G.a8:
         G.bq=t
         a7(G.a8[0])
       continue
      a6=body[:2]
      kind=body[2:3]
      if a6!=G.bt or kind==b'H':
       bn(kind,body[3:])
       G.bt=a6
      a7(b'K'+a6)
      if not G.ae:
       G.ae=True
       G.bs=t
       G.ak=None
       G.ac=True
     else:
      payload,check=line.split(b'*')
      if len(payload)<=700 and len(check)==2 and sum(payload)&255==int(check,16):
       update(payload.decode().split(','))
    except(ValueError,UnicodeError,IndexError,OSError,KeyError,TypeError)as e:
     print('trame',repr(e))
   if len(buf)>6000:
    buf=b''
  if reload:
   uart.flush()
   uart.deinit()
   return True
  if G.a8 and diff(t,G.bq)>250:
   G.bq=t
   a7(G.a8[0])
  if hello is None or(not(G.ae and G.ab)and diff(t,hello)>1000):
   hello=t
   a7(b'N'+SEP.join((VER,b'%d'%external,token)))
  if G.ae and diff(t,G.b7)>6000 and transfer is None:
   keep=G.ak
   bj=G.bj
   a2=G.a2
   av()
   G.a2=a2
   G.bj=bj
   G.ak=keep if deadline is not None else None
   G.b8=b'Red\x83marrage du Pi...'if keep else b'Liaison avec le Pi perdue'
   token=binascii.hexlify(os.urandom(3))
  if not confirmed and G.ae and oled is not None and diff(t,G.bs)>15000:
   confirmed=True
   boot_ok()
   external=2
   token=binascii.hexlify(os.urandom(3))
   a7(b'N'+SEP.join((VER,b'2',token)))
  if measure is None or diff(t,measure)>=2000:
   measure=t
   if oled is None or G.ba:
    G.ba=False
    cc()
    page=0
    current=-1
    G.first=True
   b=b6()
   if b!=G.bj:
    G.bj=b
    G.ac=True
   if G.ae:
    a7(b'b%d,%d,%d,%d'%b if b else b'b')
   low=oled is None or(b is not None and b[1]<100 and b[2]<=0)
  if diff(t,lit)>=30:
   lit=t
   c=G.cd if G.ae and G.cd else(12,0,0,0,0)if low else(0,3,0,0,0)if G.ae else(5,2,0,0,0)
   f=c[3]
   k=256
   if not G.a2[6]or(c[4]and G.ai==2):
    k=0
   elif f==1:
    k=t%3000
    k=min(k,3000-k)
    k=k*k*256//2250000
   elif f==2:
    k=256 if t%800<400 else 0
   elif f==3:
    m=max(c[:3])
    i=(t>>3)%768
    c=[0,0,0]
    c[i>>8]=(255-(i&255))*m//255
    c[((i>>8)+1)%3]=(i&255)*m//255
   c=[(c[i]*k>>8)-color[i]for i in range(3)]
   if any(c):
    for i in range(3):
     color[i]+=c[i]if abs(c[i])<4 else c[i]//3
    led[0]=color
    led.write()
  idle=diff(t,G.bi)//1000
  if G.ae and not G.ap and not G.ak and s[0]not in(b'q',b'r'):
   if G.a2[2]and idle>=G.a2[2]and G.ai<2:
    G.ai=2
   elif G.a2[1]and idle>=G.a2[1]and not G.ai:
    G.ai=1
    G.au=8
  if G.am and diff(t,G.am[0])>G.am[2]:
   G.am=None
   G.ac=True
  if G.a4 is not None and diff(t,G.a4)>1200:
   G.a4=None
   G.ac=True
  if G.ao and diff(t,G.ao)>15000:
   G.ao=0
   G.ac=True
  if(G.ac or(G.ag and page>7 and diff(t,drawn)>=16))and G.ai<2:
   G.ac=False
   drawn=t
   by()
   page=0
  if oled is not None:
   try:
    state=1000 if G.ai==2 else G.au
    if state!=current and page>7:
     if state==1000:
      cmd(0xae)
     else:
      i=1+state*14//100
      cmd(0xd9,i<<4|16-i,0xdb,0 if state<15 else 0x20 if state<40 else 0x30,0x81,max(state,state*state*255//10000))
      cmd(0xaf)
     current=state
    while page<8:
     r=bu(BUF,OLD,page*128)
     if r>=0:
      a=r>>8
      b=r&255
      cmd(0x21,a,b,0x22,page,page)
      o=page*128
      bus.writeto(oled,b'\x40'+memoryview(BUF)[o+a:o+b+1])
      if G.a5:
       G.a9|=1<<page
      page+=1
      break
     page+=1
   except OSError:
    oled=None
  if page>7:
   if G.a5 and G.a9 and uart.txdone():
    for i in range(8):
     if G.a9>>i&1:
      G.a9&=~(1<<i)
      a7(b'm%d'%i+binascii.b2a_base64(memoryview(BUF)[i*128:i*128+128])[:-1])
      break
   elif not G.ag and not G.ac:
    if diff(t,collected)>3000:
     collected=t
     gc.collect()
    ao(3)
