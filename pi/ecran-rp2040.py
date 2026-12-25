# PIKVM-APP32
import os,gc,sys,framebuf,binascii,micropython
import hashlib
from machine import Pin,I2C,SoftI2C,UART,disable_irq,enable_irq
from time import ticks_ms as now,ticks_diff as diff,sleep_ms as ap
VER=b'4.7'
SEP=b'\x1f'
ITEM=b'\x1e'
PA=Pin(3,Pin.IN,Pin.PULL_UP)
PB=Pin(4,Pin.IN,Pin.PULL_UP)
BTN=Pin(5,Pin.IN,Pin.PULL_UP)
LIVE=Pin(11,Pin.IN,Pin.PULL_DOWN)
TR=(0,-1,1,0,1,0,0,-1,-1,0,0,1,0,1,-1,0)
ENC=[3,0,0,4]
def bl(pin):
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
def bm(pin):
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
F6=binascii.a2b_base64('AAAAAAAAAAAAAAAAAAB+AAAAAAABAAAAAA4ADgAAAAAAAAAAiPyI/IgAAAEAAQAADBL/EuIAAQEDAQAAAIxgGMYAAAEAAAAAwCwyUoxAAAEBAQABAAAOAAAAAAAAAAAAAPwCAQEAAAABAgIAAAEBAvwAAAICAQAAIKhwcKggAAAAAAAAICD4ICAAAAAAAAAAAACAAAAAAAIBAAAAICAgICAAAAAAAAAAAAAAAAAAAAABAAAAAMAwDAMAAwAAAAAA/CISCvwAAAEBAQAAAAT+AAAAAAEBAQAAxCIiIhwAAQEBAQEAhAISEuwAAAEBAQAAfkBA+EAAAAAAAQAAHhISEuIAAQEBAQAA/BISEuAAAAEBAQAABgLiEg4AAAABAAAA7BISEuwAAAEBAQAAHCIiIvwAAAEBAQAAAAAQAAAAAAABAAAAAACQAAAAAAIBAAAAADBIhAIAAAAAAAEAUFBQUFAAAAAAAAAAAAKESDAAAAEAAAAABAJiEgwAAAABAAAA/AJycnwAAAEBAQEA/CIiIvwAAQAAAAEA/hISEuwAAQEBAQAA/AICAgIAAAEBAQEA/gICAvwAAQEBAQAA/BISEgIAAAEBAQEA/BISEgIAAQAAAAAA/AISEvIAAAEBAQEA/hAQEP4AAQAAAAEAAAL+AgAAAAEBAQAAAAL+AgAAAQEAAAAA/hAQKMYAAQAAAAEA/gAAAAAAAAEBAQEA/gwYDP4AAQAAAAEA/gwwwP4AAQAAAAEA/AICAvwAAAEBAQAA/iIiIhwAAQAAAAAA/AICAvwAAAEBAwIA/iIiItwAAQAAAAEADBISEuIAAQEBAQAAAgL+AgIAAAABAAAA/gAAAP4AAAEBAQEAfoCAgH4AAAEBAQAA/sBgwP4AAQAAAAEAxigQKMYAAQAAAAEAHiAgIP4AAQEBAQAAwiISCgYAAQEBAQEAAP8BAQEAAAMCAgIAAwwwwAAAAAAAAAMAAAEBAf8AAAICAgMACAQCBAgAAAAAAAAAAAAAAAAAAgICAgIAAAIECAAAAAAAAAAAwCgoKPAAAAEBAQEA/ggICPAAAQEBAQAA8AgICAgAAAEBAQEA8AgICP4AAAEBAQEA8EhISHgAAAEBAQEAEPwSEgIAAAEAAAAA8AgICPgABAUFBQIA/ggICPAAAQAAAAEAAAj6AAAAAAABAQAAAAAA+gAAAAICAQAA/iBQiAAAAQAAAAEAAP4AAAAAAAABAQAA+Ah4CPAAAQAAAAEA+AgICPAAAQAAAAEA8AgICPAAAAEBAQAA+AgICPAADwEBAQAA8AgICPgAAAEBAQ8A8AgICBgAAQAAAAAAECgoKMgAAQEBAQAACP4IAAAAAAABAQAA+AAAAPgAAAEBAQEAeIAAgHgAAAABAAAA+MBgwPgAAQAAAAEAmGBgYJgAAQAAAAEA+AAAAPgACAkJCQcACIhIKBgAAQEBAQEAMDDOAQEAAAABAgIAAAD/AAAAAAADAAAAAAEBzjAwAAICAQAAQCBAQCAAAAAAAAAAQODw+ODgAAABAwAAQEBAUOBAAAAAAQAAAAAAAAAAAQABAAEA8EhKSXgAAAEBAQEAwCgpKvAAAAEBAQEA8EhJSngAAAEBAQEAwCopKvAAAAEBAQEA8EpJSngAAAEBAQEA8EpISngAAAEBAQEAwCooKvAAAAEBAQEAAAr5AgAAAAABAQAAAAr4AgAAAAABAQAA8AoJCvAAAAEBAQAA8AoICvAAAAEBAQAA+AABAvgAAAEBAQEA+AIBAvgAAAEBAQEA+AIAAvgAAAEBAQEA8AgICAgAAAkHAQEA+CQmJQQAAAEBAQEA+CUmJAQAAAEBAQEA+CYlJgQAAAEBAQEA+CUmJPgAAQAAAAEA+CYlJvgAAQAAAAEAAAb9BgAAAAEBAQAA+AYFBvgAAAEBAQAA/AIBAvwAAAEBAQEA/AICAgIAAAkHAQEAAAwSEgwAAAAAAAAAYJAIYJAIAAABAAABCJBgCJBgAQAAAQAAAAAgAAAAAAAAAAAAUPhUVAQAAAABAQEAQOBQQEBAAAABAAAAABAI/AgQAAAAAQAAAECA/IBAAAAAAQAAAHD4+HAAAAAAAAAA')
F5=binascii.a2b_base64('AAAAAAAAAF8AAAAHAAcAJH4kfiRESv8yAMYwDGMAME5ZJlAAAAcAAAA8QoEAAIFCPABUODhUABAQfBAQAIBgAAAQEBAQAAAAQAAAwDAMAwA8Uko8AABEfkAAZFJSTAAkQko0AB4QfBAATkpKMgA8SkowAAZiEg4ANEpKNAAMUlI8AAAASAAAAIBoAAAAGCRCACgoKCgAAEIkGAACUQkGADxCWlwAfBISfAB+Sko0ADxCQkIAfkJCPAA8SkpCAHwSEgIAPEJKegB+CAh+AABCfkIAQEI+AgB+CAh2AD5AQEAAfgwMfgB+DDB+ADxCQjwAfhISDAA8QsK8AH4SEmwAREpKMgACAn4CAj5AQH4AHmBgHgB+MDB+AGYYGGYATlBQPgBiUkpGAAD/gYEAAwwwwAAAgYH/AAgEAgQIgICAgAAAAQIAACBUVHgAf0REOAA4REREADhERH8AOFRUXAAIfgkBAJikpFwAfwQEeAAACHpAAICAegAAfxAoRAAAP0BAAHwYGHwAfAQEeAA4REQ4APwkJBgAGCQk/AB4BAQMAEhUVCQABD9EQAA8QEB8ABxgYBwAfDAwfABkGBhkAJygoHwARGRUTAAYfoGBAAAA/wAAgYF+GAAQCBAQCAgcPggICAgqHAggACAAIDhUVl0AIFVWeAA4VVZcACBWVXoAOFZVXgA4VlReACBWVHoAAAp5QgAACnhCADhGRToAOEZEOgA8QUJ8ADxCQX4APEJAfgA4RMREADhUVUUAOFVVRAA4VVVFAHgFBXgAeAUFeQAARX1FADhFRTkAPEFBfQA8QsJCAAQKCgQAAAgUCBQUCBQIAAAACAAACBwqIgAIHCoICAgEPgQICBA+EAgAHBwcAA==')
F12=binascii.a2b_base64('AMDgMBAQEBAw4MAAAP//YDAYDAYD//8AAAEDBgQEBAQGAwEAAADAYDDw8AAAAAAAAAAAAAD//wAAAAAAAAAEBAQHBwQEBAAAAEBgMBAQEBAw4MAAAAAAgMBgMBgMBwMAAAYHBQQEBAQEBgYAAEBgMBAQEBAw4MAAAAAAAAQEBAQO+/EAAAEDBgQEBAQGAwEAAPDwAAAAAICAAAAAAH9/QEBAQP//QEAAAAAAAAAAAAcHAAAAAPDwEBAQEBAQMDAAAAcHBAQEBAQM+PAAAAEDBgQEBAQGAwEAAMDgMBAQEBAQMCAAAP//BAQEBAQM+PAAAAEDBgQEBAQGAwEAADAwEBAQEBAQ8PAAAAAAAODwGAwGAwEAAAAAAAcHAAAAAAAAAMDgMBAQEBAw4MAAAPH7DgQEBAQO+/EAAAEDBgQEBAQGAwEAAMDgMBAQEBAw4MAAAAcPGBAQEBAQ//8AAAIGBAQEBAQGAwEAAIDAQMCAAIDgYAAAAAEDguN5nsdBwIAAAAAGBwEAAQMCAwEAAAAAAAAAAAAAAAAAAAAAAAAMDAAAAAAAAAAAAAAGBgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGBgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEBgPBwAAAAAAAPDwAAAAAAAA8PAAAD//wAAAAADA/z8AAAAAAQMGBgMBAAAAAAAAAAAAAAAAAAAAAAAQEBAQEBAQEAAAAAAAAAAAAAAAAAAAAPDwAAAAAAAAAAAAAP//AQEBAQED/vwAAAcHAAAAAAAABwcAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')
BIG=b'0123456789%:.,V-h '
G6={}
G5={}
G12={}
@micropython.viper
def bw(a:ptr8,b:ptr8,o:int)->int:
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
def be(cache,data,w,h,c):
 n=w*(h//8)
 g=framebuf.FrameBuffer(bytearray(data[c*n:c*n+n]),w,h,framebuf.MONO_VLSB)
 cache[c]=g
 return g
def ae(s,x,y,inv=0):
 for c in s:
  if x>127:
   break
  if x>-6 and c!=32:
   c=c-32 if c<127 else c-33
   g=G6.get(c)or be(G6,F6,6,16,c)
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
   g=G5.get(c)or be(G5,F5,5,8,c)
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
   FB.blit(G12.get(i)or be(G12,F12,12,24,i),x,y,0)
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
def bf(s,width,cw,t0):
 a6=len(s)*cw-width
 if a6<=0:
  return 0
 G.ag=True
 t=diff(now(),t0)%(1600+a6*45)
 return-max(0,min(a6,(t-900)//40))
def bd(s,n):
 a9=[]
 for part in s.split(b'\n'):
  line=b''
  for word in part.split(b' '):
   while len(word)>n:
    if line:
     a9.append(line)
     line=b''
    a9.append(word[:n])
    word=word[n:]
   if line and len(line)+1+len(word)>n:
    a9.append(line)
    line=word
   else:
    line=line+b' '+word if line else word
  a9.append(line)
 return a9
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
def aw():
 G.a3={}
 G.ac=[]
 G.ai={}
 G.aa=[[b'h',b'',0,0,0]]
 G.ak=0
 G.b9=0
 G.br=0
 G.al=None
 G.aq=None
 G.ap=0
 G.bt=b''
 G.bh=-1
 G.bi=b''
 G.aj=None
 G.a1=[80,60,300,0,4,0,1,2,10]
 G.cg=None
 G.ah=0
 G.ag=False
 G.bk=None
 G.ad=False
 G.b2=999
 G.ca=None
 G.bu=0
 G.ar=now()
 G.bj=now()
 G.a6=None
 G.a7=0
 G.ab=True
 G.a9=[]
 G.bs=0
 G.a8=0
 G.bv=b''
 G.qr=None
UA=[None]
def b3(txt):
 raw=txt.encode()
 return raw+b'*%02X\n'%(sum(raw)&255)
def b4(body):
 return b'%04X%04X'%(sum(body)&65535,(sum(body[:len(body)//2])*31+len(body))&65535)
def a4(body):
 UA[0].write(b'\x01'+body+b4(body)+b'\n')
def an(kind,*parts):
 G.a8=(G.a8+1)%100
 if len(G.a9)<24:
  G.a9.append(b'E%02d'%G.a8+kind+SEP.join(parts))
  if len(G.a9)==1:
   G.bs=now()
   a4(G.a9[0])
def ask(kind,*parts):
 G.ap=now()
 an(kind,*parts)
def am(s,i,d):
 G.b9=s[2]
 s[2]=i
 G.ak=d
 an(b'h',G.ac[i])
 G.ar=now()
def top():
 return G.aa[-1]
def bg():
 if len(G.aa)>1:
  s=G.aa.pop()
  if s[0]==b'r':
   an(b'k',b'x')
 G.ap=0
 G.ar=now()
def a5(s):
 if len(G.aa)>12:
  G.aa.pop(1)
 G.aa.append(s)
 G.ar=now()
def a2(mid):
 a5([b'm',mid,0,0,0])
 if mid not in G.ai:
  G.ap=now()
 an(b'o',mid)
def first(items,i,step):
 return max(0,min(len(items)-1,i))
def b5(bw):
 a,b=((0,0),(40,15),(60,25),(110,45))[G.a1[7]]
 i=0 if G.b2>=a else 1 if G.b2>=b else 2
 return((1,5,10)if bw>=50 else(1,2,5))[i]
def cc(n,pressed):
 s=top()
 k=s[0]
 if k==b'h':
  if pressed:
   G.a1[0]=max(1,min(100,G.a1[0]+n*b5(99)))
   G.a6=now()
   az(G.a1[0])
   an(b'j',b'%d'%G.a1[0])
  elif not s[2]:
   G.al=(now(),[b'Clic : les pages'],1500)
  elif len(G.ac)>2:
   am(s,(s[2]-1+n)%(len(G.ac)-1)+1,128 if n>0 else-128)
 elif k==b'm':
  m=G.ai.get(s[1])
  if m and m[1]:
   s[2]=first(m[1],s[2]+n*(4 if pressed else 1),n)
   G.ar=now()
 elif k==b'n':
  lo,hi,step=s[4]
  s[3]=max(lo,min(hi,s[3]+n*step*(b5(hi-lo)if step==1 else 1)))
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
  an(b'k',b'%s%d'%(b'R'if pressed else b'r',n))
def b6():
 s=top()
 k=s[0]
 if k==b'h':
  if s[2]:
   a2(G.ac[s[2]%len(G.ac)])
  elif len(G.ac)>1:
   am(s,1,128)
 elif k==b'm':
  m=G.ai.get(s[1])
  if m and s[2]<len(m[1]):
   it=m[1][s[2]]
   kind=it[0][:1]
   key=it[0][1:]
   if kind==b'>':
    a2(it[3])
   elif kind==b'!'or kind==b'o':
    if it[3]:
     a5([b'c',s[1],0,bd(it[3],21),(s[1],key)])
    else:
     ask(b'a',s[1],key,b'')
   elif kind==b'x':
    it[2]=b'0'if it[2]==b'1'else b'1'
    ask(b'a',s[1],key,it[2])
   elif kind==b'#':
    r=it[3].split(b',')
    a5([b'n',s[1],it[1],num(it[2]),(num(r[0]),num(r[1],100),num(r[2],1)),key,0,num(it[2]),r[3]if len(r)>3 else b''])
   elif kind==b'<':
    bg()
   elif kind==b'T':
    a5([b't',s[1],2,bytearray(it[2]),it[3],key])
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
    G.b1=now()
   else:
    ask(b'a',s[4][0],s[4][1],b'')
 elif k==b'q':
  G.qr[2]=not G.qr[2]
 elif k==b'v':
  bg()
 elif k==b'r':
  an(b'k',b'c')
def ay():
 s=top()
 if s[0]==b't'and s[3]:
  s[3]=s[3][:-1]
 elif s[0]==b'n':
  bg()
  an(b'e',s[1],s[5],b'%d'%s[7])
 elif s[0]==b'h'and s[2]and G.ac:
  am(s,0,-128)
 else:
  bg()
def bn(x,y):
 b=G.bk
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
def ao(title):
 x=bn(114,0)
 if G.bh>=0:
  x-=10
  if G.bh==5:
   af(b'AP',x-1,0)
   x-=1
  else:
   for i in range(4):
    h=1+i*2
    if i<G.bh:
     FB.fill_rect(x+i*2,7-h,1,h,1)
    else:
     FB.pixel(x+i*2,6,1)
  x-=3
 if G.br:
  c=b'%d'%G.br
  x-=5*len(c)
  af(c,x,0)
  x-=3
 if G.bi:
  x=x-5*len(G.bi)
  af(G.bi,x,0)
  x-=3
 if G.ap and diff(now(),G.ap)>180:
  G.ag=True
  x-=6
  i=diff(now(),G.ap)//90%4
  FB.fill_rect(x+(0,3,3,0)[i],(1,1,4,4)[i],2,2,1)
  x-=2
 n=max(0,x//5)
 af(title[:n],0,0)
 FB.hline(0,9,128,1)
def bx(cid,dx):
 c=G.a3.get(cid)
 if not c:
  ae(b'...',dx+55,30)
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
  ae(w,dx+(bf(w,128,6,G.ar)if not dx else 0),37)
  af(f[2][:25],dx,52)
 elif kind==b'b':
  b=G.bk
  if b:
   big(b'%d%%'%((b[1]+5)//10),dx,13)
   FB.rect(dx+58,15,60,19,1)
   FB.fill_rect(dx+118,20,3,9,1)
   n=56*min(1000,b[1])//1000
   FB.fill_rect(dx+60,17,n,15,1)
  else:
   ae(b'Jauge absente',dx,18)
  ae(f[0][:21],dx,38)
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
   ae(w[:14],dx+40,12)
  else:
   ae(w,40+bf(w,88,6,G.ar),12)
   FB.fill_rect(34,11,5,14,0)
   if c[2]:
    FB.fill_rect(0,11,39,14,0)
    FB.blit(c[2],1,18,0)
  y=28
  for w in f[1:5]:
   af(w[:18],dx+40,y)
   y+=9
def cd(s):
 m=G.ai.get(s[1])
 if not m:
  ae(b'Chargement...',25,30)
  return
 items=m[1]
 n=len(items)
 if not n:
  ae(b'Vide',52,30)
  return
 s[2]=min(s[2],n-1)
 sel=s[2]
 av=s[3]
 if sel*13*16<av:
  av=sel*13*16
 elif(sel*13+13)*16>av+52*16:
  av=(sel*13+13-52)*16
 av=max(0,min(av,max(0,n*13-52)*16))
 if av!=s[3]:
  d=av-s[3]
  s[3]=av if abs(d)<24 else s[3]+d*7//16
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
   ae(t,4+bf(t,room,6,G.ar),y)
   FB.fill_rect(0,y,4,13,0)
   FB.fill_rect(4+room,y,128,13,0)
  else:
   ae(t[:room//6],4,y)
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
    ae(val,r-9-6*len(val),y)
  elif k==b'o':
   FB.rect(r-8,y+2,8,8,1)
   if val==b'1':
    FB.fill_rect(r-6,y+4,4,4,1)
  elif k!=b'T'and val:
   ae(val,r-6*len(val),y)
 FB.fill_rect(0,0,128,11,0)
 by(0,hy,wide,13)
 if n>4:
  h=max(6,53*4//n)
  FB.vline(126,11,53,0)
  FB.fill_rect(126,11+(53-h)*sel//max(1,n-1),2,h,1)
@micropython.viper
def ce(b:ptr8,x:int,w:int,y0:int,y1:int):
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
def by(x,y,w,h):
 a=max(11,y)
 b=min(64,y+h)
 if a<b:
  ce(BUF,x,w,a,b)
  for px,py in((x,y),(x+w-1,y),(x,y+h-1),(x+w-1,y+h-1)):
   if 11<=py<64:
    FB.pixel(px,py,0)
def b7(lines,h=None):
 h=len(lines)*12+6
 y=64-h
 FB.fill_rect(0,y-1,128,h+1,0)
 FB.rect(0,y,128,h,1)
 for i,l in enumerate(lines):
  ae(l,max(4,64-3*len(l)),y+3+i*12)
def bz(s):
 t=bytes(s[3])
 v=t[-20:]
 x=ae(v,2,13)
 FB.vline(x,14,10,1)
 FB.hline(0,26,128,1)
 n=len(ABC)
 for d in range(-5,6):
  c=ABC[(s[2]+d)%n]
  x=61+d*13+(4 if d>0 else-4 if d<0 else 0)
  lab=b'OK'if c==1 else b'\x80'if c==2 else b'_'if c==32 else bytes((c,))
  if d==0:
   box(54,30,20,18)
   ae(lab,64-3*len(lab),33,1)
  else:
   ae(lab,x-3*(len(lab)-1),33)
 g=0
 while g<3 and s[2]>=GROUPS[g+1]:
  g+=1
 for i in range(4):
  x=6+i*31
  if i==g and s[2]>1:
   FB.fill_rect(x-2,53,19,10,1)
  af(GNAMES[i],x,54,i==g and s[2]>1)
def b0():
 G.ag=False
 FB.fill(0)
 t=now()
 if G.aj:
  for i,l in enumerate(G.aj):
   ae(l,64-3*len(l),18+i*13)
  if G.a0:
   G.ag=True
   i=diff(t,G.ar)//12%176
   FB.fill_rect(max(0,i-48),60,min(48,i,176-i),2,1)
  return
 s=top()
 k=s[0]
 if not G.ad and k!=b'c':
  big(b'%d%%'%((G.bk[1]+5)//10)if G.bk else b'-',0,0)
  lines=bd(G.cb,21)
  for i,l in enumerate(lines[:2]):
   ae(l,0,28+i*12)
  i=diff(t,G.ar)//12%176
  FB.fill_rect(max(0,i-48),60,min(48,i,176-i),2,1)
  G.ag=True
 elif k==b'h':
  n=len(G.ac)
  if n:
   s[2]%=n
   cid=G.ac[s[2]]
   if G.ak:
    d=1 if G.ak>0 else-1
    bx(cid,G.ak)
    bx(G.ac[G.b9%n],G.ak-128*d)
    FB.fill_rect(0,0,128,11,0)
    G.ak=G.ak*9//16 if abs(G.ak)>6 else 0
    if G.ak<0 and G.ak>-7:
     G.ak=0
    G.ag=True
   else:
    bx(cid,0)
    FB.fill_rect(0,0,128,11,0)
   c=G.a3.get(cid)
   ao(c[0]if c else b'')
   if s[2]:
    w=128//(n-1)
    FB.hline((s[2]-1)*w,63,w,1)
  else:
   ao(b'PiKVM')
   ae(b'Chargement...',25,30)
 elif k==b'm':
  cd(s)
  m=G.ai.get(s[1])
  ao(m[0]if m else b'')
 elif k==b'n':
  ao(s[2])
  v=b'%d'%s[3]
  x=big(v,64-6*len(v)-3*len(s[8]),16)
  ae(s[8],x+2,26)
  lo,hi,_=s[4]
  bar(4,48,120,10,100*(s[3]-lo)//max(1,hi-lo))
 elif k==b't':
  bz(s)
  ao(s[4])
 elif k==b'c':
  for i,l in enumerate(s[3][:4]):
   ae(l,64-3*len(l),1+i*12)
  for i,l in enumerate((b'Non',b'Oui')):
   if s[2]==i:
    box(8+i*58,50,54,14)
   else:
    FB.rect(8+i*58,50,54,14,1)
   ae(l,26+i*58,51,s[2]==i)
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
  ao(s[1])
 elif k==b'r':
  ao(s[1])
  for i,l in enumerate(s[3][:5]):
   af(l,0,13+i*10)
 if G.a6 is not None:
  FB.fill_rect(0,44,128,20,0)
  FB.rect(0,45,128,19,1)
  af(b'Luminosit\x83',4,47)
  bar(4,55,120,7,G.a1[0])
 if G.aq:
  lines=bd(G.aq[1],20)[:2]
  FB.fill_rect(2,14,124,46,0)
  FB.rect(3,15,122,44,1)
  for i,l in enumerate(lines):
   ae(l,64-3*len(l),18+i*12)
  if G.aq[0]>=0:
   bar(10,47,108,8,G.aq[0])
  else:
   i=diff(t,G.ar)//14%140
   FB.fill_rect(10+max(0,i-32),49,min(32,i,140-i),3,1)
   G.ag=True
 elif G.al:
  b7(G.al[1])
 if G.au>1200:
  FB.fill_rect(0,0,128,64,0)
  if G.au>=10000:
   ae(b'Annul\x83',46,26)
  elif G.au>=3000:
   ae(b'Rel\x86che pour',31,18)
   ae(b'\x83teindre',41,31)
  else:
   ae(b'Garde appuy\x83',31,18)
   ae(b'pour \x83teindre',25,31)
   bar(14,50,100,8,(G.au-1200)//18)
  G.ag=True
def bo(kind,body):
 G.ab=True
 if kind==b'S':
  p=body.split(SEP)
  G.ab=(p[0],num(p[1],-1),p[2])!=(G.bt,G.bh,G.bi)
  G.bt=p[0]
  G.bh=num(p[1],-1)
  G.bi=p[2]
  return
 if kind!=b'c'and kind!=b'C'and kind!=b'H':
  G.ap=0
 if kind==b'H':
  v=[num(x)for x in body.split(b',')]
  if len(v)>=8:
   turned=v[5]!=G.a1[5]
   G.a1[:len(v)]=v
   ENC[3]=v[4]
   if turned:
    G.bb=True
   az(v[0])
 elif kind==b'W':
  G.cg=[num(x)for x in body.split(b',')]
 elif kind==b'C':
  cur=G.ac[G.aa[0][2]%len(G.ac)]if G.ac else None
  G.ac=[x for x in body.split(SEP)if x]
  if cur in G.ac:
   G.aa[0][2]=G.ac.index(cur)
  for x in list(G.a3):
   if x not in G.ac:
    del G.a3[x]
 elif kind==b'c':
  p=body.split(SEP)
  old=G.a3.get(p[0])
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
  G.a3[p[0]]=(p[1],p[2],icon,p[4:],p[3])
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
  used=[s[1]for s in G.aa]+G.ac
  if mid not in G.ai and len(G.ai)>14:
   for x in list(G.ai):
    if x not in used:
     del G.ai[x]
     if len(G.ai)<12:
      break
  old=G.ai.get(mid)
  for s in G.aa:
   if s[0]==b'm'and s[1]==mid and old and s[2]<len(old[1]):
    key=old[1][s[2]][0][1:]
    for i,r in enumerate(items):
     if r[0][1:]==key:
      s[4]+=(i-s[2])*13*16
      s[2]=i
      break
  G.ai[mid]=(title,items)
 elif kind==b'X':
  G.ai.pop(body,None)
 elif kind==b'G':
  op=body[:1]
  mid=body[1:]
  while top()[0]in(b'c',b'n',b't'):
   G.aa.pop()
  if op==b'h':
   G.aa=G.aa[:1]
  elif op==b'b':
   bg()
  else:
   for i,s in enumerate(G.aa):
    if s[0]==b'm'and s[1]==mid:
     G.aa=G.aa[:i+1]
     break
   else:
    a5([b'm',mid,0,0,0])
  G.ar=now()
 elif kind==b'T':
  G.aq=None
  G.al=(now(),bd(body[1:],20)[:4],4500 if body[:1]==b'!'else 2200)
  bp()
 elif kind==b'B':
  p=body.split(SEP)
  if len(p)<2:
   G.aq=None
  else:
   if not G.aq:
    G.ar=now()
   G.aq=(num(p[0],-1),p[1])
 elif kind==b'Q':
  p=body.split(SEP)
  n=num(p[0])
  w=(n+7)//8*2
  G.qr=[n,[int(p[2][i*w:i*w+w],16)>>(w*4-n)for i in range(n)],p[1]==b'1',p[3:]]
  if top()[0]!=b'q':
   a5([b'q',b'',0,0,0])
 elif kind==b'V':
  p=body.split(ITEM)
  if top()[0]==b'v':
   G.aa.pop()
  a5([b'v',p[0],0,p[1:],0])
 elif kind==b'R':
  p=body.split(ITEM)
  if top()[0]==b'r':
   G.aa.pop()
  a5([b'r',p[0],0,p[1:],0])
 elif kind==b'P':
  G.aj=bd(body[1:],21)if body else None
  G.a0=body[:1]==b'1'
  G.ar=now()
  bp()
 elif kind==b'L':
  G.a7=num(body)
  G.ba=255 if G.a7 else 0
 elif kind==b'I':
  G.bc.append(body)
def az(v):
 G.av=8+(max(1,v)-1)*92//99
def bp():
 G.bj=now()
 if G.ah:
  G.ah=0
  az(G.a1[0])
  G.ab=True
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
   again=main(hold,bq,external)
def bq():
 pass
def promote():
 os.rename('trial32.py','active32.py')
 os.sync()
def main(hold,boot_ok,external):
 from neopixel import NeoPixel
 led=NeoPixel(Pin(16,Pin.OUT),1)
 color=[0,0,0]
 lit=now()
 G.av=80
 G.bb=False
 G.au=0
 G.b1=None
 G.bc=[]
 G.ba=0
 G.a0=False
 G.cb=b'D\x83marrage du PiKVM'
 aw()
 ENC[0]=(PA.value()<<1)|PB.value()
 ENC[1]=ENC[2]=0
 for p in(PA,PB):
  p.irq(handler=bl,trigger=Pin.IRQ_RISING|Pin.IRQ_FALLING,hard=True)
 SIG[0]=0
 SIG[1]=now()
 LIVE.irq(handler=bm,trigger=Pin.IRQ_RISING|Pin.IRQ_FALLING,hard=True)
 uart=UART(0,baudrate=115200,bits=8,parity=None,stop=1,tx=Pin(12),rx=Pin(13),timeout=0,rxbuf=4096,txbuf=2048)
 UA[0]=uart
 token=binascii.hexlify(os.urandom(3))
 bus=None
 oled=None
 tries=0
 def cmd(*args):
  bus.writeto(oled,bytes((0,)+args))
 def cf():
  nonlocal bus,oled,tries
  tries+=1
  if tries%4==3:
   bus=SoftI2C(sda=Pin(6),scl=Pin(7),freq=100000,timeout=5000)
  else:
   bus=I2C(1,sda=Pin(6),scl=Pin(7),freq=400000 if tries%4!=2 else 100000)
  for oled in(0x3c,0x3d):
   try:
    r=G.a1[5]
    cmd(0xae,0xd5,0xf0,0xa8,63,0xd3,0,0x40,0x8d,0x14,0x20,0,0xa0 if r else 0xa1,0xc0 if r else 0xc8,0xda,0x12,0x81,80,0xd9,0xf1,0xdb,0x30,0x2e,0xa4,0xa6)
    for i in range(1024):
     OLD[i]=BUF[i]^255
    return
   except OSError:
    pass
  oled=None
 def b8():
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
 def ax(msg):
  uart.write(b3(msg))
 def update(parts):
  nonlocal transfer,deadline,reload
  op,a8=parts[:2]
  if len(a8)!=8 or len(binascii.unhexlify(a8))!=4:
   return
  if op=='PING34':
   ax('PONG34,'+a8)
  elif op=='INFO32':
   ax('STATE32,%s,%d,%d,%d,%d,%d,%d'%(a8,LIVE.value(),BTN.value(),hold.value(),deadline is not None,1,external))
  elif op=='ARM32':
   if(deadline is None and transfer is None and not LIVE.value()and stable==0 and not BTN.value()and diff(now(),changed)>250):
    irq=disable_irq()
    try:
     SIG[0]=0
     SIG[1]=now()
     deadline=now()
    finally:
     enable_irq(irq)
    ax('ARMED32,'+a8)
  elif op=='RELOAD32':
   if deadline is None and transfer is None and'next32.py'in os.listdir():
    ax('OK32,'+a8)
    reload=True
  elif op=='CANCEL32':
   deadline=None
   transfer=None
   ax('OK32,'+a8)
  elif deadline is not None:
   return
  elif op=='BEGIN32':
   size=int(parts[2])
   if not 1<=size<=65536 or len(parts[3])!=64:
    return
   transfer=[size,parts[3],open('new32.tmp','wb'),now(),0,hashlib.sha256(),parts[4]if len(parts)>4 else'']
   ax('OK32,'+a8)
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
    G.aq=(transfer[4]*100//transfer[0],b'Mise \x84 jour')
    G.ab=True
   elif at+len(block)!=transfer[4]:
    return
   ax('OK32,'+a8)
  elif transfer is not None and op=='END32':
   size,digest,f,_,got,h,mode=transfer
   f.close()
   transfer=None
   G.aq=None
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
   ax('SAVED32,'+a8+','+digest)
 buf=b''
 sample=BTN.value()
 changed=now()
 stable=sample
 armed=not sample
 pressed_at=None
 used=False
 measure=None
 nap=0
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
     au=diff(t,pressed_at)
     if 3000<=au<10000 and G.au:
      if G.ad:
       G.ap=t
       an(b'P')
      else:
       a5([b'c',None,0,bd(b'Le Pi ne r\x83pond pas. Couper le courant ?',21),None])
     elif not used:
      clicked=True
    armed=True
    pressed_at=None
    G.au=0
    G.ab=True
  b1=False
  irq=disable_irq()
  try:
   if(SIG[0]==3 and LIVE.value()and diff(now(),SIG[1])>=160 and stable==0 and BTN.value()==0 and diff(now(),changed)>=40):
    SIG[0]=4
    if deadline is not None and 0<=diff(now(),deadline)<180000:
     hold.value(0)
     b1=True
  finally:
   enable_irq(irq)
  if G.b1 is not None and not G.ad and stable==0 and diff(t,G.b1)>400:
   hold.value(0)
   b1=True
  while b1:
   ap(1000)
  if deadline is not None:
   if diff(t,deadline)>=180000:
    deadline=None
    G.aj=None
   elif SIG[0]in(1,2,3)and diff(t,SIG[1])<200:
    ap(2)
    continue
  if transfer is not None and diff(t,transfer[3])>=15000:
   transfer[2].close()
   transfer=None
   G.aq=None
   G.ab=True
  irq=disable_irq()
  steps=ENC[2]
  ENC[2]=0
  enable_irq(irq)
  if G.a1[3]:
   steps=-steps
  while G.bc:
   i=G.bc.pop(0)
   if i[:1]==b'r':
    steps+=num(i[1:])
   elif i==b'c':
    clicked=True
   elif i==b'l':
    bp()
    ay()
    G.ab=True
  if steps or clicked or(stable and armed):
   if G.ah:
    steps=0
    clicked=False
    used=True
   bp()
  live=G.ad or top()[0]==b'c'
  if G.aj or G.aq or not live:
   steps=0
   clicked=clicked and G.aj is None and top()[0]==b'c'
  if steps:
   G.al=None
   b2=diff(t,turned)//abs(steps)
   turned=t
   n=steps
   G.b2=b2
   if b2<28 and top()[0]in(b'm',b't',b'v'):
    s=top()
    if s[0]!=b'm'or len(G.ai.get(s[1],(0,()))[1])>9:
     n=steps*3
   if stable:
    used=True
   cc(n,stable and armed)
   G.ab=True
  if clicked:
   if G.al:
    G.al=None
   else:
    b6()
   G.ab=True
  if stable and armed and pressed_at is not None:
   au=diff(t,pressed_at)
   if au>=500 and not used and live and not G.aj:
    used=True
    ay()
    G.ab=True
    G.holdable=True
   if au>1200 and not G.aj and(not used or getattr(G,'holdable',False)):
    G.au=au
    G.ab=True
  elif not stable:
   G.holdable=False
  s=top()
  if s[0]==b'n'and s[6]and diff(t,beat)>120:
   s[6]=0
   beat=t
   an(b'e',s[1],s[5],b'%d'%s[3])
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
      if b4(body)!=line[-8:]:
       continue
      G.ca=t
      if body[:1]==b'k':
       if G.a9 and G.a9[0][1:3]==body[1:3]:
        G.a9.pop(0)
        if G.a9:
         G.bs=t
         a4(G.a9[0])
       continue
      a8=body[:2]
      kind=body[2:3]
      if a8!=G.bv or kind==b'H':
       bo(kind,body[3:])
       G.bv=a8
      a4(b'K'+a8)
      if not G.ad:
       G.ad=True
       G.bu=t
       G.aj=None
       G.ab=True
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
  if G.a9 and diff(t,G.bs)>250:
   G.bs=t
   a4(G.a9[0])
  if hello is None or(not(G.ad and G.ac)and diff(t,hello)>1000):
   hello=t
   a4(b'N'+SEP.join((VER,b'%d'%external,token)))
  if G.ad and diff(t,G.ca)>6000 and transfer is None:
   keep=G.aj
   bk=G.bk
   a1=G.a1
   aw()
   G.a1=a1
   G.bk=bk
   G.aj=keep if deadline is not None else None
   G.cb=b'Red\x83marrage du Pi...'if keep else b'Liaison avec le Pi perdue'
   token=binascii.hexlify(os.urandom(3))
  if not confirmed and G.ad and oled is not None and diff(t,G.bu)>15000:
   confirmed=True
   boot_ok()
   external=2
   token=binascii.hexlify(os.urandom(3))
   a4(b'N'+SEP.join((VER,b'2',token)))
  if measure is None or diff(t,measure)>=2000 or G.ah!=nap:
   measure=t
   nap=G.ah
   if oled is None or G.bb:
    G.bb=False
    cf()
    page=0
    current=-1
    G.first=True
   b=b8()
   if b!=G.bk:
    G.bk=b
    G.ab=True
   if G.ad:
    a4(b'b%d,%d,%d,%d'%b if b else b'b')
    a4(b'z%d'%nap)
   low=oled is None or(b is not None and b[1]<100 and b[2]<=0)
  if diff(t,lit)>=30:
   lit=t
   c=G.cg if G.ad and G.cg else(12,0,0,0,0)if low else(0,3,0,0,0)if G.ad else(5,2,0,0,0)
   f=c[3]
   k=256
   if not G.a1[6]or(c[4]and G.ah==2):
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
  idle=diff(t,G.bj)//1000
  s=top()
  i=0
  if s[0]==b'h'and s[2]and G.ad and not G.aq and G.a1[8]:
   i=max(0,G.a1[8]-idle)
   if not i:
    am(s,0,-128)
  if i!=G.br:
   G.br=i
   G.ab=True
  if G.ad and not G.aq and not G.aj and s[0]not in(b'q',b'r'):
   if G.a1[2]and idle>=G.a1[2]and G.ah<2:
    G.ah=2
   elif G.a1[1]and idle>=G.a1[1]and not G.ah:
    G.ah=1
    G.av=8
  if G.al and diff(t,G.al[0])>G.al[2]:
   G.al=None
   G.ab=True
  if G.a6 is not None and diff(t,G.a6)>1200:
   G.a6=None
   G.ab=True
  if G.ap and diff(t,G.ap)>15000:
   G.ap=0
   G.ab=True
  if(G.ab or(G.ag and page>7 and diff(t,drawn)>=16))and G.ah<2:
   G.ab=False
   drawn=t
   b0()
   page=0
  if oled is not None:
   try:
    state=1000 if G.ah==2 else G.av
    if state!=current and page>7:
     if state==1000:
      cmd(0xae)
     else:
      i=1+state*14//100
      cmd(0xd9,i<<4|16-i,0xdb,0 if state<15 else 0x20 if state<40 else 0x30,0x81,max(state,state*state*255//10000))
      cmd(0xaf)
     current=state
    while page<8:
     r=bw(BUF,OLD,page*128)
     if r>=0:
      a=r>>8
      b=r&255
      cmd(0x21,a,b,0x22,page,page)
      o=page*128
      bus.writeto(oled,b'\x40'+memoryview(BUF)[o+a:o+b+1])
      if G.a7:
       G.ba|=1<<page
      page+=1
      break
     page+=1
   except OSError:
    oled=None
  if page>7:
   if G.a7 and G.ba and uart.txdone():
    for i in range(8):
     if G.ba>>i&1:
      G.ba&=~(1<<i)
      a4(b'm%d'%i+binascii.b2a_base64(memoryview(BUF)[i*128:i*128+128])[:-1])
      break
   elif not G.ag and not G.ab:
    if diff(t,collected)>3000:
     collected=t
     gc.collect()
    ap(3)
